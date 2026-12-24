# SPDX-License-Identifier: GPL-3.0-or-later
"""Build sketch curves (wires) from points in construction-plane coordinates."""

import math

from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
from OCP.collections import (
    Array1_double,
    Array1_gp_Pnt,
    Array1_int,
    HArray1_double,
    HArray1_gp_Pnt,
)
from OCP.GC import GC_MakeArcOfCircle
from OCP.Geom import Geom_BSplineCurve
from OCP.GeomAPI import GeomAPI_Interpolate
from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Elips, gp_Pnt

from . import planes
from .curves import chain_wire
from .errors import InvalidInputError, KernelError, OperationFailedError

MIN_SIZE = 1e-5
TAU = 2.0 * math.pi


def _pnt(plane, point):
    return gp_Pnt(*planes.to_world(plane, *point))


def _frame(plane, center, x_dir=(1.0, 0.0)):
    x = planes.add(planes.mul(plane.x_axis, x_dir[0]), planes.mul(plane.y_axis, x_dir[1]))
    return gp_Ax2(_pnt(plane, center), gp_Dir(*plane.normal), gp_Dir(*x))


def _size(value, label):
    if not (math.isfinite(value) and value >= MIN_SIZE):
        raise InvalidInputError(f"{label} must be larger than zero")


def _distinct(points):
    if any(math.dist(a, b) < MIN_SIZE for a, b in zip(points, points[1:])):
        raise InvalidInputError("Points must be distinct")


def _guard(label, build):
    try:
        return build()
    except KernelError:
        raise
    except Exception as exc:  # OCCT raises generic exceptions
        raise OperationFailedError(f"{label} could not be built ({exc})") from exc


def _line(plane, a, b):
    _distinct((a, b))
    return BRepBuilderAPI_MakeEdge(_pnt(plane, a), _pnt(plane, b)).Edge()


def polyline(plane, points, closed=False):
    points = list(points)
    if closed and len(points) > 2 and math.dist(points[0], points[-1]) < MIN_SIZE:
        points.pop()
    if len(points) < (3 if closed else 2):
        raise InvalidInputError("Not enough points")
    if closed:
        points.append(points[0])
    return _guard("Polyline", lambda: chain_wire(
        [_line(plane, a, b) for a, b in zip(points, points[1:])]))


def line(plane, a, b):
    return polyline(plane, (a, b))


# --- rectangles ---------------------------------------------------------------
def rectangle_corner(plane, a, b):
    _size(abs(b[0] - a[0]), "Rectangle width")
    _size(abs(b[1] - a[1]), "Rectangle height")
    return polyline(plane, (a, (b[0], a[1]), b, (a[0], b[1])), True)


def rectangle_center(plane, center, corner):
    mirrored = (2 * center[0] - corner[0], 2 * center[1] - corner[1])
    return rectangle_corner(plane, mirrored, corner)


def rectangle_3point(plane, a, b, c):
    """``a``-``b`` is one side; ``c`` sets the height."""
    _size(math.dist(a, b), "Rectangle width")
    ux, uy = (b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)
    h = (c[0] - b[0]) * -uy + (c[1] - b[1]) * ux
    _size(abs(h), "Rectangle height")
    offset = (-uy * h, ux * h)
    return polyline(plane, (a, b, (b[0] + offset[0], b[1] + offset[1]),
                            (a[0] + offset[0], a[1] + offset[1])), True)


# --- circles and arcs ---------------------------------------------------------
def circle(plane, center, radius):
    _size(radius, "Circle radius")
    return _guard("Circle", lambda: chain_wire(
        [BRepBuilderAPI_MakeEdge(gp_Circ(_frame(plane, center), radius)).Edge()]))


def circle_2point(plane, a, b):
    """``a``-``b`` is a diameter."""
    return circle(plane, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a, b) / 2)


def circumcenter(a, b, c):
    bx, by, cx, cy = b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1]
    d = 2.0 * (bx * cy - by * cx)
    if abs(d) <= 1e-7 * math.hypot(bx, by) * math.hypot(cx, cy) or d == 0.0:
        raise InvalidInputError("The three points must not lie on one line")
    b2, c2 = bx * bx + by * by, cx * cx + cy * cy
    return (a[0] + (cy * b2 - by * c2) / d, a[1] + (bx * c2 - cx * b2) / d)


def circle_3point(plane, a, b, c):
    center = circumcenter(a, b, c)
    return circle(plane, center, math.dist(center, a))


def arc_center(plane, center, start, sweep):
    """Counter-clockwise for a positive ``sweep`` (radians)."""
    radius = math.dist(center, start)
    _size(radius, "Arc radius")
    if not 1e-4 <= abs(sweep) <= TAU - 1e-4:
        raise InvalidInputError("The arc angle must be between 0 and 360 degrees")
    a0 = math.atan2(start[1] - center[1], start[0] - center[0])
    low, high = (a0, a0 + sweep) if sweep > 0 else (a0 + sweep, a0)
    if low < 0:
        low, high = low + TAU, high + TAU
    return _guard("Arc", lambda: chain_wire(
        [BRepBuilderAPI_MakeEdge(gp_Circ(_frame(plane, center), radius), low, high).Edge()]))


def arc_3point(plane, start, end, middle):
    circumcenter(start, middle, end)  # rejects collinear points

    def build():
        curve = GC_MakeArcOfCircle(_pnt(plane, start), _pnt(plane, middle),
                                   _pnt(plane, end)).Value()
        return chain_wire([BRepBuilderAPI_MakeEdge(curve).Edge()])

    return _guard("Arc", build)


def tangent_arc_points(start, tangent, end):
    """``(center, middle)`` of the arc leaving ``start`` along ``tangent``."""
    length = math.hypot(*tangent)
    if length < 1e-9:
        raise InvalidInputError("The tangent direction is undefined")
    tx, ty = tangent[0] / length, tangent[1] / length
    nx, ny = -ty, tx
    dx, dy = end[0] - start[0], end[1] - start[1]
    across = dx * nx + dy * ny
    if abs(across) <= 1e-6 * math.hypot(dx, dy) or math.hypot(dx, dy) < MIN_SIZE:
        raise InvalidInputError("A tangent arc cannot end on the tangent line")
    k = (dx * dx + dy * dy) / (2.0 * across)
    center = (start[0] + nx * k, start[1] + ny * k)
    a0 = math.atan2(start[1] - center[1], start[0] - center[0])
    a1 = math.atan2(end[1] - center[1], end[0] - center[0])
    sweep = (a1 - a0) % TAU if k > 0 else -((a0 - a1) % TAU)
    mid = a0 + sweep / 2.0
    return center, (center[0] + abs(k) * math.cos(mid), center[1] + abs(k) * math.sin(mid))


def arc_tangent(plane, start, tangent, end):
    _, middle = tangent_arc_points(start, tangent, end)
    return arc_3point(plane, start, end, middle)


# --- other closed shapes ------------------------------------------------------
def ellipse(plane, center, axis_point, second_radius):
    major = math.dist(center, axis_point)
    _size(major, "Ellipse radius")
    _size(second_radius, "Ellipse radius")
    direction = ((axis_point[0] - center[0]) / major, (axis_point[1] - center[1]) / major)
    if second_radius > major:
        direction = (-direction[1], direction[0])
        major, second_radius = second_radius, major
    return _guard("Ellipse", lambda: chain_wire([BRepBuilderAPI_MakeEdge(
        gp_Elips(_frame(plane, center, direction), major, second_radius)).Edge()]))


def polygon_points(center, point, sides, circumscribed=False):
    """``point`` is a corner, or an edge midpoint when ``circumscribed``."""
    if not 3 <= sides <= 256:
        raise InvalidInputError("A polygon needs 3 to 256 sides")
    radius = math.dist(center, point)
    _size(radius, "Polygon radius")
    start = math.atan2(point[1] - center[1], point[0] - center[0])
    if circumscribed:
        radius /= math.cos(math.pi / sides)
        start += math.pi / sides
    return [(center[0] + radius * math.cos(start + TAU * i / sides),
             center[1] + radius * math.sin(start + TAU * i / sides)) for i in range(sides)]


def polygon(plane, center, point, sides=6, circumscribed=False):
    return polyline(plane, polygon_points(center, point, sides, circumscribed), True)


def slot(plane, a, b, radius):
    """Two semicircles of ``radius`` around ``a`` and ``b`` joined by tangents."""
    length = math.dist(a, b)
    _size(length, "Slot length")
    _size(radius, "Slot radius")
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    nx, ny = -uy * radius, ux * radius

    def build():
        def arc(start, middle, end):
            curve = GC_MakeArcOfCircle(_pnt(plane, start), _pnt(plane, middle),
                                       _pnt(plane, end)).Value()
            return BRepBuilderAPI_MakeEdge(curve).Edge()

        a1, a2 = (a[0] + nx, a[1] + ny), (a[0] - nx, a[1] - ny)
        b1, b2 = (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny)
        return chain_wire([
            _line(plane, a2, b2),
            arc(b2, (b[0] + ux * radius, b[1] + uy * radius), b1),
            _line(plane, b1, a1),
            arc(a1, (a[0] - ux * radius, a[1] - uy * radius), a2),
        ])

    return _guard("Slot", build)


# --- splines ------------------------------------------------------------------
def interpolate(points, closed=False):
    """Edge through world ``points``."""
    if len(points) < (3 if closed else 2):
        raise InvalidInputError("A spline needs more points")
    _distinct(list(points) + ([points[0]] if closed else []))

    def build():
        array = HArray1_gp_Pnt(1, len(points))
        for i, point in enumerate(points, 1):
            array.SetValue(i, gp_Pnt(*point))
        # Chord-length parameters, so each point's knot value is known.
        parameters = [0.0]
        for a, b in zip(points, list(points[1:]) + ([points[0]] if closed else [])):
            parameters.append(parameters[-1] + math.dist(a, b))
        values = HArray1_double(1, len(parameters))
        for i, value in enumerate(parameters, 1):
            values.SetValue(i, value)
        maker = GeomAPI_Interpolate(array, values, closed, 1e-7)
        maker.Perform()
        if not maker.IsDone():
            raise OperationFailedError("No spline passes through these points")
        curve = maker.Curve()
        # Few points give one Bezier span: add the missing knots (the shape is
        # unchanged), so that the passage points can be read back from the knots.
        knots = [curve.Knot(i) for i in range(1, curve.NbKnots() + 1)]
        for value in parameters[1:-1]:
            if all(abs(value - knot) > 1e-9 for knot in knots):
                curve.InsertKnot(value, 1, 1e-9, False)
        return BRepBuilderAPI_MakeEdge(curve).Edge()

    return _guard("Spline", build)


def spline_through(plane, points, closed=False):
    world = [planes.to_world(plane, *p) for p in points]
    return chain_wire([interpolate(world, closed)])


def spline_control(plane, points, closed=False, degree=3):
    """B-spline with ``points`` as control points (poles)."""
    n = len(points)
    if n < (3 if closed else 2):
        raise InvalidInputError("A spline needs more control points")
    _distinct(points)
    degree = max(1, min(degree, n - 1))

    def build():
        poles = Array1_gp_Pnt(1, n)
        for i, point in enumerate(points, 1):
            poles.SetValue(i, _pnt(plane, point))
        count = n + 1 if closed else n - degree + 1
        knots, mults = Array1_double(1, count), Array1_int(1, count)
        for i in range(1, count + 1):
            knots.SetValue(i, float(i - 1))
            mults.SetValue(i, 1 if closed or 1 < i < count else degree + 1)
        curve = Geom_BSplineCurve(poles, knots, mults, degree, closed)
        return chain_wire([BRepBuilderAPI_MakeEdge(curve).Edge()])

    return _guard("Spline", build)


# --- one entry point for the tools ----------------------------------------------
def build(shape, plane, points, params=None):
    """The wire of ``shape`` from its defining ``points`` (plane coordinates)."""
    params = params or {}
    p = [tuple(map(float, q)) for q in points]
    if shape in ("SPLINE", "SPLINE_CONTROL"):
        maker = spline_through if shape == "SPLINE" else spline_control
        return maker(plane, p, bool(params.get("closed")))
    if shape == "POLYLINE":
        return polyline(plane, p, bool(params.get("closed")))
    if len(p) < 2:
        raise InvalidInputError("Not enough points")
    if shape in ("LINE", "RECT_CORNER", "RECT_CENTER", "CIRCLE_2POINT"):
        maker = {"LINE": line, "RECT_CORNER": rectangle_corner,
                 "RECT_CENTER": rectangle_center, "CIRCLE_2POINT": circle_2point}[shape]
        return maker(plane, p[0], p[1])
    if shape == "CIRCLE":
        return circle(plane, p[0], math.dist(p[0], p[1]))
    if shape == "POLYGON":
        return polygon(plane, p[0], p[1], int(params.get("sides") or 6),
                       bool(params.get("circumscribed")))
    if shape == "ARC_TANGENT":
        if not params.get("tangent"):
            raise InvalidInputError("Start a tangent arc on the end of a curve")
        return arc_tangent(plane, p[0], params["tangent"], p[1])
    if len(p) < 3:  # three-point shapes: preview the first leg
        return line(plane, p[0], p[1])
    if shape == "RECT_3POINT":
        return rectangle_3point(plane, *p[:3])
    if shape == "CIRCLE_3POINT":
        return circle_3point(plane, *p[:3])
    if shape == "ARC_3POINT":
        return arc_3point(plane, p[0], p[1], p[2])
    if shape == "ARC_CENTER":
        sweep = params.get("sweep")
        if sweep is None:  # counter-clockwise to the third point
            a0 = math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])
            a1 = math.atan2(p[2][1] - p[0][1], p[2][0] - p[0][0])
            sweep = (a1 - a0) % TAU
        return arc_center(plane, p[0], p[1], sweep)
    across = abs((p[2][0] - p[0][0]) * -(p[1][1] - p[0][1])
                 + (p[2][1] - p[0][1]) * (p[1][0] - p[0][0])) / math.dist(p[0], p[1])
    if shape == "ELLIPSE":
        return ellipse(plane, p[0], p[1], across)
    if shape == "SLOT":
        return slot(plane, p[0], p[1], across)
    raise InvalidInputError(f"Unknown shape {shape}")
