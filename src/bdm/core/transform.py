# SPDX-License-Identifier: GPL-3.0-or-later
"""The object transform rule.

B-rep coordinates are object-local; ``world = matrix_world @ local``.
Location, rotation and uniform scale stay on the Blender object. A kernel
operation converts world lengths with ``local_length``. Non-uniform scale must
first be baked into the B-rep with ``bake_scale`` and the object scale reset.
"""

from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform, BRepBuilderAPI_Transform
from OCP.gp import gp_Ax2, gp_Dir, gp_GTrsf, gp_Pnt, gp_Trsf

from .errors import InvalidInputError, OperationFailedError
from .measure import require_valid

TOLERANCE = 1e-6


def is_uniform(scale):
    largest = max(abs(s) for s in scale)
    return all(abs(s - scale[0]) <= TOLERANCE * max(largest, 1.0) for s in scale)


def local_length(world_length, scale):
    if not is_uniform(scale) or abs(scale[0]) < TOLERANCE:
        raise InvalidInputError("Object scale is not uniform. Run 'Apply Scale' first")
    return world_length / abs(scale[0])


def bake_scale(shape, scale):
    """Return a new shape with ``scale`` (sx, sy, sz) applied to the geometry."""
    if any(abs(s) < TOLERANCE for s in scale):
        raise InvalidInputError("Cannot apply a zero scale")
    try:
        result = shape
        # Mirrors are applied as rigid reflections so solids stay outward.
        for axis, value in enumerate(scale):
            if value < 0:
                mirror = gp_Trsf()
                direction = [0.0, 0.0, 0.0]
                direction[axis] = 1.0
                mirror.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*direction)))
                result = BRepBuilderAPI_Transform(result, mirror, True).Shape()
        factors = [abs(s) for s in scale]
        if is_uniform(factors):
            trsf = gp_Trsf()
            trsf.SetScale(gp_Pnt(0, 0, 0), factors[0])
            result = BRepBuilderAPI_Transform(result, trsf, True).Shape()
        else:
            # Analytic surfaces become B-splines here; that is unavoidable.
            general = gp_GTrsf()
            for row, value in enumerate(factors, start=1):
                general.SetValue(row, row, value)
            result = BRepBuilderAPI_GTransform(result, general, True).Shape()
    except Exception as exc:
        raise OperationFailedError(f"Apply Scale failed ({exc})") from exc
    return require_valid(result, "Apply Scale")
