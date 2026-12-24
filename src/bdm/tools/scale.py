# SPDX-License-Identifier: GPL-3.0-or-later
"""Scale (XFM-003).

Uniform scale stays on the object (the transform rule). Scaling along one axis
uses the body's own axis and is baked into the exact geometry.
"""

import math

import bpy
from bpy_extras import view3d_utils
from mathutils import Matrix, Vector

from ..bridge import document
from ..core import transform
from ..core.errors import InvalidInputError
from ..interaction.state import ui
from .common import object_mode
from .registry import Tool
from .transform_base import AXES, TransformTool


class BDM_OT_scale(TransformTool, bpy.types.Operator):
    bl_idname = "bdm.scale"
    bl_label = "Scale"
    bl_description = "Scale selected bodies"
    value_kind = "FACTOR"
    value_name = "Factor"
    hint = "X Y Z body axis  |  type a factor  |  Enter / LMB / RMB confirm  |  Esc cancel"

    value: bpy.props.FloatProperty(name="Factor", default=1.0)
    axis: bpy.props.EnumProperty(
        name="Axis", items=[(a, a.title(), "") for a in ("ALL", "X", "Y", "Z")]
    )

    def default_value(self):
        return 1.0

    def value_from_mouse(self, context, mouse):
        center = view3d_utils.location_3d_to_region_2d(context.region, context.region_data, self._pivot)
        if center is None:
            return 1.0
        start = max(math.dist(self._start, center), 20.0)
        return max(1.0 + (math.dist(mouse, center) - math.dist(self._start, center)) / start, 0.01)

    def _factors(self, value):
        return tuple(value if self.axis in ("ALL", name) else 1.0 for name in "XYZ")

    def preview(self, context, value):
        if value <= 1e-4:
            raise InvalidInputError("The factor must be greater than zero")
        factors = self._factors(value)
        if self.axis == "ALL":
            grow = (Matrix.Translation(self._pivot) @ Matrix.Scale(value, 4)
                    @ Matrix.Translation(-self._pivot))
            for obj, _, matrix in self._saved:
                obj.matrix_world = grow @ matrix
        else:
            self.restore(context)
            for obj, channels, _ in self._saved:
                obj.scale = Vector([s * f for s, f in zip(channels["scale"], factors)])

    def apply(self, context, value):
        if value <= 1e-4:
            raise InvalidInputError("The factor must be greater than zero")
        if abs(value - 1.0) < 1e-6:
            raise InvalidInputError("The factor is 1: nothing to scale")
        self.restore(context)
        if self.axis == "ALL":
            self.preview(context, value)
            return
        factors = self._factors(value)
        prepared, plain = [], []
        for obj, channels, _ in self._saved:
            if document.has_shape(obj) and transform.is_uniform(channels["scale"]):
                shape = transform.bake_scale(document.get_shape(obj), factors)
                prepared.append((obj, document.prepare(shape, obj.get(document.PROP_QUALITY, "NORMAL"))))
            else:
                plain.append((obj, channels))
        for obj, result in prepared:
            document.commit(obj, result)
        for obj, channels in plain:
            obj.scale = [s * f for s, f in zip(channels["scale"], factors)]
        ui.selection.clear()

    def key(self, context, event):
        if event.type not in AXES:
            return False
        self.restore(context)
        self.axis = "ALL" if self.axis == event.type else event.type
        return True

    def extra_fields(self):
        return (("Axis", "uniform" if self.axis == "ALL" else f"body {self.axis}"),
                *super().extra_fields())


CLASSES = (BDM_OT_scale,)
TOOL = Tool("XFM-003", "Scale", "scale", "Transform", "bdm.scale", hotkey={"type": "S"},
            availability=object_mode, description="Scale bodies")
