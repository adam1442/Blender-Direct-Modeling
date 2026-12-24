# SPDX-License-Identifier: GPL-3.0-or-later
"""Rotate (XFM-002)."""

import math

import bpy
from bpy_extras import view3d_utils
from mathutils import Matrix, Vector

from ..core.errors import InvalidInputError
from .common import object_mode
from .registry import Tool
from .transform_base import AXES, TransformTool


class BDM_OT_rotate(TransformTool, bpy.types.Operator):
    bl_idname = "bdm.rotate"
    bl_label = "Rotate"
    bl_description = "Rotate selected bodies around their common centre"
    value_kind = "ANGLE"
    value_name = "Angle"
    hint = "X Y Z axis (default: view)  |  type degrees  |  Enter / LMB / RMB confirm  |  Esc cancel"

    value: bpy.props.FloatProperty(name="Angle", subtype="ANGLE")
    axis: bpy.props.EnumProperty(
        name="Axis", items=[(a, a.title(), "") for a in ("X", "Y", "Z", "VIEW")], default="Z"
    )
    view_axis: bpy.props.FloatVectorProperty(size=3, default=(0, 0, 1), options={"HIDDEN"})

    def prepare(self, context):
        super().prepare(context)
        if hasattr(self, "_typed") and context.region_data is not None:
            self.axis = "VIEW"
            self.view_axis = context.region_data.view_rotation @ Vector((0, 0, 1))

    def default_value(self):
        return 0.0

    def value_from_mouse(self, context, mouse):
        center = view3d_utils.location_3d_to_region_2d(context.region, context.region_data, self._pivot)
        if center is None:
            return 0.0
        start = math.atan2(self._start[1] - center[1], self._start[0] - center[0])
        now = math.atan2(mouse[1] - center[1], mouse[0] - center[0])
        angle = (now - start + math.pi) % (2 * math.pi) - math.pi
        # Turn the same way as the mouse even when looking at the axis from behind.
        toward_viewer = context.region_data.view_rotation @ Vector((0, 0, 1))
        return angle if self._vector().dot(toward_viewer) >= 0 else -angle

    def _vector(self):
        return Vector(self.view_axis) if self.axis == "VIEW" else AXES[self.axis]

    def preview(self, context, value):
        turn = (Matrix.Translation(self._pivot) @ Matrix.Rotation(value, 4, self._vector())
                @ Matrix.Translation(-self._pivot))
        for obj, _, matrix in self._saved:
            obj.matrix_world = turn @ matrix

    def apply(self, context, value):
        if abs(value) < 1e-6:
            raise InvalidInputError("The angle is zero: nothing to rotate")
        self.preview(context, value)

    def key(self, context, event):
        if event.type not in AXES:
            return False
        self.axis = "VIEW" if self.axis == event.type else event.type
        if not self._typed:
            self._current = self.value_from_mouse(context, self._mouse)
        return True

    def extra_fields(self):
        return (("Axis", self.axis.title()), *super().extra_fields())


CLASSES = (BDM_OT_rotate,)
TOOL = Tool("XFM-002", "Rotate", "rotate", "Transform", "bdm.rotate", hotkey={"type": "R"},
            availability=object_mode, description="Rotate bodies")
