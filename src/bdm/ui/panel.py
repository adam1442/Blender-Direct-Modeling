# SPDX-License-Identifier: GPL-3.0-or-later
import bpy

from ..tools import registry


class BDM_PT_toolbar(bpy.types.Panel):
    bl_idname = "BDM_PT_toolbar"
    bl_label = "Direct Modeling"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "BDM"

    def draw(self, context):
        for group, tools in registry.grouped().items():
            box = self.layout.box()
            box.label(text=group)
            for tool in tools:
                row = box.row()
                row.enabled = tool.availability(context)
                row.operator(tool.operator, text=tool.label, icon=tool.icon)
