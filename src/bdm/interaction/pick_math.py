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
