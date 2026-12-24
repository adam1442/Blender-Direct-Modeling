# SPDX-License-Identifier: GPL-3.0-or-later
"""Rotate (XFM-002)."""

import math

import bpy
from mathutils import Matrix, Vector

from ..core.errors import InvalidInputError
from ..interaction import gizmo_math, snap_math
from .common import object_mode
from .registry import Tool
from .transform_base import (AXES, TransformTool, pivot_mode_property, pivot_point_property)


class BDM_OT_rotate(TransformTool, bpy.types.Operator):
    bl_idname = "bdm.rotate"
    bl_label = "Rotate"
    bl_description = "Rotate selected bodies and curves around the pivot"
    value_kind = "ANGLE"
    value_name = "Angle"
    grab_key = "R"
    hint = ("Drag a ring, or X Y Z, R free  |  type degrees  |  Ctrl: 5 degree steps  |  "
            "P pick pivot  |  O pivot mode  |  Enter confirm  |  Esc cancel")

    value: bpy.props.FloatProperty(name="Angle", subtype="ANGLE")
    axis: bpy.props.EnumProperty(
        name="Axis", items=[(a, a.title(), "") for a in ("X", "Y", "Z", "VIEW")], default="Z"
    )
    view_axis: bpy.props.FloatVectorProperty(size=3, default=(0, 0, 1), options={"HIDDEN"})
    pivot: pivot_mode_property()
    pivot_point: pivot_point_property()

    def prepare(self, context):
        super().prepare(context)
        self._turned = Matrix.Identity(4)  # accumulated rotation, about the pivot
        if hasattr(self, "_typed") and context.region_data is not None:
            self.axis = "VIEW"
            self.view_axis = self.view_axis_towards_viewer(context)

    def default_value(self):
        return 0.0

    def _vector(self):
        return Vector(self.view_axis) if self.axis == "VIEW" else AXES[self.axis]

    def value_from_mouse(self, context, mouse):
        center = self.screen(context, self._pivot)
        if center is None:
            return 0.0
        angle = gizmo_math.screen_angle(center, self._start, mouse, self._vector(),
                                        -self.view_axis_towards_viewer(context))
        if self._ctrl:
            angle = snap_math.round_to(angle, math.radians(1.0 if self._shift else 5.0))
        return angle

    def _rotation(self, value):
        return Matrix.Rotation(value, 4, self._vector().normalized()) @ self._turned

    def fold(self):
        self._turned = self._rotation(self._current)

    def preview(self, context, value):
        rotation = self._rotation(value)
        self.set_world([
            Matrix.Translation(self.pivot_for(obj)) @ rotation
            @ Matrix.Translation(-self.pivot_for(obj))
            for obj in self.objects
        ])

    def apply(self, context, value):
        if self._rotation(value).to_quaternion().angle < 1e-6 and abs(value) < 1e-6:
            raise InvalidInputError("The angle is zero: nothing to rotate")
        self.preview(context, value)

    def set_constraint(self, constraint):
        super().set_constraint(constraint)
        name = constraint[1:] if constraint.startswith("R") else constraint
        self.axis = name if name in AXES else "VIEW"

    def gizmo(self, context):
        return gizmo_math.rotate_handles(
            tuple(self._pivot), tuple(tuple(AXES[a]) for a in "XYZ"), self.gizmo_size(context),
            tuple(self.view_axis_towards_viewer(context)))

    def key(self, context, event):
        if event.type in AXES:
            self._fold_live(context)
            self.set_constraint("" if self._constraint == event.type else event.type)
            self.follow_mouse = True
            if not self._typed:
                self._current = self.value_from_mouse(context, self._mouse)
            return True
        return super().key(context, event)

    def extra_fields(self):
        return (("Axis", self.axis.title()), *super().extra_fields())


CLASSES = (BDM_OT_rotate,)
TOOL = Tool("XFM-002", "Rotate", "rotate", "Transform", "bdm.rotate", hotkey={"type": "R"},
            availability=object_mode, description="Rotate bodies and curves")
