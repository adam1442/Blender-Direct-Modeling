# SPDX-License-Identifier: GPL-3.0-or-later
"""Enter and exit the mode, command search (UI-001) and the Shift+A add menu."""

import bpy

from ..interaction import mode, router
from ..interaction.state import ui
from . import registry
from .registry import Tool


class BDM_OT_enter(bpy.types.Operator):
    bl_idname = "bdm.enter"
    bl_label = "Direct Modeling"
    bl_description = "Enter Direct Modeling"

    @classmethod
    def poll(cls, context):
        return not mode.session.active and context.window is not None

    def execute(self, context):
        area = context.area
        if area is None or area.type != "VIEW_3D":
            area = next((a for a in context.window.screen.areas if a.type == "VIEW_3D"), None)
        if area is None:
            self.report({"ERROR"}, "Open a 3D Viewport first")
            return {"CANCELLED"}
        mode.enter(context.window, area)
        if not bpy.app.background:
            region = mode.window_region(area)
            with context.temp_override(window=context.window, area=area, region=region):
                bpy.ops.bdm.router("INVOKE_DEFAULT")
        ui.say("Direct Modeling: 1-4 selection modes, F search, Shift+A add")
        return {"FINISHED"}


class BDM_OT_exit(bpy.types.Operator):
    bl_idname = "bdm.exit"
    bl_label = "Exit Direct Modeling"
    bl_description = "Leave Direct Modeling and restore the viewport"

    @classmethod
    def poll(cls, context):
        return mode.session.active and ui.hud is None

    def execute(self, context):
        mode.exit()
        return {"FINISHED"}


def _search_items(self, context):
    # Blender needs the strings to stay alive, hence the module-level list.
    _items.clear()
    _items.extend(
        (t.id, f"{t.label}  ({t.group})", t.description)
        for t in registry.all_tools()
        if t.group != "System"
    )
    return _items


_items = []


class BDM_OT_search(bpy.types.Operator):
    bl_idname = "bdm.search"
    bl_label = "Command Search"
    bl_description = "Search every Direct Modeling command"
    bl_property = "command"

    command: bpy.props.EnumProperty(name="Command", items=_search_items)

    def invoke(self, context, _event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        tool = registry.get(self.command)
        if tool is None or context.area is None:
            return {"CANCELLED"}
        router.launch(context, tool, context.window, context.area)
        return {"FINISHED"}


class BDM_MT_add(bpy.types.Menu):
    bl_idname = "BDM_MT_add"
    bl_label = "Add"

    def draw(self, context):
        self.layout.operator_context = "INVOKE_REGION_WIN"
        for tool in registry.all_tools():
            if tool.add_menu:
                self.layout.operator(tool.operator, text=tool.label)


CLASSES = (BDM_OT_enter, BDM_OT_exit, BDM_OT_search, BDM_MT_add)
TOOLS = (
    Tool("SYS-SEARCH", "Command Search", "search", "System", "bdm.search", hotkey={"type": "F"},
         description="Search every command"),
    Tool("SYS-ADD", "Add", "add", "System", "wm.call_menu", hotkey={"type": "A", "shift": True},
         props={"name": "BDM_MT_add"}, description="Add a primitive"),
)
