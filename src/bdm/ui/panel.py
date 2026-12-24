# SPDX-License-Identifier: GPL-3.0-or-later
"""Header button and the standard Blender panel that lists every tool."""

import bpy

from ..interaction.mode import session
from ..tools import registry


def _mode_button(layout):
    if session.active:
        layout.operator("bdm.exit", text="Exit Direct Modeling", icon="LOOP_BACK")
    else:
        layout.operator("bdm.enter", text="Direct Modeling", icon="MESH_CUBE")


def draw_header(self, _context):
    _mode_button(self.layout)


class BDM_PT_toolbar(bpy.types.Panel):
    bl_idname = "BDM_PT_toolbar"
    bl_label = "Direct Modeling"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "BDM"

    def draw(self, context):
        _mode_button(self.layout)
        for group, tools in registry.grouped().items():
            box = self.layout.box()
            box.label(text="Selection Mode" if group == "Select" else group)
            column = box.column(align=True)
            for tool in tools:
                row = column.row()
                row.enabled = tool.availability(context)
                row.operator_context = "INVOKE_DEFAULT"
                props = row.operator(tool.operator, text=tool.label)
                for name, value in tool.props.items():
                    setattr(props, name, value)
        self.layout.prop(context.scene, "bdm_quality")
        obj = context.active_object
        if obj is not None and obj.type == "MESH" and obj.data.get("bdm_edited"):
            self.layout.label(text="Mesh edited: B-rep is unchanged", icon="ERROR")
            self.layout.label(text="Rebuild Mesh restores it")
