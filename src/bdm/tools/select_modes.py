# SPDX-License-Identifier: GPL-3.0-or-later
"""Selection modes (SEL-001)."""

import bpy

from ..core.selection import MODES
from ..interaction.state import ui
from .registry import Tool


class BDM_OT_select_mode(bpy.types.Operator):
    bl_idname = "bdm.select_mode"
    bl_label = "Selection Mode"
    bl_description = "Choose what a click selects"

    mode: bpy.props.EnumProperty(name="Mode", items=[(m, m.title(), "") for m in MODES])

    def execute(self, context):
        ui.selection.set_mode(self.mode)
        ui.say(f"Selecting: {self.mode.lower()}")
        if context.screen:
            for area in context.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
        return {"FINISHED"}


CLASSES = (BDM_OT_select_mode,)

TOOLS = tuple(
    Tool(
        id=f"SEL-001.{mode.lower()}", label=mode.title(), icon=f"select_{mode.lower()}",
        group="Select", operator="bdm.select_mode", hotkey={"type": key},
        props={"mode": mode}, description=f"Click selects {mode.lower()}s",
    )
    for mode, key in zip(MODES, ("ONE", "TWO", "THREE", "FOUR"))
)
