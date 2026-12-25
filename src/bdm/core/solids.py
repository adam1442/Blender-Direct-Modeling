# SPDX-License-Identifier: GPL-3.0-or-later
"""Extrude, push/pull, revolve, slice, cut and imprint.

All shapes and vectors of one call are in the same frame. Every function
returns new validated shapes or raises; inputs are never changed.
"""

import math

from OCP.BRepAlgoAPI import (
    BRepAlgoAPI_BuilderAlgo,
    BRepAlgoAPI_Common,
    BRepAlgoAPI_Cut,
    BRepAlgoAPI_Fuse,
    BRepAlgoAPI_Section,
    BRepAlgoAPI_Splitter,
)
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakeVertex,
    BRepBuilderAPI_Transform,
)
from OCP.BRepFeat import BRepFeat_SplitShape
from OCP.BRepGProp import BRepGProp
from OCP.BRepOffsetAPI import BRepOffsetAPI_DraftAngle
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
from OCP.gp import gp_Ax1, gp_Dir, gp_Pln, gp_Pnt, gp_Trsf, gp_Vec
from OCP.GProp import GProp_GProps

from . import curves, ops
from .booleans import distance, input_problems, run, shape_list
from .errors import InvalidInputError, KernelError, OperationFailedError
from .measure import bounds, require_valid, volume
from .ocp import static
from .topology import EDGE, FACE, SOLID, Topology, as_edge, as_face, explore
from .unify import imprint_edges, plane_of, solids_count, tidy, unify

SIDES = ("ONE", "SYMMETRIC", "BOTH")
MODES = ("AUTO", "NEW", "ADD", "CUT")
KEEP = ("BOTH", "ABOVE", "BELOW")
MAX_DRAFT = math.radians(85.0)
_EPS = 1e-6


def _guard(label, build):
    try:
        return build()
    except KernelError:
        raise
    except Exception as exc:  # OCCT exceptions surface as generic exceptions
        raise OperationFailedError(f"{label} failed ({type(exc).__name__})") from exc


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(v, label="Direction"):
    length = math.sqrt(_dot(v, v))
    if not math.isfinite(length) or length < 1e-9:
        raise InvalidInputError(f"{label} must not be zero")
    return tuple(c / length for c in v)


def _moved(shape, vector):
    trsf = gp_Trsf()
    trsf.SetTranslation(gp_Vec(*vector))
    return BRepBuilderAPI_Transform(shape, trsf, True).Shape()


def _vertex(point):
    return BRepBuilderAPI_MakeVertex(gp_Pnt(*point)).Vertex()


def centroid(shape):
    props = GProp_GProps()
    static(BRepGProp, "VolumeProperties")(shape, props)
    c = props.CentreOfMass()
    return (c.X(), c.Y(), c.Z())


def flat_faces(shape, face_ids, verb="extrude"):
    ids = sorted(set(face_ids))
    if not ids:
        raise InvalidInputError(f"Select at least one face to {verb}")
    topology = Topology(shape)
    faces = []
    for index in ids:
        face = topology.face(index)
        if plane_of(face) is None:
            raise InvalidInputError(f"{verb.title()} needs flat faces. Use Push/Pull for curved faces")
        faces.append((index, face, ops.face_frame(shape, index)))
    return faces


# --- extrude ------------------------------------------------------------------
def _segment(face, centre, normal, length, draft):
    """A prism of signed ``length`` along ``normal``; positive draft widens it."""
    vector = gp_Vec(*(c * length for c in normal))
    prism = BRepPrimAPI_MakePrism(face, vector)
    shape = prism.Shape()
    if abs(draft) < 1e-9:
        return shape
    if abs(draft) > MAX_DRAFT:
        raise InvalidInputError("The draft angle must be below 85 degrees")
    caps = (prism.FirstShape(), prism.LastShape())
    pull = gp_Dir(*(c * math.copysign(1.0, length) for c in normal))
    neutral = gp_Pln(gp_Pnt(*centre), gp_Dir(*normal))
    maker = BRepOffsetAPI_DraftAngle(shape)
    failed = OperationFailedError(
        "Draft failed: use a smaller angle (spline side faces cannot be drafted)")
    for side in explore(shape, FACE):
        if any(side.IsSame(cap) for cap in caps):
            continue
        maker.Add(as_face(side), pull, -draft, neutral)
        if not maker.AddDone():
            raise failed
    maker.Build()
    if not maker.IsDone():
        raise failed
    result = maker.Shape()
    expected = volume(shape)
    grown = volume(result) - expected
    if volume(result) <= 0.0 or grown * draft <= 0.0 or input_problems([result]):
        raise failed
    return require_valid(result, "Draft")


def _lengths(distance_, side, distance2):
    if not math.isfinite(distance_) or abs(distance_) < _EPS:
        raise InvalidInputError("Extrude distance must not be zero")
    if side == "ONE":
        return [distance_]
    if side == "SYMMETRIC":
        return [distance_, -distance_]
    if side == "BOTH":
        if not math.isfinite(distance2) or distance2 < _EPS:
            raise InvalidInputError("Give the second distance (greater than zero)")
        return [distance_, -math.copysign(distance2, distance_)]
    raise InvalidInputError(f"Unknown extrude side: {side}")


def _merge(shapes):
    if len(shapes) == 1:
        return shapes[0]
    maker = run(BRepAlgoAPI_Fuse(), shapes[:1], shapes[1:])
    if not maker.IsDone():
        raise OperationFailedError("The extruded pieces could not be joined")
    return unify(maker.Shape())


def extrude_tools(shape, face_ids, distance_, side="ONE", distance2=0.0, draft=0.0):
    """One solid per face: what the extrusion adds or removes."""
    lengths = _lengths(distance_, side, distance2)
    faces = flat_faces(shape, face_ids)

    def build():
        return [
            _merge([_segment(face, c, n, length, draft) for length in lengths])
            for _, face, (c, n) in faces
        ]

    return _guard("Extrude", build)


def _far_end(shape, centre, normal):
    low, high = bounds(shape)
    corners = [(x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1])
               for z in (low[2], high[2])]
    values = [_dot(_sub(c, centre), normal) for c in corners]
    return min(values), max(values)


def _in_base_plane(face, centre, normal):
    plane = plane_of(face)
    if plane is None or abs(abs(_dot(plane[0], normal)) - 1.0) > 1e-7:
        return False
    return abs(_dot(plane[0], centre) - plane[1]) < 1e-5


def _up_to(face, centre, normal, target, draft):
    low, high = _far_end(target, centre, normal)
    directions = ([1.0] if high > _EPS else []) + ([-1.0] if low < -_EPS else [])
    for sign in directions:
        reach = (high if sign > 0 else -low) * 1.05 + 0.1
        long = _segment(face, centre, normal, sign * reach, draft)
        maker = run(BRepAlgoAPI_Splitter(), [long], [target])
        if not maker.IsDone():
            continue
        near = [
            piece for piece in explore(maker.Shape(), SOLID)
            if any(_in_base_plane(as_face(f), centre, normal) for f in explore(piece, FACE))
        ]
        # A piece that still reaches the far end slipped past the target.
        ends = [max(sign * v for v in _far_end(p, centre, normal)) for p in near]
        if near and all(end < reach - 0.05 for end in ends):
            return _merge(near)
    raise InvalidInputError(
        "Extrude to object: the target does not cover the whole face in this direction")


def extrude_to_tools(shape, face_ids, target, draft=0.0):
    """Prisms from flat faces up to where they meet ``target``."""
    faces = flat_faces(shape, face_ids)
    return _guard("Extrude to object", lambda: [
        _up_to(face, c, n, target, draft) for _, face, (c, n) in faces])


def apply_tools(shape, tools, mode):
    """Add (``ADD``) or remove (``CUT``) tool solids from a solid."""
    def build():
        maker = run(BRepAlgoAPI_Fuse() if mode == "ADD" else BRepAlgoAPI_Cut(), [shape], tools)
        if not maker.IsDone():
            raise OperationFailedError("The solid could not be combined")
        keep = imprint_edges(shape)
        return unify(maker.Shape(), keep, maker)

    result = _guard("Combine", build)
    if solids_count(result) == 0:
        raise OperationFailedError("This would remove the whole body")
    before, after = volume(shape), volume(result)
    if abs(after - before) <= max(abs(before), 1e-3) * 1e-7:
        raise OperationFailedError(
            "This would not change the body: check the direction or the Add/Cut mode")
    return tidy(result, "Combine")


def new_body(tools):
    """The tool solids as one new body."""
    result = _guard("New body", lambda: _merge(list(tools)))
    if solids_count(result) == 0 or volume(result) <= 0.0:
        raise OperationFailedError("The profile could not make a solid")
    return tidy(result, "New body")


def contact(tool, body):
    """How a tool solid meets a body: ``CUT`` (overlap), ``ADD`` (touch) or None."""
    if distance(tool, body) > 1e-6:
        return None
    common = run(BRepAlgoAPI_Common(), [body], [tool])
    if common.IsDone() and volume(common.Shape()) > max(volume(tool), 1e-6) * 1e-6:
        return "CUT"
    fused = run(BRepAlgoAPI_Fuse(), [body], [tool])
    if fused.IsDone() and solids_count(fused.Shape()) <= solids_count(body):
        return "ADD"
    return None  # only an edge or a point is shared


def plan_combine(tools, bodies, mode="AUTO"):
    """Decide what tool solids do to ``bodies`` (``{key: shape}``).

    Returns ``[(key, new_shape)]``; key None means a new body. AUTO cuts every
    body the tools reach into, else joins the first body they rest on.
    """
    if mode not in MODES:
        raise InvalidInputError(f"Unknown mode: {mode}")
    if mode == "NEW":
        return [(None, new_body(tools))]
    reached = {}
    for key, body in bodies.items():
        for tool in tools:
            kind = contact(tool, body)
            if kind and (reached.get(key) != "CUT"):
                reached[key] = kind
    cut = [k for k, v in reached.items() if v == "CUT"]
    if mode == "CUT" or (mode == "AUTO" and cut):
        if not cut:
            raise InvalidInputError("Cut: the extrusion does not reach into any body")
        return [(k, apply_tools(bodies[k], tools, "CUT")) for k in cut]
    if reached:
        key = next(iter(reached))
        return [(key, apply_tools(bodies[key], tools, "ADD"))]
    if mode == "ADD":
        raise InvalidInputError("Add: the extrusion does not touch any body")
    return [(None, new_body(tools))]


# --- push / pull --------------------------------------------------------------
def _has_imprint_around(shape, face_ids):
    topology = Topology(shape)
    imprinted = {topology.edge_id(e) for e in imprint_edges(shape)}
    return any(topology.edge_id(e) in imprinted
               for i in face_ids for e in explore(topology.face(i), EDGE))


def push_pull(shape, face_ids, distance_):
    """Move faces of a solid: outwards (positive) adds, inwards removes.

    Neighbouring faces are extended (curved faces change their radius). Where
    that is impossible, flat faces are extruded and combined instead.
    """
    if not math.isfinite(distance_) or abs(distance_) < _EPS:
        raise InvalidInputError("Push/Pull distance must not be zero")
    ids = sorted(set(face_ids))
    if not ids:
        raise InvalidInputError("Select at least one face to push or pull")
    topology = Topology(shape)
    flat = all(plane_of(topology.face(i)) is not None for i in ids)

    def prism():
        mode = "ADD" if distance_ > 0 else "CUT"
        return apply_tools(shape, extrude_tools(shape, ids, distance_), mode)

    if flat and _has_imprint_around(shape, ids):
        return prism()
    try:
        result = ops.offset_faces(shape, ids, distance_)
        if solids_count(result) != solids_count(shape) or \
                (volume(result) - volume(shape)) * distance_ <= 0.0:
            raise OperationFailedError("Push/Pull would break the body: use a smaller distance")
        return result
    except KernelError:
        if not flat:
            raise
    return prism()


# --- revolve ------------------------------------------------------------------
def _check_axis(face, origin, direction):
    normal, offset = plane_of(face)
    if abs(_dot(normal, direction)) > 1e-6 or abs(_dot(normal, origin) - offset) > 1e-5:
        raise InvalidInputError("The revolve axis must lie in the plane of the profile")
    side = _unit(_cross(normal, direction))
    values = [_dot(_sub(p, origin), side)
              for e in explore(face, EDGE) for p in curves.sample(as_edge(e), 64)]
    if min(values) < -1e-5 and max(values) > 1e-5:
        raise InvalidInputError("The revolve axis crosses the profile: move the axis outside it")


def _axis(origin, direction, angle):
    if not math.isfinite(angle) or abs(angle) < 1e-4:
        raise InvalidInputError("The revolve angle must not be zero")
    if abs(angle) > 2.0 * math.pi + 1e-6:
        raise InvalidInputError("The revolve angle cannot exceed 360 degrees")
    direction = _unit(direction, "The revolve axis")
    if angle < 0:
        direction = tuple(-c for c in direction)
    return gp_Ax1(gp_Pnt(*origin), gp_Dir(*direction)), min(abs(angle), 2.0 * math.pi)


def _revolved(shape, axis, angle):
    maker = (BRepPrimAPI_MakeRevol(shape, axis) if angle > 2.0 * math.pi - 1e-6
             else BRepPrimAPI_MakeRevol(shape, axis, angle))
    maker.Build()
    if not maker.IsDone():
        raise OperationFailedError("Revolve failed")
    return maker.Shape()


def revolve_tools(shape, face_ids, origin, direction, angle):
    """One solid per flat face swept around the axis."""
    faces = flat_faces(shape, face_ids, "revolve")
    axis, sweep = _axis(origin, direction, angle)

    def build():
        solids = []
        for _, face, _frame in faces:
            _check_axis(face, origin, _unit(direction))
            solid = _revolved(face, axis, sweep)
            if volume(solid) < 0:
                solid = solid.Reversed()
            if volume(solid) <= 1e-12:
                raise OperationFailedError("Revolve gives an empty solid: check the axis")
            solids.append(require_valid(solid, "Revolve"))
        return solids

    return _guard("Revolve", build)


def revolve_wires(wires, origin, direction, angle):
    """A surface swept from curves."""
    axis, sweep = _axis(origin, direction, angle)
    if not wires:
        raise InvalidInputError("Select a curve or a face to revolve")

    def build():
        shapes = [_revolved(wire, axis, sweep) for wire in wires]
        shape = shapes[0] if len(shapes) == 1 else curves.compound(shapes)
        if next(explore(shape, FACE), None) is None:
            raise OperationFailedError("Revolve gives no surface: the curve lies on the axis")
        return require_valid(shape, "Revolve")

    return _guard("Revolve", build)


# --- slice, cut, imprint ------------------------------------------------------
def _split(shape, tools, label, failure):
    if solids_count(shape) == 0:
        raise InvalidInputError(f"{label} needs a solid body")

    def build():
        maker = run(BRepAlgoAPI_Splitter(), [shape], tools)
        if not maker.IsDone():
            raise OperationFailedError(f"{label} failed")
        return list(explore(maker.Shape(), SOLID))

    pieces = _guard(label, build)
    if len(pieces) <= solids_count(shape):
        raise InvalidInputError(failure)
    pieces = [require_valid(p, label) for p in pieces]
    total = volume(shape)
    if abs(sum(volume(p) for p in pieces) - total) > max(abs(total), 1e-3) * 1e-4:
        raise OperationFailedError(f"{label} lost material; the result was rejected")
    return sorted(pieces, key=volume, reverse=True)


def slice_solid(target, cutters):
    """Divide a solid by other solids or surfaces; returns the pieces, largest first."""
    cutters = list(cutters)
    if not cutters:
        raise InvalidInputError("Slice needs a second body to cut with")
    return _split(target, cutters, "Slice",
                  "The cutting body does not pass through the target")


def _span(shape, points=()):
    low, high = bounds(shape)
    size = math.dist(low, high)
    mid = tuple((a + b) / 2.0 for a, b in zip(low, high))
    return mid, max([size] + [2.0 * math.dist(mid, p) for p in points]) * 1.5 + 1.0


def cut_plane(shape, origin, normal, keep="BOTH"):
    """Cut a solid with an infinite plane; ``ABOVE`` is the normal side."""
    if keep not in KEEP:
        raise InvalidInputError(f"Unknown side: {keep}")
    normal = _unit(normal, "The plane normal")
    mid, size = _span(shape)
    height = _dot(_sub(mid, origin), normal)
    centre = tuple(m - height * n for m, n in zip(mid, normal))
    plane = gp_Pln(gp_Pnt(*centre), gp_Dir(*normal))
    sheet = BRepBuilderAPI_MakeFace(plane, -size, size, -size, size).Face()
    pieces = _split(shape, [sheet], "Cut", "The plane does not pass through the body")
    if keep != "BOTH":
        wanted = 1.0 if keep == "ABOVE" else -1.0
        pieces = [p for p in pieces if _dot(_sub(centroid(p), origin), normal) * wanted > 0]
        if not pieces:
            raise InvalidInputError("Nothing lies on that side of the plane")
    return pieces


def curve_sheets(shape, wires, normal):
    """Surfaces made by sweeping curves along ``normal`` right through ``shape``."""
    if not wires:
        raise InvalidInputError("Select a curve to cut with")
    normal = _unit(normal, "The curve plane normal")
    sheets = []
    for wire in wires:
        low, high = bounds(wire)
        _, size = _span(shape, (low, high))
        start = _moved(wire, tuple(-n * size for n in normal))
        sheets.append(BRepPrimAPI_MakePrism(start, gp_Vec(*(2 * size * n for n in normal))).Shape())
    return sheets


def cut_curves(shape, wires, normal, groups=()):
    """Cut a solid with curves projected along ``normal``. ``groups`` adds more
    ``(wires, normal)`` sets; all cut together, so lines may close each other."""
    every = [(wires, normal), *groups]
    return _split(
        shape, _guard("Cut", lambda: [s for w, n in every for s in curve_sheets(shape, w, n)]),
        "Cut",
        "The curve does not cut all the way through: close it or extend it past the body")


def _split_crossings(edges):
    """Edges divided wherever they cross each other."""
    if len(edges) < 2:
        return edges
    builder = BRepAlgoAPI_BuilderAlgo()
    builder.SetArguments(shape_list(edges))
    builder.SetNonDestructive(True)
    builder.Build()
    if not builder.IsDone():
        raise OperationFailedError("Imprint: the lines could not be intersected")
    found = []
    for edge in explore(builder.Shape(), EDGE):
        if not any(edge.IsSame(e) for e in found):
            found.append(as_edge(edge))
    return found


def imprint(shape, wires=(), normal=None, other=None, groups=()):
    """Add edges to the faces where curves (projected along ``normal``) or
    another body cross them. ``groups`` adds more ``(wires, normal)`` sets.
    The solid keeps its volume."""
    before = Topology(shape).face_count

    def build():
        if other is not None:
            tools = [(other, None)]
        else:
            tools = [(sheet, _unit(n)) for w, n in [(wires, normal), *groups]
                     for sheet in curve_sheets(shape, list(w), n)]
        topology = Topology(shape)
        faces = []
        for index in range(topology.face_count):
            face = topology.face(index)
            boundary = curves.compound([e for e in explore(face, EDGE)])
            faces.append((face, plane_of(face), boundary, []))
        for tool, direction in tools:
            section = BRepAlgoAPI_Section(shape, tool, False)
            section.ComputePCurveOn1(True)
            section.Approximation(True)
            section.Build()
            if not section.IsDone():
                raise OperationFailedError("Imprint: the intersection failed")
            for edge in explore(section.Shape(), EDGE):
                # Coplanar faces give no ancestor information, so place each
                # section edge by geometry: inside a face, not on its border.
                samples = curves.sample(as_edge(edge), 8)
                probe = _vertex(samples[len(samples) // 2] if len(samples) > 2 else
                                tuple((a + b) / 2 for a, b in zip(samples[0], samples[-1])))
                for face, flat, boundary, found in faces:
                    if direction and flat and abs(_dot(flat[0], direction)) < 1e-6:
                        continue  # the face is seen edge-on by the projection
                    if distance(probe, face) < 1e-6 and distance(probe, boundary) > 1e-6 \
                            and not any(edge.IsSame(e) for e in found):
                        found.append(as_edge(edge))
        by_face = [(face, _split_crossings(found)) for face, _, _, found in faces if found]
        if not by_face:
            raise InvalidInputError("Imprint: the curve or body does not cross any face")
        splitter = BRepFeat_SplitShape(shape)
        for face, edges in by_face:
            for wire in curves.wires(edges):
                splitter.Add(wire, face)
        splitter.Build()
        if not splitter.IsDone():
            raise OperationFailedError("Imprint failed")
        return splitter.Shape()

    result = tidy(_guard("Imprint", build), "Imprint")
    if Topology(result).face_count <= before:
        raise InvalidInputError(
            "Imprint divides no face: the lines must cross a face completely or form a loop on it")
    if abs(volume(result) - volume(shape)) > max(abs(volume(shape)), 1e-3) * 1e-5:
        raise OperationFailedError("Imprint changed the body; the result was rejected")
    return result
