# SPDX-License-Identifier: GPL-3.0-or-later
"""Move (XFM-001)."""

import bpy
from bpy_extras import view3d_utils
from mathutils import Matrix, Vector

from ..core.errors import InvalidInputError
from .common import object_mode
from .registry import Tool
from .transform_base import AXES, TransformTool


class BDM_OT_move(TransformTool, bpy.types.Operator):
    bl_idname = "bdm.move"
    bl_label = "Move"
    bl_description = "Move selected bodies"
    hint = "X Y Z axis (Shift: plane)  |  type a distance  |  Enter / LMB / RMB confirm  |  Esc cancel"

    offset: bpy.props.FloatVectorProperty(name="Offset", subtype="TRANSLATION", size=3)
    value: bpy.props.FloatProperty(options={"HIDDEN"})

    def prepare(self, context):
        super().prepare(context)
        self._axis, self._plane = "", False
        self._free = Vector()

    def default_value(self):
        return 0.0

    def value_from_mouse(self, context, mouse):
        region, data = context.region, context.region_data
        a = view3d_utils.region_2d_to_location_3d(region, data, self._start, self._pivot)
        b = view3d_utils.region_2d_to_location_3d(region, data, mouse, self._pivot)
        delta = b - a
        if self._axis and self._plane:
            delta -= AXES[self._axis] * delta.dot(AXES[self._axis])
        elif self._axis:
            delta = AXES[self._axis] * delta.dot(AXES[self._axis])
        self._free = delta
        return delta.dot(AXES[self._axis]) if self._axis and not self._plane else delta.length

    def _vector(self, value):
        if self._typed:  # a typed distance goes along the axis, X by default
            if self._plane:
                direction = self._free.normalized() if self._free.length else AXES["XYZ".replace(self._axis, "")[0]]
                return direction * value
            return AXES[self._axis or "X"] * value
        return self._free.copy()

    def _move(self, context, vector):
        for obj, _, matrix in self._saved:
            obj.matrix_world = Matrix.Translation(vector) @ matrix

    def preview(self, context, value):
        self._move(context, self._vector(value))

    def apply(self, context, value):
        if hasattr(self, "_typed"):  # interactive: the mouse or typed value decides
            self.offset = self._vector(value)
        vector = Vector(self.offset)
        if vector.length < 1e-7:
            raise InvalidInputError("The distance is zero: nothing to move")
        self._move(context, vector)

    def key(self, context, event):
        if event.type not in AXES:
            return False
        same = self._axis == event.type and self._plane == event.shift
        self._axis, self._plane = ("", False) if same else (event.type, event.shift)
        if not self._typed:
            self._current = self.value_from_mouse(context, self._mouse)
        return True

    def extra_fields(self):
        axis = self._axis
        if axis and self._plane:
            axis = "XYZ".replace(axis, "") + " plane"
        return (("Axis", axis or "view plane"), *super().extra_fields())


CLASSES = (BDM_OT_move,)
TOOL = Tool("XFM-001", "Move", "move", "Transform", "bdm.move", hotkey={"type": "G"},
            availability=object_mode, description="Move bodies")
