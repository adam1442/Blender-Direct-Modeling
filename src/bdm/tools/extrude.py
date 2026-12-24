# SPDX-License-Identifier: GPL-3.0-or-later
"""Extrude flat faces (SLD-001)."""

import bpy

from ..bridge import document, sketch
from ..core import ops
from ..core.errors import InvalidInputError
from ..interaction.state import ui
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
        results = []
        for obj, ids in self.targets:
            operation = ops.extrude_profile if sketch.PROP_REGIONS in obj else ops.extrude_faces
            results.append(
                (obj, operation(document.get_shape(obj), ids, self.local(obj, value))))
        return results

    def apply(self, context, value):
        if not any(sketch.PROP_REGIONS in obj for obj, _ in self.targets):
            return super().apply(context, value)
        if self.is_idle(value):
            raise InvalidInputError("Distance is zero: nothing to do")
        results = self.compute(context, value)  # everything fallible comes first
        self.restore(context)
        for obj, shape in results:
            if sketch.PROP_REGIONS in obj:
                new = document.create_object(context, shape, "Extrude")
                new.matrix_world = obj.matrix_world.copy()
            else:
                document.set_shape(obj, shape)
        ui.selection.clear()


CLASSES = (BDM_OT_extrude,)
TOOL = Tool("SLD-001", "Extrude", "extrude", "Solid", "bdm.extrude", hotkey={"type": "E"},
            availability=object_mode, description="Pull or push flat faces")
