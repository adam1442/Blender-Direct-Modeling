# SPDX-License-Identifier: GPL-3.0-or-later
"""Construction-plane maths and storage (no bpy)."""

import json

from .document import WORLD_PLANES, ConstructionPlane
from .errors import InvalidInputError


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def to_world(plane, u, v):
    """3D point of plane coordinates ``(u, v)``."""
    return add(plane.origin, add(mul(plane.x_axis, u), mul(plane.y_axis, v)))


def to_local(plane, point):
    """``(u, v)`` of the orthogonal projection of ``point``."""
    d = sub(point, plane.origin)
    return (dot(d, plane.x_axis), dot(d, plane.y_axis))


def height(plane, point):
    return dot(sub(point, plane.origin), plane.normal)


def from_normal(origin, normal, name="Face"):
    """A plane with a predictable X axis: world X, or world Y if parallel."""
    length = dot(normal, normal) ** 0.5
    if length < 1e-9:
        raise InvalidInputError("The plane normal must not be zero")
    n = mul(normal, 1.0 / length)
    x = (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 1.0, 0.0)
    return ConstructionPlane.create(name, origin, n, x)


def from_points(a, b, c, name="3 points"):
    """Origin ``a``, X axis towards ``b``, ``c`` on the positive Y side."""
    x = sub(b, a)
    normal = cross(x, sub(c, a))
    size = dot(x, x) * dot(sub(c, a), sub(c, a))
    if size < 1e-18 or dot(normal, normal) <= 1e-12 * size:
        raise InvalidInputError("The three points must not lie on one line")
    return ConstructionPlane.create(name, a, normal, x)


def dumps(plane):
    return json.dumps({"id": plane.id, "name": plane.name, "origin": list(plane.origin),
                       "normal": list(plane.normal), "x": list(plane.x_axis)})


def loads(text):
    """The stored plane, or world XY if the data is missing or damaged."""
    try:
        data = json.loads(text)
        return ConstructionPlane.create(data["name"], tuple(map(float, data["origin"])),
                                        tuple(map(float, data["normal"])),
                                        tuple(map(float, data["x"])), data["id"])
    except (ValueError, KeyError, TypeError, InvalidInputError):
        return WORLD_PLANES[0]


def key(plane):
    """Equal for two descriptions of the same geometric plane."""
    n = plane.normal
    for component in n:
        if abs(component) > 1e-6:
            if component < 0:
                n = mul(n, -1.0)
            break
    return tuple(round(c, 5) + 0.0 for c in n) + (round(dot(plane.origin, n), 4) + 0.0,)
