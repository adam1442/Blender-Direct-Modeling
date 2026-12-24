# SPDX-License-Identifier: GPL-3.0-or-later
"""Select all / none, select-through (SEL) and the snapping switch."""

import bpy

from ..interaction import picking
from ..interaction.state import ui
from .common import object_mode
from .registry import Tool


class _Simple:
    bl_options = {"INTERNAL"}

    def execute(self, context):
        self.run(context)
        for area in getattr(context.screen, "areas", ()):
            area.tag_redraw()
        return {"FINISHED"}


class BDM_OT_select_all(_Simple, bpy.types.Operator):
    bl_idname = "bdm.select_all"
    bl_label = "Select All"

    def run(self, context):
        picking.select_all(context)


class BDM_OT_deselect_all(_Simple, bpy.types.Operator):
    bl_idname = "bdm.deselect_all"
    bl_label = "Deselect All"

    def run(self, context):
        picking.deselect_all(context)


class BDM_OT_select_through(_Simple, bpy.types.Operator):
    bl_idname = "bdm.select_through"
    bl_label = "Select Through"

    def run(self, context):
        ui.through = not ui.through
        ui.say("Select through: " + ("on, hidden elements are picked" if ui.through else "off"))


class BDM_OT_toggle_snap(_Simple, bpy.types.Operator):
    bl_idname = "bdm.toggle_snap"
    bl_label = "Toggle Snapping"

    def run(self, context):
        ui.snap.enabled = not ui.snap.enabled
        ui.say("Snapping " + ("on" if ui.snap.enabled else "off"))


CLASSES = (BDM_OT_select_all, BDM_OT_deselect_all, BDM_OT_select_through, BDM_OT_toggle_snap)
TOOLS = (
    Tool("SEL-002", "Through", "through", "Select", "bdm.select_through",
         hotkey={"type": "Z", "alt": True}, availability=object_mode,
         description="Select and snap through geometry"),
    Tool("SNP-001", "Snap", "snap", "Select", "bdm.toggle_snap",
         hotkey={"type": "TAB", "shift": True}, availability=object_mode,
         description="Snapping on or off (hold Ctrl in a tool to invert)"),
    Tool("SEL-003", "Select All", "select_all", "System", "bdm.select_all",
         hotkey={"type": "A"}, availability=object_mode, description="Select everything"),
    Tool("SEL-004", "Deselect All", "deselect", "System", "bdm.deselect_all",
         hotkey={"type": "A", "alt": True}, availability=object_mode,
         description="Clear the selection"),
)
