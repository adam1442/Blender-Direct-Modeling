# SPDX-License-Identifier: GPL-3.0-or-later
"""Click-by-click placement of primitives (no bpy).

Points are ``(u, v)`` on the base plane, measured from the first click;
heights are measured along the plane normal.
"""

import math

from ..core.errors import InvalidInputError

MIN = 1e-4
# kind -> the steps after the first click, each with the sizes it sets
STAGES = {
    "BOX": (("Click the opposite corner", ("width", "depth")), ("Set the height", ("height",))),
    "CYLINDER": (("Set the radius", ("radius",)), ("Set the height", ("height",))),
    "SPHERE": (("Set the radius", ("radius",)),),
    "CONE": (("Set the bottom radius", ("radius1",)), ("Set the height", ("height",))),
    "TORUS": (("Set the ring radius", ("major_radius",)),
              ("Set the tube radius", ("minor_radius",))),
}
LABELS = {"width": "Width", "depth": "Depth", "height": "Height", "radius": "Radius",
          "radius1": "Bottom Radius", "major_radius": "Ring Radius",
          "minor_radius": "Tube Radius"}


class Placement:
    def __init__(self, kind, sizes):
        self.kind = kind
        self.sizes = dict(sizes)
        self.stage = 0  # 0: waiting for the first click
        self.field = 0
        self.locks = set()
        self.side = (1.0, 1.0)  # quadrant of the box corner
        self.down = False  # height pulled below the plane

    @property
    def done(self):
        return self.stage > len(STAGES[self.kind])

    @property
    def names(self):
        """Sizes being set in the current stage."""
        if self.stage == 0 or self.done:
            return ()
        return STAGES[self.kind][self.stage - 1][1]

    @property
    def active(self):
        names = self.names
        return names[self.field % len(names)] if names else None

    @property
    def prompt(self):
        if self.stage == 0:
            return "Click the corner" if self.kind == "BOX" else "Click the centre"
        return STAGES[self.kind][min(self.stage, len(STAGES[self.kind])) - 1][0]

    @property
    def wants_height(self):
        return self.names == ("height",)

    def _set(self, name, value):
        if name not in self.locks:
            self.sizes[name] = max(value, MIN)

    def track(self, u=0.0, v=0.0, h=0.0):
        """Follow the cursor; locked sizes keep their typed value."""
        for name in self.names:
            if name == "width":
                self.side = (math.copysign(1.0, u), self.side[1])
                self._set(name, abs(u))
            elif name == "depth":
                self.side = (self.side[0], math.copysign(1.0, v))
                self._set(name, abs(v))
            elif name == "height":
                self.down = h < 0
                self._set(name, abs(h))
            elif name == "minor_radius":
                major = self.sizes["major_radius"]
                self._set(name, min(abs(math.hypot(u, v) - major), major * 0.95))
            else:
                self._set(name, math.hypot(u, v))

    def lock(self, value):
        name = self.active
        if name is None:
            raise InvalidInputError("Click the first point before typing a size")
        if name == "height":
            if abs(value) < MIN:
                raise InvalidInputError("The height must not be zero")
            self.down = value < 0 or self.down
            value = abs(value)
        elif value < MIN:
            raise InvalidInputError(f"{LABELS[name]} must be greater than zero")
        if name == "minor_radius" and value >= self.sizes["major_radius"] - MIN:
            raise InvalidInputError("The tube radius must be smaller than the ring radius")
        self.sizes[name] = value
        self.locks.add(name)

    def next_field(self):
        self.field += 1

    def advance(self):
        self.stage += 1
        self.field = 0
        return self.done

    def back(self):
        if self.stage == 0:
            return
        self.stage -= 1
        self.field = 0
        for name in self.names:
            self.locks.discard(name)

    def centre(self):
        """``(u, v, h)`` of the body centre relative to the first click."""
        sizes = self.sizes
        if self.kind == "BOX":
            u = self.side[0] * sizes["width"] / 2.0
            v = self.side[1] * sizes["depth"] / 2.0
        else:
            u = v = 0.0
        h = sizes.get("height", 0.0) / 2.0
        return (u, v, -h if self.down else h)
