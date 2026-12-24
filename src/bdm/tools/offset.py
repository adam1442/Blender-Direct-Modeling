# SPDX-License-Identifier: GPL-3.0-or-later
"""Offset faces or whole bodies (MOD-004)."""

import bpy

from ..bridge import document
from ..core import ops
from ..core.errors import InvalidInputError
from ..interaction import picking
from ..interaction.state import ui
from .common import FaceDistanceTool, object_mode, selected_bodies
from .registry import Tool


class BDM_OT_offset(FaceDistanceTool, bpy.types.Operator):
    bl_idname = "bdm.offset"
    bl_label = "Offset"
    bl_description = "Move faces along their normals, or grow and shrink whole bodies"

    def prepare(self, context):
        super().prepare(context)
        self.targets = picking.selected_refs(context, "face")
        if self.targets:
            self.set_pivot(self.targets[0][0], self.targets[0][1][0])
        elif ui.selection.mode == "BODY":
            self.targets = [(obj, []) for obj in selected_bodies(context)]
        if not self.targets:
            raise InvalidInputError("Select faces (3) or bodies (4) to offset")

    def compute(self, context, value):
        return [
            (obj, ops.offset_faces(document.get_shape(obj), ids, self.local(obj, value)))
            for obj, ids in self.targets
        ]


CLASSES = (BDM_OT_offset,)
TOOL = Tool("MOD-004", "Offset", "offset", "Modify", "bdm.offset", hotkey={"type": "O"},
            availability=object_mode, description="Offset faces or bodies")
