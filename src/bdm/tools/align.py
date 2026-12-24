# SPDX-License-Identifier: GPL-3.0-or-later
"""Align (ORG-002): line up bounding boxes of bodies and curves along world axes."""

import bpy
from mathutils import Matrix, Vector

from ..bridge import document
from ..core import measure, transform
from ..core.errors import InvalidInputError
from .common import object_mode
from .registry import Tool
from .transform_base import TransformTool

_MODES = (("MIN", "Min", ""), ("CENTER", "Center", ""), ("MAX", "Max", ""))
_TARGETS = (("ACTIVE", "Active", ""), ("CURSOR", "3D Cursor", ""), ("ORIGIN", "World Origin", ""))


def world_bounds(obj):
    """Exact for bodies; the object's bounding box for everything else."""
    matrix = obj.matrix_world
    if document.has_shape(obj):
        linear = tuple(tuple(matrix[r][c] for c in range(3)) for r in range(3))
        shape = transform.apply_affine(document.get_shape(obj), linear, tuple(matrix.translation))
        low, high = measure.bounds(shape)
        return Vector(low), Vector(high)
    corners = [matrix @ Vector(c) for c in obj.bound_box]
    return (Vector([min(c[i] for c in corners) for i in range(3)]),
            Vector([max(c[i] for c in corners) for i in range(3)]))


class BDM_OT_align(TransformTool, bpy.types.Operator):
    bl_idname = "bdm.align"
    bl_label = "Align"
    bl_description = "Align selected bodies to the active body, 3D cursor or origin"
    value_kind = None
    hint = ("X Y Z toggle axes  |  N min  C center  M max  |  T target  |  "
            "Enter / LMB / RMB confirm  |  Esc cancel")

    axes: bpy.props.EnumProperty(
        name="Axes", items=[(a, a, "") for a in "XYZ"], options={"ENUM_FLAG"}, default={"X"})
    mode: bpy.props.EnumProperty(name="Mode", items=_MODES, default="CENTER")
    target: bpy.props.EnumProperty(name="Target", items=_TARGETS, default="ACTIVE")

    def prepare(self, context):
        self.pivot = "MEDIAN"
        super().prepare(context)
        self.follow_mouse = False
        if self.target == "ACTIVE" and self._active not in self._centers:
            self.target = "CURSOR"
        if self.target == "ACTIVE" and len(self.objects) < 2:
            self.target = "CURSOR"
        self._bounds = {obj: world_bounds(obj) for obj in self.objects}

    pivot = "MEDIAN"

    def default_value(self):
        return 0.0

    def _level(self, bounds):
        low, high = bounds
        return {"MIN": low, "MAX": high, "CENTER": (low + high) / 2.0}[self.mode]

    def _offsets(self):
        if self.target == "ACTIVE":
            if self._active not in self._bounds:
                raise InvalidInputError("Make one of the selected bodies active")
            goal = self._level(self._bounds[self._active])
        else:
            goal = self._cursor if self.target == "CURSOR" else Vector()
        result = []
        for obj in self.objects:
            delta = goal - self._level(self._bounds[obj])
            result.append(Vector([delta[i] if a in self.axes else 0.0 for i, a in enumerate("XYZ")]))
        return result

    def preview(self, context, value):
        self.restore(context)
        self.set_world([Matrix.Translation(v) for v in self._offsets()])

    def apply(self, context, value):
        if not self.axes:
            raise InvalidInputError("Choose at least one axis to align")
        self.restore(context)
        offsets = self._offsets()
        if all(v.length < 1e-7 for v in offsets):
            raise InvalidInputError("Already aligned: nothing to move")
        self.set_world([Matrix.Translation(v) for v in offsets])

    def gizmo(self, context):
        return []

    def key(self, context, event):
        key = event.type
        if key in {"X", "Y", "Z"}:
            self.axes = self.axes ^ {key}
        elif key in {"N", "C", "M"}:
            self.mode = {"N": "MIN", "C": "CENTER", "M": "MAX"}[key]
        elif key == "T":
            self.hud_option(context, "target")
        else:
            return False
        return True

    def hud_options(self):
        axes = tuple((f"axis:{a}", f"Axis {a}", a in self.axes) for a in "XYZ")
        modes = tuple((f"mode:{key}", label, self.mode == key) for key, label, _ in _MODES)
        label = next(name for key, name, _ in _TARGETS if key == self.target)
        return (*axes, ("target", f"To: {label}", False), *modes)

    def hud_option(self, context, option_id):
        if option_id.startswith("axis:"):
            self.axes = self.axes ^ {option_id[5:]}
        elif option_id.startswith("mode:"):
            self.mode = option_id[5:]
        else:
            keys = [key for key, _, _ in _TARGETS]
            self.target = keys[(keys.index(self.target) + 1) % len(keys)]

    def extra_fields(self):
        return (("Axes", " ".join(sorted(self.axes)) or "none"),)


CLASSES = (BDM_OT_align,)
TOOL = Tool("ORG-002", "Align", "align", "Transform", "bdm.align",
            hotkey={"type": "L", "alt": True}, availability=object_mode,
            description="Align bodies and curves")
