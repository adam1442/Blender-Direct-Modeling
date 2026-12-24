# SPDX-License-Identifier: GPL-3.0-or-later
"""Extrude flat faces (SLD-001)."""

import bpy

from ..bridge import document
from ..core import ops
from .common import FaceDistanceTool, object_mode, require_faces
from .registry import Tool


class BDM_OT_extrude(FaceDistanceTool, bpy.types.Operator):
    bl_idname = "bdm.extrude"
    bl_label = "Extrude"
    bl_description = "Extrude selected flat faces: outwards adds material, inwards cuts"

    def prepare(self, context):
        super().prepare(context)
        self.targets = require_faces(context, "extrude")
        self.set_pivot(self.targets[0][0], self.targets[0][1][0])

    def compute(self, context, value):
        return [
            (obj, ops.extrude_faces(document.get_shape(obj), ids, self.local(obj, value)))
            for obj, ids in self.targets
        ]


CLASSES = (BDM_OT_extrude,)
TOOL = Tool("SLD-001", "Extrude", "extrude", "Solid", "bdm.extrude", hotkey={"type": "E"},
            availability=object_mode, description="Pull or push flat faces")
