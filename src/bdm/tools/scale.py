# SPDX-License-Identifier: GPL-3.0-or-later
"""Scale (XFM-003).

Uniform scale stays on the object (the transform rule). Scaling along one axis
uses the body's own axis, about the pivot, and is baked into the exact geometry.
"""

import math

import bpy
from mathutils import Matrix, Vector

from ..bridge import document
from ..core import transform
from ..core.errors import InvalidInputError
from ..interaction import gizmo_math, snap_math
from ..interaction.state import ui
from .common import object_mode
from .registry import Tool
from .transform_base import (AXES, TransformTool, pivot_mode_property, pivot_point_property)


class BDM_OT_scale(TransformTool, bpy.types.Operator):
    bl_idname = "bdm.scale"
    bl_label = "Scale"
    bl_description = "Scale selected bodies and curves about the pivot"
    value_kind = "FACTOR"
    value_name = "Factor"
    grab_key = "S"
    hint = ("Drag a handle, or X Y Z body axis, S uniform  |  type a factor  |  Ctrl: 0.1 steps  |  "
            "P pick pivot  |  O pivot mode  |  Enter confirm  |  Esc cancel")

    value: bpy.props.FloatProperty(name="Factor", default=1.0)
    axis: bpy.props.EnumProperty(
        name="Axis", items=[(a, a.title(), "") for a in ("ALL", "X", "Y", "Z")],
        options={"SKIP_SAVE"},
    )
    pivot: pivot_mode_property()
    pivot_point: pivot_point_property()

    def prepare(self, context):
        super().prepare(context)
        self._done_factors = (1.0, 1.0, 1.0)

    def default_value(self):
        return 1.0

    def value_from_mouse(self, context, mouse):
        center = self.screen(context, self._pivot)
        if center is None:
            return 1.0
        start = max(math.dist(self._start, center), 20.0)
        factor = max(1.0 + (math.dist(mouse, center) - math.dist(self._start, center)) / start, 0.01)
        if self._ctrl:
            factor = max(snap_math.round_to(factor, 0.01 if self._shift else 0.1), 0.01)
        return factor

    def _factors(self, value):
        return tuple(done * (value if self.axis in ("ALL", name) else 1.0)
                     for name, done in zip("XYZ", self._done_factors))

    def fold(self):
        self._done_factors = self._factors(self._current)

    def _local_scale(self, obj, matrix, factors):
        """Scaling about the pivot along the body's own axes, in object space."""
        pivot = matrix.inverted_safe() @ self.pivot_for(obj)
        return (Matrix.Translation(pivot) @ Matrix.Diagonal((*factors, 1.0))
                @ Matrix.Translation(-pivot))

    def preview(self, context, value):
        if value <= 1e-4:
            raise InvalidInputError("The factor must be greater than zero")
        factors = self._factors(value)
        for obj, _, matrix in self._saved:
            obj.matrix_world = matrix @ self._local_scale(obj, matrix, factors)

    def apply(self, context, value):
        if value <= 1e-4:
            raise InvalidInputError("The factor must be greater than zero")
        factors = self._factors(value)
        if all(abs(f - 1.0) < 1e-6 for f in factors):
            raise InvalidInputError("The factor is 1: nothing to scale")
        self.restore(context)
        if transform.is_uniform(factors):
            self.preview(context, value)
            return
        prepared, plain = [], []
        for obj, channels, matrix in self._saved:
            local = self._local_scale(obj, matrix, factors)
            if document.has_shape(obj) and transform.is_uniform(channels["scale"]):
                linear = tuple(tuple(local[r][c] for c in range(3)) for r in range(3))
                shape = transform.apply_affine(
                    document.get_shape(obj), linear, tuple(local.translation), "Scale")
                prepared.append(
                    (obj, document.prepare(shape, obj.get(document.PROP_QUALITY, "NORMAL"))))
            else:
                plain.append((obj, matrix @ local))
        for obj, result in prepared:
            document.commit(obj, result)
        for obj, matrix in plain:
            obj.matrix_world = matrix
        ui.selection.clear()

    def set_constraint(self, constraint):
        super().set_constraint(constraint)
        self.axis = constraint if constraint in AXES else "ALL"

    def gizmo(self, context):
        return gizmo_math.scale_handles(
            tuple(self._pivot), self.body_axes(), self.gizmo_size(context),
            tuple(self.view_axis_towards_viewer(context)))

    def key(self, context, event):
        if event.type in AXES:
            self.restore(context)
            self._fold_live(context)
            self.set_constraint("" if self._constraint == event.type else event.type)
            self.follow_mouse = True
            if not self._typed:
                self._current = self.value_from_mouse(context, self._mouse)
            return True
        return super().key(context, event)

    def extra_fields(self):
        return (("Axis", "uniform" if self.axis == "ALL" else f"body {self.axis}"),
                *super().extra_fields())


CLASSES = (BDM_OT_scale,)
TOOL = Tool("XFM-003", "Scale", "scale", "Transform", "bdm.scale", hotkey={"type": "S"},
            availability=object_mode, description="Scale bodies and curves")
