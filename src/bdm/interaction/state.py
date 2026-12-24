# SPDX-License-Identifier: GPL-3.0-or-later
"""Interface state shared by the router, the tools and the drawing code (no bpy)."""

from dataclasses import dataclass, field

from ..core.selection import Selection


@dataclass
class ToolHud:
    """What the contextual panel and hint bar show for the running tool."""

    title: str
    fields: tuple = ()   # ((label, text), ...)
    options: tuple = ()  # ((option_id, label, active), ...)
    hint: str = ""


@dataclass
class UIState:
    selection: Selection = field(default_factory=Selection)
    flyout: str = ""      # open toolbar group
    rail_scroll: float = 0.0
    flyout_scroll: float = 0.0
    hover: str = ""       # widget id under the mouse
    mouse: tuple = (0, 0)
    message: str = ""
    error: bool = False
    hud: ToolHud = None   # set while a tool is running

    def say(self, message, error=False):
        self.message, self.error = message, error

    def reset(self):
        self.__init__()


ui = UIState()
