# SPDX-License-Identifier: GPL-3.0-or-later
"""The one tool list. Toolbar, keymap, add menu and command search come from it."""

from dataclasses import dataclass, field
from typing import Callable, Optional

# Toolbar order. Groups without any registered tool are not shown.
GROUPS = ("Sketch", "Curve", "Plane", "Solid", "Modify", "Surface", "Transform", "View", "IO")


def _always(context):
    return True


@dataclass(frozen=True)
class Tool:
    id: str
    label: str
    icon: str                      # name in ui/icons_data.py
    group: str                     # one of GROUPS, or "Select" / "System" (not in the rail)
    operator: str
    hotkey: Optional[dict] = None  # {"type": "E", "shift": True, ...}
    availability: Callable = _always
    description: str = ""
    props: dict = field(default_factory=dict)  # operator properties
    alt_hotkey: Optional[dict] = None
    add_menu: bool = False
    requires: str = ""             # shown when the tool is not available


_tools = {}


def register(tool):
    if tool.id in _tools:
        raise ValueError(f"Duplicate tool id: {tool.id}")
    _tools[tool.id] = tool


def clear():
    _tools.clear()


def get(tool_id):
    return _tools.get(tool_id)


def all_tools():
    return list(_tools.values())


def grouped():
    """``{group: [tools]}`` in toolbar order; unknown groups follow."""
    groups = {name: [] for name in GROUPS}
    for tool in _tools.values():
        groups.setdefault(tool.group, []).append(tool)
    return {name: tools for name, tools in groups.items() if tools}
