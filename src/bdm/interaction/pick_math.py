# SPDX-License-Identifier: GPL-3.0-or-later
"""Screen-space picking math (no bpy)."""

import math


def point_segment(p, a, b):
    """(distance, t) from 2D point ``p`` to segment ``a``-``b``."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length
    t = min(1.0, max(0.0, t))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy), t


def nearest_points(p, candidates, radius):
    """``candidates`` are (screen_xy, payload); returns those in range, nearest first."""
    found = []
    for xy, payload in candidates:
        distance = math.hypot(p[0] - xy[0], p[1] - xy[1])
        if distance <= radius:
            found.append((distance, payload))
    found.sort(key=lambda item: item[0])
    return [payload for _, payload in found]


def nearest_segments(p, candidates, radius):
    """``candidates`` are (a, b, payload); returns (t, payload) in range, nearest first."""
    found = []
    for a, b, payload in candidates:
        distance, t = point_segment(p, a, b)
        if distance <= radius:
            found.append((distance, t, payload))
    found.sort(key=lambda item: item[0])
    return [(t, payload) for _, t, payload in found]


# Box and lasso regions. A region is a polygon of 2D points.
def rectangle(a, b):
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def point_in_polygon(p, polygon):
    x, y = p
    inside = False
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
    return inside


def segments_cross(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(c, d, a) * side(c, d, b) < 0 and side(a, b, c) * side(a, b, d) < 0


def in_region(polygon, points, segments=(), triangles=(), crossing=False):
    """Does an element fall in the region?

    ``points`` are screen positions, ``segments`` / ``triangles`` index into
    them. Window selection (``crossing`` False) needs every point inside;
    crossing selection needs any overlap.
    """
    if not points:
        return False
    polygon = tuple(polygon)
    inside = (point_in_polygon(p, polygon) for p in points)
    if not crossing:
        return all(inside)
    if any(inside):
        return True
    sides = list(zip(polygon, polygon[1:] + polygon[:1]))
    lines = list(segments)
    for a, b, c in triangles:
        if point_in_polygon(polygon[0], (points[a], points[b], points[c])):
            return True  # the region lies entirely inside the element
        lines += ((a, b), (b, c), (c, a))
    return any(segments_cross(points[a], points[b], c, d) for a, b in lines for c, d in sides)
