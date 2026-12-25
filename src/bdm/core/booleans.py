# SPDX-License-Identifier: GPL-3.0-or-later
"""Union, difference and intersect with readable failure reasons (BOL-001..003).

A fuzzy value lets the kernel treat faces closer than that distance as
touching. When an operation fails, the next fuzzy value that would succeed is
looked up and offered in the error (``BooleanError.fuzzy``).
"""

import math

from OCP.BRepAlgoAPI import (
    BRepAlgoAPI_Check,
    BRepAlgoAPI_Common,
    BRepAlgoAPI_Cut,
    BRepAlgoAPI_Fuse,
)
from OCP.BRepExtrema import BRepExtrema_DistShapeShape

from .errors import InvalidInputError, KernelError, OperationFailedError
from .measure import is_valid, volume
from .topology import SOLID, explore
from .unify import imprint_edges, solids_count, tidy, unify
from .ocp import ShapeList

BOOLEANS = ("UNION", "DIFFERENCE", "INTERSECT")
FUZZY_STEPS = (0.0, 1e-5, 1e-4, 1e-3, 1e-2)
MAX_FUZZY = 0.1
_MAKERS = {"UNION": BRepAlgoAPI_Fuse, "DIFFERENCE": BRepAlgoAPI_Cut,
           "INTERSECT": BRepAlgoAPI_Common}
_PROBLEMS = {
    "SelfIntersect": "a body intersects itself",
    "TooSmallEdge": "a body has an edge shorter than its tolerance",
    "NonRecoverableFace": "a body has a broken face",
    "IncompatibilityOfVertex": "vertices are too close to tell apart",
    "IncompatibilityOfEdge": "edges nearly coincide",
    "IncompatibilityOfFace": "faces nearly coincide",
    "InvalidCurveOnSurface": "an edge does not lie on its face",
    "BadType": "the shape types cannot be combined",
    "NotValid": "a body is not valid",
}


class BooleanError(OperationFailedError):
    def __init__(self, message, fuzzy=None):
        super().__init__(message)
        self.fuzzy = fuzzy


def distance(a, b):
    """Smallest distance between two shapes (0 if they touch or overlap)."""
    measure = BRepExtrema_DistShapeShape(a, b)
    if not measure.IsDone():
        raise OperationFailedError("The distance between the bodies could not be measured")
    return measure.Value()


def shape_list(shapes):
    result = ShapeList()
    for shape in shapes:
        result.Append(shape)
    return result


def run(maker, arguments, tools, fuzzy=0.0):
    maker.SetArguments(shape_list(arguments))
    maker.SetTools(shape_list(tools))
    maker.SetNonDestructive(True)
    if fuzzy > 0.0:
        maker.SetFuzzyValue(fuzzy)
    maker.Build()
    return maker


def input_problems(shapes):
    """Plain-language findings of OCCT's argument checker."""
    found = []
    for shape in shapes:
        try:
            checker = BRepAlgoAPI_Check(shape)
            if checker.IsValid():
                continue
            for item in checker.Result():
                name = str(item.GetCheckStatus()).rsplit("_", 1)[-1]
                text = _PROBLEMS.get(name, "a body is not valid")
                if text not in found:
                    found.append(text)
        except Exception:  # the checker is advisory only
            continue
    return found


def _why_empty(operation, target, tools):
    if operation == "DIFFERENCE":
        return "the tool covers the whole target, so nothing would be left"
    gap = min(distance(target, tool) for tool in tools)
    if gap > 1e-6:
        return f"the bodies do not overlap (gap {gap:.4g})"
    return "the bodies only touch; they share no volume"


def _attempt(operation, target, tools, fuzzy):
    maker = run(_MAKERS[operation](), [target], tools, fuzzy)
    label = operation.title()
    if not maker.IsDone():
        reasons = input_problems([target, *tools]) or ["the kernel could not intersect the faces"]
        raise BooleanError(f"{label} failed: {'; '.join(reasons)}")
    keep = imprint_edges(target)
    for tool in tools:
        keep += imprint_edges(tool)
    result = unify(maker.Shape(), keep, maker)
    count = solids_count(result)
    if count == 0:
        raise BooleanError(f"{label} leaves nothing: {_why_empty(operation, target, tools)}")
    before = volume(target)
    tolerance = max(abs(before), 1e-3) * 1e-7
    if operation == "DIFFERENCE" and abs(volume(result) - before) <= tolerance and \
            count == solids_count(target):
        gap = min(distance(target, tool) for tool in tools)
        how = f"they are {gap:.4g} apart" if gap > 1e-6 else "they only touch"
        raise BooleanError(f"Difference removes nothing: the tool does not cut into the target ({how})")
    if operation == "INTERSECT" and volume(result) <= tolerance:
        raise BooleanError(f"Intersect leaves nothing: {_why_empty(operation, target, tools)}")
    if operation == "UNION" and count >= solids_count(target) + sum(map(solids_count, tools)) \
            and count > 1:
        gap = min(distance(target, tool) for tool in tools)
        how = f"there is a gap of {gap:.4g}" if gap > 1e-6 else \
            "they only touch along an edge or a point"
        raise BooleanError(f"Union merged nothing: {how}")
    if not is_valid(result):
        reasons = input_problems([target, *tools])
        detail = f" ({'; '.join(reasons)})" if reasons else ""
        raise BooleanError(f"{label} produced invalid geometry{detail}")
    return tidy(result, label)


def _guarded(operation, target, tools, fuzzy):
    try:
        return _attempt(operation, target, tools, fuzzy)
    except KernelError:
        raise
    except Exception as exc:  # OCCT exceptions surface as generic exceptions
        raise BooleanError(f"{operation.title()} failed ({type(exc).__name__})") from exc


def working_fuzzy(operation, target, tools, above=0.0):
    """The smallest standard fuzzy value above ``above`` that works, or None."""
    for step in FUZZY_STEPS:
        if step <= above:
            continue
        try:
            _guarded(operation, target, tools, step)
            return step
        except KernelError:
            continue
    return None


def boolean(operation, target, tools, fuzzy=0.0, suggest=True):
    """Combine ``target`` with every shape in ``tools`` (all in one frame)."""
    if operation not in BOOLEANS:
        raise InvalidInputError(f"Unknown boolean operation: {operation}")
    tools = list(tools)
    if not tools:
        raise InvalidInputError("Select at least one more body to combine")
    for shape in (target, *tools):
        if next(explore(shape, SOLID), None) is None:
            raise InvalidInputError(
                "Booleans need closed solids: a curve, surface or sketch region is selected")
    if not math.isfinite(fuzzy) or not 0.0 <= fuzzy <= MAX_FUZZY:
        raise InvalidInputError(f"The fuzzy value must be between 0 and {MAX_FUZZY}")
    try:
        return _guarded(operation, target, tools, fuzzy)
    except BooleanError as exc:
        found = working_fuzzy(operation, target, tools, fuzzy) if suggest else None
        if found is None:
            raise
        raise BooleanError(f"{exc}. Fuzzy value {found:g} would work (press F)", found) from exc
