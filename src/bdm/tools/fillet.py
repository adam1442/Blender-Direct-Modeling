# SPDX-License-Identifier: GPL-3.0-or-later
"""Constant fillet (MOD-001) and chamfer (MOD-003)."""

import math

import bpy

from ..bridge import document
from ..core import ops
from ..core.errors import InvalidInputError
from ..interaction import picking
from ..interaction.modal import ShapeTool
from .common import object_mode
from .registry import Tool


class BDM_OT_fillet(ShapeTool, bpy.types.Operator):
    bl_idname = "bdm.fillet"
    bl_label = "Fillet"
    bl_description = "Round or chamfer selected edges (or all edges of selected faces)"
    value_name = "Radius"
    hint = "Drag or type  |  C fillet/chamfer  |  Enter / LMB / RMB confirm  |  Esc cancel"

    kind: bpy.props.EnumProperty(
        name="Type", items=(("FILLET", "Fillet", ""), ("CHAMFER", "Chamfer", ""))
    )

    def prepare(self, context):
        super().prepare(context)
        self.targets = picking.selected_refs(context, "edge")
        if not self.targets:
            self.targets = [
                (obj, ops.face_edges(document.get_shape(obj), ids))
                for obj, ids in picking.selected_refs(context, "face")
            ]
        if not self.targets:
            raise InvalidInputError("Press 2 and click edges (or 3 and a face) to fillet")

    def value_from_mouse(self, context, mouse):
        return math.dist(mouse, self._start) * self._world_per_pixel

    def default_value(self):
        return 0.0

    def is_idle(self, value):
        return value < 1e-5

    def compute(self, context, value):
        build = ops.fillet_edges if self.kind == "FILLET" else ops.chamfer_edges
        return [
            (obj, build(document.get_shape(obj), ids, self.local(obj, value)))
            for obj, ids in self.targets
        ]

    def hud_options(self):
        return (("FILLET", "Fillet", self.kind == "FILLET"),
                ("CHAMFER", "Chamfer", self.kind == "CHAMFER"))

    def hud_option(self, context, option_id):
        self.kind = option_id

    def key(self, context, event):
        if event.type != "C" or self._typed:
            return False
        self.kind = "CHAMFER" if self.kind == "FILLET" else "FILLET"
        return True


CLASSES = (BDM_OT_fillet,)
TOOLS = (
    Tool("MOD-001", "Fillet", "fillet", "Modify", "bdm.fillet", hotkey={"type": "B"},
         props={"kind": "FILLET"}, availability=object_mode, description="Round edges"),
    Tool("MOD-003", "Chamfer", "chamfer", "Modify", "bdm.fillet", props={"kind": "CHAMFER"},
         availability=object_mode, description="Bevel edges flat"),
)
