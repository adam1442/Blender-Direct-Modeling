# SPDX-License-Identifier: GPL-3.0-or-later
"""Which snap target wins, and grid rounding (no bpy)."""

import math

# In priority order: a point target in range beats an edge, an edge beats a face.
KINDS = ("endpoint", "intersection", "midpoint", "center", "edge", "face", "grid")
LABELS = {
    "endpoint": "Endpoint", "intersection": "Intersection", "midpoint": "Midpoint",
    "center": "Center", "edge": "On Edge", "face": "On Face", "grid": "Grid",
}
RADIUS = 12.0  # pixels at UI scale 1


class Settings:
    def __init__(self):
        self.enabled = True
        self.kinds = set(KINDS)

    def toggle(self, kind):
        self.kinds.symmetric_difference_update({kind})

    def active(self, invert=False):
        """Kinds to use now; ``invert`` is the momentary Ctrl key."""
        return set(self.kinds) if self.enabled != invert else set()


def best(candidates, mouse, radius=RADIUS):
    """``candidates`` are (kind, screen_xy, payload); returns (kind, payload) or None."""
    found = None
    for kind, xy, payload in candidates:
        distance = math.hypot(xy[0] - mouse[0], xy[1] - mouse[1])
        if distance <= radius:
            key = (KINDS.index(kind), distance)
            if found is None or key < found[0]:
                found = (key, kind, payload)
    return None if found is None else (found[1], found[2])


def grid_step(units_per_pixel, minimum_pixels=12.0):
    """The 1 / 2 / 5 x 10^n step that is at least ``minimum_pixels`` wide on screen."""
    wanted = max(units_per_pixel * minimum_pixels, 1e-9)
    decade = 10.0 ** math.floor(math.log10(wanted))
    return next(decade * f for f in (1, 2, 5, 10) if decade * f >= wanted * (1 - 1e-9))


def round_to(value, step):
    return value if step <= 0 else round(value / step) * step
