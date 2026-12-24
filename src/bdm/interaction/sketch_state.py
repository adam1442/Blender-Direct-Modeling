# SPDX-License-Identifier: GPL-3.0-or-later
"""Points and live dimensions of a curve being drawn (no bpy).

Coordinates are 2D construction-plane coordinates, angles are radians. A typed
value *locks* one dimension; the mouse keeps controlling the others.
"""

import math
from dataclasses import dataclass

from ..core import sketch
from ..core.document import WORLD_PLANES
from ..core.errors import InvalidInputError

TAU = 2.0 * math.pi


@dataclass(frozen=True)
class Shape:
    label: str
    points: int  # 0 = any number, finished with Enter or RMB
    prompts: tuple


SHAPES = {
    "LINE": Shape("Line", 2, ("start point", "end point")),
    "POLYLINE": Shape("Polyline", 0, ("first point", "next point")),
    "RECT_CORNER": Shape("Rectangle", 2, ("first corner", "opposite corner")),
    "RECT_CENTER": Shape("Center Rectangle", 2, ("center", "corner")),
    "RECT_3POINT": Shape("3-Point Rectangle", 3, ("first corner", "end of the side", "height")),
    "CIRCLE": Shape("Circle", 2, ("center", "radius")),
    "CIRCLE_2POINT": Shape("2-Point Circle", 2, ("first end", "other end of the diameter")),
    "CIRCLE_3POINT": Shape("3-Point Circle", 3, ("first point", "second point", "third point")),
    "ARC_CENTER": Shape("Center Arc", 3, ("center", "start point", "end angle")),
    "ARC_3POINT": Shape("3-Point Arc", 3, ("start point", "end point", "point on the arc")),
    "ARC_TANGENT": Shape("Tangent Arc", 2, ("end of a curve to continue", "end point")),
    "ELLIPSE": Shape("Ellipse", 3, ("center", "first radius", "second radius")),
    "POLYGON": Shape("Polygon", 2, ("center", "corner")),
    "SLOT": Shape("Slot", 3, ("first center", "second center", "width")),
    "SPLINE": Shape("Spline", 0, ("first point", "next point")),
    "SPLINE_CONTROL": Shape("Control-Point Spline", 0, ("first control point", "next control point")),
}


def _angle(a, b):
    return math.atan2(b[1] - a[1], b[0] - a[0])


def _polar(origin, length, angle):
    return (origin[0] + length * math.cos(angle), origin[1] + length * math.sin(angle))


def _across(a, b, c):
    """Signed distance of ``c`` from the line through ``a`` and ``b``, and its normal."""
    length = math.dist(a, b) or 1.0
    nx, ny = -(b[1] - a[1]) / length, (b[0] - a[0]) / length
    return (c[0] - a[0]) * nx + (c[1] - a[1]) * ny, (nx, ny)


class SketchState:
    def __init__(self, shape, sides=6, circumscribed=False):
        self.shape = shape
        self.spec = SHAPES[shape]
        self.points = []
        self.locks = {}
        self.field = 0
        self.sides = sides
        self.circumscribed = circumscribed
        self.closed = False
        self.tangent = None   # set by the tool for ARC_TANGENT
        self.sweep = 0.0      # accumulated, so arcs can exceed 180 degrees
        self._last_angle = None

    @property
    def prompt(self):
        prompts = self.spec.prompts
        return prompts[min(len(self.points), len(prompts) - 1)]

    # --- dimensions -------------------------------------------------------------
    def dimensions(self, cursor):
        """``[(name, kind, value)]`` editable at the current step."""
        p, n, shape = self.points, len(self.points), self.shape
        if n == 0:
            return []
        a = p[0]
        if shape in ("RECT_CORNER", "RECT_CENTER"):
            factor = 2.0 if shape == "RECT_CENTER" else 1.0
            return [("Width", "LENGTH", abs(cursor[0] - a[0]) * factor),
                    ("Height", "LENGTH", abs(cursor[1] - a[1]) * factor)]
        if shape == "CIRCLE":
            return [("Radius", "LENGTH", math.dist(a, cursor))]
        if shape == "POLYGON":
            return [("Radius", "LENGTH", math.dist(a, cursor)),
                    ("Angle", "ANGLE", _angle(a, cursor)),
                    ("Sides", "FACTOR", float(self.sides))]
        if shape == "ARC_CENTER" and n == 2:
            return [("Sweep", "ANGLE", self.sweep)]
        if shape in ("RECT_3POINT", "SLOT", "ELLIPSE") and n == 2:
            name = {"RECT_3POINT": "Height", "SLOT": "Width", "ELLIPSE": "Radius 2"}[shape]
            distance = abs(_across(a, p[1], cursor)[0])
            return [(name, "LENGTH", distance * (2.0 if shape == "SLOT" else 1.0))]
        if shape == "ARC_3POINT" and n == 2:
            try:
                center = sketch.circumcenter(a, cursor, p[1])
            except InvalidInputError:
                return [("Radius", "LENGTH", 0.0)]
            return [("Radius", "LENGTH", math.dist(center, a))]
        origin = p[-1]
        length = "Diameter" if shape == "CIRCLE_2POINT" else \
            "Radius" if shape in ("ELLIPSE", "ARC_CENTER") else "Length"
        return [(length, "LENGTH", math.dist(origin, cursor)),
                ("Angle", "ANGLE", _angle(origin, cursor))]

    def lock(self, name, value):
        if name == "Sides":
            sides = int(round(value))
            if not 3 <= sides <= 256:
                raise InvalidInputError("A polygon needs 3 to 256 sides")
            self.sides = sides
            return
        self.locks[name] = value

    def track(self, cursor):
        """Follow the mouse around the center of an arc."""
        if self.shape != "ARC_CENTER" or len(self.points) != 2:
            return
        angle = _angle(self.points[0], cursor)
        if self._last_angle is None:
            self._last_angle = _angle(self.points[0], self.points[1])
            self.sweep = 0.0
        step = (angle - self._last_angle + math.pi) % TAU - math.pi
        self.sweep = max(-TAU + 0.001, min(TAU - 0.001, self.sweep + step))
        self._last_angle = angle

    def resolve(self, cursor):
        """The point the cursor means once the locked dimensions are applied."""
        p, n, shape, locks = self.points, len(self.points), self.shape, self.locks
        if n == 0:
            return cursor
        a = p[0]
        if shape in ("RECT_CORNER", "RECT_CENTER"):
            factor = 0.5 if shape == "RECT_CENTER" else 1.0
            out = list(cursor)
            for axis, name in enumerate(("Width", "Height")):
                if name in locks:
                    sign = 1.0 if cursor[axis] >= a[axis] else -1.0
                    out[axis] = a[axis] + sign * abs(locks[name]) * factor
            return tuple(out)
        if shape == "ARC_CENTER" and n == 2:
            sweep = locks.get("Sweep", self.sweep)
            return _polar(a, math.dist(a, p[1]), _angle(a, p[1]) + sweep)
        if shape in ("RECT_3POINT", "SLOT", "ELLIPSE") and n == 2:
            name = {"RECT_3POINT": "Height", "SLOT": "Width", "ELLIPSE": "Radius 2"}[shape]
            if name not in locks:
                return cursor
            signed, normal = _across(a, p[1], cursor)
            size = abs(locks[name]) * (0.5 if shape == "SLOT" else 1.0)
            size = size if signed >= 0 else -size
            base = p[1] if shape == "RECT_3POINT" else a
            return (base[0] + normal[0] * size, base[1] + normal[1] * size)
        if shape == "ARC_3POINT" and n == 2:
            if "Radius" not in locks:
                return cursor
            radius, half = abs(locks["Radius"]), math.dist(a, p[1]) / 2.0
            if radius < half:
                raise InvalidInputError("The radius is smaller than half the chord")
            signed, normal = _across(a, p[1], cursor)
            side = 1.0 if signed >= 0 else -1.0
            reach = math.sqrt(radius * radius - half * half)
            height = radius + reach if abs(signed) > radius else radius - reach
            return ((a[0] + p[1][0]) / 2 + normal[0] * side * height,
                    (a[1] + p[1][1]) / 2 + normal[1] * side * height)
        if shape in ("CIRCLE", "POLYGON"):
            return _polar(a, abs(locks.get("Radius", math.dist(a, cursor))),
                          locks.get("Angle", _angle(a, cursor)))
        names = [d[0] for d in self.dimensions(cursor)]
        if not any(name in locks for name in names):
            return cursor
        origin = p[-1]
        length = next((locks[k] for k in ("Length", "Radius", "Diameter") if k in locks),
                      math.dist(origin, cursor))
        return _polar(origin, length, locks.get("Angle", _angle(origin, cursor)))

    # --- points -------------------------------------------------------------------
    def add(self, cursor):
        """Accept a point; True when the shape has all of its points."""
        point = self.resolve(cursor)
        if self.points and math.dist(point, self.points[-1]) < sketch.MIN_SIZE \
                and not (self.shape == "ARC_CENTER" and len(self.points) == 2):
            raise InvalidInputError("The point is on top of the previous one")
        if self.spec.points and len(self.points) == self.spec.points - 1:
            self.build_edges(self._all(point))  # refuse degenerate shapes here
        self.points.append(point)
        if not (self.shape == "ARC_CENTER" and len(self.points) == 3):
            self.locks, self.field = {}, 0
        return bool(self.spec.points) and len(self.points) == self.spec.points

    def remove_last(self):
        if self.points:
            self.points.pop()
            self.locks, self.field = {}, 0
            self._last_angle, self.sweep = None, 0.0

    def _all(self, cursor):
        return self.points + [cursor]

    def closing(self, cursor, tolerance):
        """Is the cursor back on the first point of an open-ended shape?"""
        return (not self.spec.points and len(self.points) > 2
                and math.dist(cursor, self.points[0]) <= tolerance)

    def params(self):
        return {"sides": self.sides, "circumscribed": self.circumscribed,
                "closed": self.closed, "tangent": self.tangent,
                "sweep": self.locks.get("Sweep", self.sweep or None)}

    def build_edges(self, points):
        return sketch.build(self.shape, WORLD_PLANES[0], points, self.params())

    def preview_points(self, cursor):
        """Points to preview with: placed ones plus the resolved cursor."""
        if self.spec.points and len(self.points) >= self.spec.points:
            return list(self.points)
        return self._all(self.resolve(cursor))

