# SPDX-License-Identifier: GPL-3.0-or-later
"""Interface state shared by the router, the tools and the drawing code (no bpy)."""

from dataclasses import dataclass, field

from ..core.selection import Selection
from .snap_math import Settings as SnapSettings


@dataclass
class ToolHud:
    """What the contextual panel and hint bar show for the running tool."""

    title: str
    fields: tuple = ()   # ((label, text), ...)
    options: tuple = ()  # ((option_id, label, active), ...)
    hint: str = ""


@dataclass
class SketchOverlay:
    """Preview geometry of sketch and curve tools, in world coordinates."""

    lines: list = field(default_factory=list)    # the result
    guides: list = field(default_factory=list)   # helper polygons
    removed: list = field(default_factory=list)  # parts that will disappear
    points: list = field(default_factory=list)   # markers
    labels: list = field(default_factory=list)   # (world point, [text lines])
    dashed: bool = False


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
    snap: SnapSettings = field(default_factory=SnapSettings)
    through: bool = False           # select and snap through geometry
    preselect: tuple = None         # (body id, kind, sub id or -1) under the mouse
    region_shape: tuple = ()        # box or lasso being dragged, region pixels
    crossing: bool = False
    gizmo: tuple = ()               # handles of the running tool
    hot_handle: str = ""
    indicator: tuple = None         # (snap kind, world point)
    sketch: SketchOverlay = None    # preview of a running sketch or curve tool

    def say(self, message, error=False):
        self.message, self.error = message, error

    def reset(self):
        self.__init__()


ui = UIState()
