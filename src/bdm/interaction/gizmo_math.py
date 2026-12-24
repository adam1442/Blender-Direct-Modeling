# SPDX-License-Identifier: GPL-3.0-or-later
"""Gizmo handles: geometry, hit testing and drag math (no bpy).

Reusable by any tool: build handles with ``move_handles`` / ``rotate_handles`` /
``scale_handles`` / ``arrow_handle``, test them with ``hit`` and turn mouse rays
into values with ``axis_param``, ``ray_plane`` and ``screen_angle``. All points
are plain 3-tuples in world space.
"""

import math
from dataclasses import dataclass

from .pick_math import point_in_polygon, point_segment

TOLERANCE = 9.0  # pixels at UI scale 1


@dataclass(frozen=True)
class Handle:
    id: str                # "X", "PZ" (plane normal to Z), "RX", "RV", "ALL", "ARROW"
    kind: str              # "axis", "plane", "ring", "center", "arrow"
    axis: tuple            # direction, or plane / ring normal
    lines: tuple = ()      # polylines
    fill: tuple = ()       # one convex polygon
    color: str = "X"       # "X", "Y", "Z" or "W"


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
    length = math.sqrt(dot(a, a))
    return mul(a, 1.0 / length) if length > 1e-12 else (0.0, 0.0, 1.0)


def _sides(axis):
    """Two unit vectors perpendicular to ``axis``."""
    helper = (1.0, 0.0, 0.0) if abs(axis[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = unit(cross(axis, helper))
    return u, cross(axis, u)


def _point(origin, size, *terms):
    for axis, factor in terms:
        origin = add(origin, mul(axis, factor * size))
    return origin


def _arrow(origin, axis, size, start=0.18):
    u, v = _sides(axis)
    tip, base = _point(origin, size, (axis, 1.0)), _point(origin, size, (axis, 0.8))
    wings = [_point(base, size, (side, factor)) for side in (u, v) for factor in (0.07, -0.07)]
    return ((_point(origin, size, (axis, start)), tip),) + tuple((tip, w) for w in wings)


def move_handles(origin, axes, size):
    handles = []
    for index, name in enumerate("XYZ"):
        handles.append(Handle(name, "axis", axes[index], _arrow(origin, axes[index], size),
                              color=name))
        u, v = axes[(index + 1) % 3], axes[(index + 2) % 3]
        quad = tuple(_point(origin, size, (u, a), (v, b))
                     for a, b in ((0.25, 0.25), (0.45, 0.25), (0.45, 0.45), (0.25, 0.45)))
        handles.append(Handle("P" + name, "plane", axes[index], (quad + quad[:1],), quad, name))
    return handles


def _circle(origin, normal, radius, segments=48):
    u, v = _sides(normal)
    return tuple(
        _point(origin, radius, (u, math.cos(a)), (v, math.sin(a)))
        for a in (2 * math.pi * i / segments for i in range(segments + 1))
    )


def rotate_handles(origin, axes, size, view_axis):
    handles = [Handle("R" + name, "ring", axes[i], (_circle(origin, axes[i], size),), color=name)
               for i, name in enumerate("XYZ")]
    handles.append(Handle("RV", "ring", unit(view_axis),
                          (_circle(origin, unit(view_axis), size * 1.2),), color="W"))
    return handles


def _square(origin, u, v, half):
    return tuple(_point(origin, half, (u, a), (v, b)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)))


def scale_handles(origin, axes, size, view_axis):
    handles = []
    u, v = _sides(unit(view_axis))
    for i, name in enumerate("XYZ"):
        tip = _point(origin, size, (axes[i], 1.0))
        box = _square(tip, u, v, size * 0.06)
        handles.append(Handle(name, "axis", axes[i],
                              ((_point(origin, size, (axes[i], 0.18)), tip), box + box[:1]),
                              box, name))
    center = _square(origin, u, v, size * 0.11)
    handles.append(Handle("ALL", "center", unit(view_axis), (center + center[:1],), center, "W"))
    return handles


def arrow_handle(origin, direction, size):
    direction = unit(direction)
    return [Handle("ARROW", "arrow", direction, _arrow(origin, direction, size, 0.0), color="W")]


def hit(handles, project, mouse, tolerance=TOLERANCE):
    """The handle under ``mouse``; ``project(point)`` gives screen xy or None."""
    best_id, best_distance = None, tolerance
    # The centre wins: an axis seen end-on would otherwise cover it.
    for handle in sorted(handles, key=lambda h: h.kind != "center"):
        if handle.fill:
            polygon = [project(p) for p in handle.fill]
            if all(polygon) and point_in_polygon(mouse, tuple(polygon)):
                return handle
        for line in handle.lines:
            screen = [project(p) for p in line]
            for a, b in zip(screen, screen[1:]):
                if a is None or b is None:
                    continue
                distance = point_segment(mouse, a, b)[0]
                if distance < best_distance:
                    best_id, best_distance = handle, distance
    return best_id


def ray_plane(origin, direction, point, normal):
    denominator = dot(direction, normal)
    if abs(denominator) < 1e-6:
        return None
    return add(origin, mul(direction, dot(sub(point, origin), normal) / denominator))


def axis_param(origin, direction, point, axis):
    """Parameter along ``point + t*axis`` closest to the ray; None if parallel."""
    axis, direction = unit(axis), unit(direction)
    cosine = dot(axis, direction)
    denominator = 1.0 - cosine * cosine
    if denominator < 1e-4:
        return None
    offset = sub(origin, point)
    return (dot(offset, axis) - cosine * dot(offset, direction)) / denominator


def screen_angle(center, start, now, axis, view_direction):
    """Rotation about ``axis`` matching a mouse sweep around ``center`` on screen."""
    a = math.atan2(start[1] - center[1], start[0] - center[0])
    b = math.atan2(now[1] - center[1], now[0] - center[0])
    angle = (b - a + math.pi) % (2 * math.pi) - math.pi
    # Counter-clockwise on screen is positive for an axis pointing at the viewer.
    return angle if dot(axis, view_direction) <= 0 else -angle
