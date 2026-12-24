# SPDX-License-Identifier: GPL-3.0-or-later
"""Editing operations on sketch curves. Input edges are never modified."""

import math

from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_BuilderAlgo
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_Copy,
    BRepBuilderAPI_FindPlane,
    BRepBuilderAPI_MakeEdge,
    BRepBuilderAPI_MakeVertex,
    BRepBuilderAPI_MakeWire,
    BRepBuilderAPI_Transform,
)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffset
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.ChFi2d import ChFi2d_FilletAPI
from OCP.GCPnts import GCPnts_AbscissaPoint
from OCP.GeomAbs import GeomAbs_CurveType, GeomAbs_JoinType
from OCP.GeomAPI import GeomAPI_ProjectPointOnCurve
from OCP.gp import gp_Dir, gp_Lin, gp_Pln, gp_Pnt, gp_Trsf, gp_Vec
from OCP.TopoDS import TopoDS_Compound, TopoDS_Edge

from . import planes
from .errors import InvalidGeometryError, InvalidInputError, KernelError, OperationFailedError
from .ocp import IndexedShapeMap, ShapeList, static
from .topology import EDGE, VERTEX, as_edge, as_vertex, explore

TOL = 1e-6
TAU = 2.0 * math.pi


def _xyz(p):
    return (p.X(), p.Y(), p.Z())


def _curve(edge):
    return static(BRep_Tool, "Curve")(edge, 0.0, 0.0)


def _range(edge):
    adaptor = BRepAdaptor_Curve(edge)
    return adaptor.FirstParameter(), adaptor.LastParameter()


def point_at(edge, parameter):
    return _xyz(BRepAdaptor_Curve(edge).Value(parameter))


def tangent_at(edge, parameter):
    """Unit tangent in the direction of increasing parameter."""
    point, vector = gp_Pnt(), gp_Vec()
    BRepAdaptor_Curve(edge).D1(parameter, point, vector)
    length = vector.Magnitude()
    if length < 1e-12:
        return (0.0, 0.0, 0.0)
    return (vector.X() / length, vector.Y() / length, vector.Z() / length)


def ends(edge):
    """Points at the first and last parameter (ignores orientation)."""
    first, last = _range(edge)
    return point_at(edge, first), point_at(edge, last)


def is_closed(edge):
    a, b = ends(edge)
    return math.dist(a, b) < TOL


def edges_of(shape):
    """Unique edges of a shape."""
    mapping = IndexedShapeMap()
    for edge in explore(shape, EDGE):
        mapping.Add(edge)
    return [as_edge(mapping.FindKey(i)) for i in range(1, mapping.Extent() + 1)]


def vertex_point(shape, index):
    mapping = IndexedShapeMap()
    for vertex in explore(shape, VERTEX):
        mapping.Add(vertex)
    if not 0 <= index < mapping.Extent():
        raise InvalidInputError("That vertex does not exist")
    return _xyz(static(BRep_Tool, "Pnt")(as_vertex(mapping.FindKey(index + 1))))


def compound(shapes):
    builder, result = BRep_Builder(), TopoDS_Compound()
    builder.MakeCompound(result)
    for shape in shapes:
        builder.Add(result, shape)
    return result


def _valid(shape, label):
    if not BRepCheck_Analyzer(shape).IsValid():
        raise InvalidGeometryError(f"{label} produced invalid geometry")
    return shape


def _guard(label, build):
    try:
        return build()
    except KernelError:
        raise
    except Exception as exc:  # OCCT raises generic exceptions
        raise OperationFailedError(f"{label} failed ({type(exc).__name__})") from exc


def _sub_edge(edge, a, b):
    return BRepBuilderAPI_MakeEdge(_curve(edge), a, b).Edge()


def chain_wire(edges):
    """One wire from edges that connect."""
    items = ShapeList()
    for edge in edges:
        items.Append(edge)
    maker = BRepBuilderAPI_MakeWire()
    maker.Add(items)
    if not maker.IsDone():
        raise OperationFailedError("The curves do not connect")
    return _valid(maker.Wire(), "Curve")


def chains(edges):
    """Group edges into runs that connect end to end without branching."""
    nodes, links = [], []

    def node(point):
        for i, other in enumerate(nodes):
            if math.dist(point, other) < 1e-5:
                return i
        nodes.append(point)
        return len(nodes) - 1

    for edge in edges:
        a, b = ends(edge)
        links.append((node(a), node(b)))
    at = {}
    for i, (a, b) in enumerate(links):
        at.setdefault(a, []).append(i)
        at.setdefault(b, []).append(i)
    used, result = set(), []

    def walk(start_edge, start_node):
        run, current, here = [], start_edge, start_node
        while current is not None:
            used.add(current)
            run.append(edges[current])
            a, b = links[current]
            here = b if here == a else a
            following = [i for i in at[here] if i not in used]
            current = following[0] if len(at[here]) == 2 and following else None
        return run

    for n, members in at.items():  # open runs and branches first
        if len(members) != 2:
            for i in members:
                if i not in used:
                    result.append(walk(i, n))
    for i in range(len(edges)):  # what is left are loops
        if i not in used:
            result.append(walk(i, links[i][0]))
    return result


def wires(edges):
    return [chain_wire(run) for run in chains(edges)]


def join(edges):
    """Wires made of all ``edges``; fails if nothing connects."""
    runs = chains(edges)
    return _guard("Join", lambda: [chain_wire(run) for run in runs])


def explode(edges):
    return [chain_wire([edge]) for edge in edges]


def find_plane(shape):
    """``(origin, normal)`` of the plane of a curve, or None (straight or skew)."""
    finder = BRepBuilderAPI_FindPlane(shape, 1e-5)
    if not finder.Found():
        return None
    plane = finder.Plane().Pln()
    return _xyz(plane.Location()), _xyz(plane.Axis().Direction())


def sample(edge, segments=48):
    """Points along an edge, for previews and overlays."""
    adaptor = BRepAdaptor_Curve(edge)
    first, last = adaptor.FirstParameter(), adaptor.LastParameter()
    if adaptor.GetType() == GeomAbs_CurveType.GeomAbs_Line:
        segments = 1
    return [_xyz(adaptor.Value(first + (last - first) * i / segments))
            for i in range(segments + 1)]


def project(edge, point):
    """``(distance, parameter)`` of the nearest point of the edge."""
    first, last = _range(edge)
    best = min((math.dist(point, point_at(edge, t)), t) for t in (first, last))
    finder = GeomAPI_ProjectPointOnCurve(gp_Pnt(*point), _curve(edge), first, last)
    if finder.NbPoints() and finder.LowerDistance() < best[0]:
        best = (finder.LowerDistance(), finder.LowerDistanceParameter())
    return best


def nearest_edge(edges, point):
    """Index of the edge closest to ``point``."""
    if not edges:
        raise InvalidInputError("There is no curve here")
    return min(range(len(edges)), key=lambda i: project(edges[i], point)[0])


def _distance(point, edge):
    vertex = BRepBuilderAPI_MakeVertex(gp_Pnt(*point)).Vertex()
    result = BRepExtrema_DistShapeShape(vertex, edge)
    return result.Value() if result.IsDone() else float("inf")


def cut_parameters(edge, cutters):
    """Sorted parameters where ``cutters`` cross or touch ``edge``.

    Ends of an open edge are left out; the seam of a closed edge counts only if
    a cutter really passes through it.
    """
    if not cutters:
        return []

    def build():
        builder = BRepAlgoAPI_BuilderAlgo()
        arguments = ShapeList()
        # Copies: the general fuse may raise tolerances of its arguments.
        target = as_edge(BRepBuilderAPI_Copy(edge).Shape())
        copies = [as_edge(BRepBuilderAPI_Copy(c).Shape()) for c in cutters]
        for item in [target, *copies]:
            arguments.Append(item)
        builder.SetArguments(arguments)
        builder.Build()
        if not builder.IsDone():
            raise OperationFailedError("Could not intersect the curves")
        pieces = [as_edge(s) for s in builder.Modified(target)]
        return pieces

    pieces = _guard("Intersect curves", build)
    first, last = _range(edge)
    closed = is_closed(edge)
    found = []
    for piece in pieces:
        for point in ends(piece):
            if min(_distance(point, c) for c in cutters) > 1e-5:
                continue
            _, t = project(edge, point)
            at_end = math.dist(point, point_at(edge, first)) < 1e-5 or \
                math.dist(point, point_at(edge, last)) < 1e-5
            if at_end:
                if not closed:
                    continue
                t = first
            if all(math.dist(point, point_at(edge, other)) > 1e-5 for other in found):
                found.append(t)
    return sorted(found)


def trim(edges, pick, others=()):
    """Remove the part of ``edges`` under ``pick``, up to the nearest crossings.

    ``others`` are edges of other curves that also cut. Returns the remaining
    edges of this curve (possibly none).
    """
    index = nearest_edge(edges, pick)
    edge = edges[index]
    rest = edges[:index] + edges[index + 1:]
    cuts = cut_parameters(edge, rest + list(others))
    first, last = _range(edge)
    _, at = project(edge, pick)
    kept = []
    if is_closed(edge):
        if len(cuts) >= 2:
            below = [c for c in cuts if c <= at]
            low = below[-1] if below else cuts[-1]
            above = [c for c in cuts if c > at]
            high = above[0] if above else cuts[0]
            if _curve(edge).IsPeriodic():
                kept = [_sub_edge(edge, high, low if low > high else low + (last - first))]
            elif low < high:  # keep [high, last] and [first, low]
                kept = [_sub_edge(edge, a, b) for a, b in ((high, last), (first, low))
                        if b - a > TOL]
            else:
                kept = [_sub_edge(edge, high, low)]
    elif cuts:
        bounds = [first, *cuts, last]
        k = next((i for i in range(len(bounds) - 1) if bounds[i] <= at <= bounds[i + 1]), 0)
        if k > 0:
            kept.append(_sub_edge(edge, first, bounds[k]))
        if k + 1 < len(bounds) - 1:
            kept.append(_sub_edge(edge, bounds[k + 1], last))
    return rest + kept


def _loose_end(edges, pick):
    """``(edge index, at_last_parameter)`` of the free end nearest to ``pick``."""
    points = [p for edge in edges for p in ends(edge)]
    best = None
    for i, edge in enumerate(edges):
        for side, point in enumerate(ends(edge)):
            if sum(math.dist(point, q) < 1e-5 for q in points) == 1:
                distance = math.dist(point, pick)
                if best is None or distance < best[0]:
                    best = (distance, i, side == 1)
    if best is None:
        raise InvalidInputError("This curve is closed: it has no end to extend")
    return best[1], best[2]


def extend(edges, pick, others=()):
    """Lengthen the free end nearest ``pick`` up to the next curve."""
    index, at_last = _loose_end(edges, pick)
    edge = edges[index]
    cutters = [e for i, e in enumerate(edges) if i != index] + list(others)
    adaptor = BRepAdaptor_Curve(edge)
    first, last = adaptor.FirstParameter(), adaptor.LastParameter()
    kind = adaptor.GetType()
    missing = InvalidInputError("There is no curve to extend to")
    if kind == GeomAbs_CurveType.GeomAbs_Line:
        end = point_at(edge, last if at_last else first)
        sign = 1.0 if at_last else -1.0
        direction = planes.mul(tangent_at(edge, first), sign)
        reach = 1.0 + 4.0 * max((math.dist(end, p) for c in cutters for p in sample(c, 8)),
                                default=0.0)
        ray = BRepBuilderAPI_MakeEdge(gp_Lin(gp_Pnt(*end), gp_Dir(*direction)), 0.0, reach).Edge()
        hits = [t for t in cut_parameters(ray, cutters) if t > 1e-5]
        if not hits:
            raise missing
        new = _sub_edge(edge, first, last + hits[0]) if at_last else \
            _sub_edge(edge, first - hits[0], last)
    elif kind in (GeomAbs_CurveType.GeomAbs_Circle, GeomAbs_CurveType.GeomAbs_Ellipse):
        gap = TAU - (last - first)
        if gap < 1e-5:
            raise InvalidInputError("This curve is already closed")
        rest = _sub_edge(edge, last, first + TAU)
        hits = []
        for t in cut_parameters(rest, cutters):
            _, u = project(rest, point_at(rest, t))
            low, high = _range(rest)
            if 1e-5 < u - low < gap - 1e-5:
                hits.append(u - low)
        if not hits:
            raise missing
        new = _sub_edge(edge, first, last + min(hits)) if at_last else \
            _sub_edge(edge, first - (gap - max(hits)), last)
    else:
        raise InvalidInputError("Only lines, arcs and elliptic arcs can be extended")
    return edges[:index] + [new] + edges[index + 1:]


def _ordered(wire):
    """``[(edge, reversed)]`` in travel order."""
    explorer, result = BRepTools_WireExplorer(wire), []
    while explorer.More():
        edge = explorer.Current()
        result.append((edge, "REVERSED" in str(edge.Orientation())))
        explorer.Next()
    return result


def _travel(edge, reverse, fraction=0.5):
    first, last = _range(edge)
    t = first + (last - first) * ((1.0 - fraction) if reverse else fraction)
    tangent = tangent_at(edge, t)
    return point_at(edge, t), planes.mul(tangent, -1.0 if reverse else 1.0)


def offset_side(wire, point, normal):
    """+1 or -1: the sign an offset towards ``point`` has.

    Closed curves: positive is outward. Open curves: positive is to the right of
    the direction of travel, seen from the tip of ``normal``.
    """
    edges = _ordered(wire)
    best = None
    for edge, reverse in edges:
        distance, t = project(edge, point)
        if best is None or distance < best[0]:
            first, last = _range(edge)
            fraction = (t - first) / (last - first)
            best = (distance, edge, reverse, 1.0 - fraction if reverse else fraction)
    _, edge, reverse, fraction = best
    near, tangent = _travel(edge, reverse, fraction)
    right = planes.cross(tangent, normal)
    side = 1 if planes.dot(planes.sub(point, near), right) >= 0 else -1
    if not static(BRep_Tool, "IsClosed")(wire):
        return side
    # A closed curve: find which side of the travel direction is outside.
    points = [p for e, r in edges for p in (sample(e)[::-1] if r else sample(e))[:-1]]
    area = 0.0
    for i in range(1, len(points) - 1):
        area += planes.dot(planes.cross(planes.sub(points[i], points[0]),
                                        planes.sub(points[i + 1], points[0])), normal)
    return side if area >= 0 else -side


def offset(wire, distance, normal, sharp=True):
    """Parallel curve(s) at ``distance``; signs are those of :func:`offset_side`."""
    if not math.isfinite(distance) or abs(distance) < 1e-5:
        raise InvalidInputError("Offset distance must not be zero")
    edges = _ordered(wire)
    closed = static(BRep_Tool, "IsClosed")(wire)
    too_large = OperationFailedError("The offset is too large for this curve")
    if len(edges) == 1:  # circles are exact, and MakeOffset can crash on them
        edge, reverse = edges[0]
        adaptor = BRepAdaptor_Curve(edge)
        if adaptor.GetType() == GeomAbs_CurveType.GeomAbs_Circle:
            circle = adaptor.Circle()
            sense = planes.dot(_xyz(circle.Axis().Direction()), normal) * (-1 if reverse else 1)
            radius = circle.Radius() + (distance if closed or sense > 0 else -distance)
            if radius < 1e-5:
                raise too_large
            circle.SetRadius(radius)
            first, last = _range(edge)
            return [chain_wire([BRepBuilderAPI_MakeEdge(circle, first, last).Edge()])]
    if closed and distance < 0:
        # No curve can be shrunk by more than half its narrowest extent, and
        # OpenCASCADE is not safe far beyond that.
        points = [p for e, _ in edges for p in sample(e)]
        x = planes.from_normal((0.0, 0.0, 0.0), normal).x_axis
        axes = []
        for k in range(12):
            angle = math.pi * k / 12
            axis = planes.add(planes.mul(x, math.cos(angle)),
                              planes.mul(planes.cross(normal, x), math.sin(angle)))
            values = [planes.dot(p, axis) for p in points]
            axes.append(max(values) - min(values))
        if -distance >= min(axes) / 2.0 - 1e-5:
            raise too_large
    point, tangent = _travel(*edges[0])
    direction = planes.cross(tangent, normal)
    straight = all(BRepAdaptor_Curve(e).GetType() == GeomAbs_CurveType.GeomAbs_Line
                   for e, _ in edges) and find_plane(wire) is None
    if straight:  # MakeOffset cannot tell the plane of a straight wire
        move = gp_Trsf()
        move.SetTranslation(gp_Vec(*planes.mul(direction, distance)))
        return [BRepBuilderAPI_Transform(wire, move, True).Shape()]

    join_type = GeomAbs_JoinType.GeomAbs_Intersection if sharp else GeomAbs_JoinType.GeomAbs_Arc

    def build(value):
        maker = BRepOffsetAPI_MakeOffset(wire, join_type, not closed)
        maker.Perform(value)
        if not maker.IsDone() or maker.Shape().IsNull():
            raise OperationFailedError("The offset is too large for this curve")
        result = edges_of(maker.Shape())
        if not result:
            raise OperationFailedError("The offset is too large for this curve")
        return result

    def run():
        result = build(distance)
        if not closed:
            nearest = result[nearest_edge(result, point)]
            _, t = project(nearest, point)
            if planes.dot(planes.sub(point_at(nearest, t), point), direction) * distance < 0:
                result = build(-distance)
        return [_valid(w, "Offset") for w in wires(result)]

    return _guard("Offset (the distance may be too large)", run)


def corners(edges):
    """Points where exactly two edges meet at an angle."""
    found = []
    every = [(p, i, side) for i, e in enumerate(edges) for side, p in enumerate(ends(e))]
    for point, i, side in every:
        meeting = [(j, s) for q, j, s in every if math.dist(point, q) < 1e-5]
        if len(meeting) != 2 or meeting[0][0] == meeting[1][0]:
            continue
        if any(math.dist(point, c[0]) < 1e-5 for c in found):
            continue
        tangents = [tangent_at(edges[j], _range(edges[j])[s]) for j, s in meeting]
        if abs(planes.dot(*tangents)) < 0.9999:
            found.append((point, meeting[0], meeting[1]))
    return found


def _corner(edges, point):
    found = corners(edges)
    if not found:
        raise InvalidInputError("The curve has no corner")
    best = min(found, key=lambda c: math.dist(point, c[0]))
    if math.dist(point, best[0]) > 1e-4:
        raise InvalidInputError("That point is not a corner of two curves")
    return best


def fillet_corner(edges, point, radius, normal):
    """Round the corner at ``point``; returns the new edge list."""
    if not math.isfinite(radius) or radius < 1e-5:
        raise InvalidInputError("The fillet radius must be larger than zero")
    corner, (i, _), (j, _) = _corner(edges, point)

    def build():
        first, second = TopoDS_Edge(), TopoDS_Edge()
        maker = ChFi2d_FilletAPI(edges[i], edges[j], gp_Pln(gp_Pnt(*corner), gp_Dir(*normal)))
        if not maker.Perform(radius):
            raise OperationFailedError("The fillet radius is too large for this corner")
        arc = maker.Result(gp_Pnt(*corner), first, second)
        result = list(edges)
        result[i], result[j] = first, second
        result = [e for e in result if not e.IsNull() and math.dist(*ends(e)) + _length(e) > 1e-5]
        return result + [arc]

    result = _guard("Fillet (the radius may be too large)", build)
    return result


def _length(edge):
    return static(GCPnts_AbscissaPoint, "Length")(BRepAdaptor_Curve(edge))


def chamfer_corner(edges, point, distance):
    """Cut the corner at ``point``, ``distance`` back along each curve."""
    if not math.isfinite(distance) or distance < 1e-5:
        raise InvalidInputError("The chamfer distance must be larger than zero")
    _, *meeting = _corner(edges, point)

    def build():
        result, joints = list(edges), []
        for index, side in meeting:
            edge = edges[index]
            first, last = _range(edge)
            if distance >= _length(edge) - 1e-5:
                raise InvalidInputError("The chamfer distance is longer than a side")
            start = last if side else first
            step = -distance if side else distance
            t = GCPnts_AbscissaPoint(BRepAdaptor_Curve(edge), step, start).Parameter()
            result[index] = _sub_edge(edge, first, t) if side else _sub_edge(edge, t, last)
            joints.append(point_at(edge, t))
        line = BRepBuilderAPI_MakeEdge(gp_Pnt(*joints[0]), gp_Pnt(*joints[1])).Edge()
        return result + [line]

    return _guard("Chamfer", build)


def modify_corners(edges, points, size, normal, chamfer=False):
    """Fillet or chamfer several corners; all of them succeed or none."""
    if not points:
        points = [c[0] for c in corners(edges)]
    if not points:
        raise InvalidInputError("The curve has no corner")
    for point in points:
        edges = chamfer_corner(edges, point, size) if chamfer else \
            fillet_corner(edges, point, size, normal)
    return wires(edges)


# --- splines ------------------------------------------------------------------
def spline_points(edge, through):
    """``(points, closed)`` defining a B-spline edge: poles or passage points."""
    adaptor = BRepAdaptor_Curve(edge)
    if adaptor.GetType() != GeomAbs_CurveType.GeomAbs_BSplineCurve:
        raise InvalidInputError("Select a spline")
    curve = adaptor.BSpline()
    closed = curve.IsPeriodic()
    if not through:
        return [_xyz(curve.Pole(i)) for i in range(1, curve.NbPoles() + 1)], closed
    knots = range(1, curve.NbKnots() + (0 if closed else 1))
    return [_xyz(curve.Value(curve.Knot(i))) for i in knots], closed


def move_spline_points(edge, points, through):
    """A new spline edge with replaced poles or passage points."""
    from .sketch import interpolate

    old, closed = spline_points(edge, through)
    if through:
        return interpolate(points, closed)
    if len(points) != len(old):
        raise InvalidInputError("The number of control points cannot change")

    def build():
        curve = BRepAdaptor_Curve(edge).BSpline().Copy()
        for i, point in enumerate(points, 1):
            curve.SetPole(i, gp_Pnt(*point))
        return BRepBuilderAPI_MakeEdge(curve).Edge()

    return _guard("Spline edit", build)
