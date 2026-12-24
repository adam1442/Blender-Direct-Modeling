# SPDX-License-Identifier: GPL-3.0-or-later
"""Frame selection (VIEW-001) and perspective toggle (VIEW-002)."""

import bpy

from .registry import Tool


class BDM_OT_view(bpy.types.Operator):
    bl_idname = "bdm.view"
    bl_label = "View"
    bl_description = "Viewport helpers"

    action: bpy.props.EnumProperty(
        name="Action",
        items=(("FRAME", "Frame Selected", ""), ("PROJECTION", "Perspective / Ortho", "")),
    )

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D"

    def execute(self, context):
        if self.action == "FRAME":
            bpy.ops.view3d.view_selected("INVOKE_DEFAULT")
        else:
            bpy.ops.view3d.view_persportho()
        return {"FINISHED"}


CLASSES = (BDM_OT_view,)
TOOLS = (
    Tool("VIEW-001", "Frame Selected", "frame", "View", "bdm.view", hotkey={"type": "HOME"},
         props={"action": "FRAME"}, description="Zoom to the selection"),
    Tool("VIEW-002", "Persp / Ortho", "projection", "View", "bdm.view",
         props={"action": "PROJECTION"}, description="Toggle the projection"),
)
