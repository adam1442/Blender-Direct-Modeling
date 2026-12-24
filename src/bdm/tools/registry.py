# SPDX-License-Identifier: GPL-3.0-or-later
"""The one tool list. Toolbar, keymap and command search are generated from it."""

from dataclasses import dataclass
from typing import Callable, Optional


def _always(context):
    return True


@dataclass(frozen=True)
class Tool:
    id: str
    label: str
    icon: str
    group: str
    operator: str
    hotkey: Optional[dict] = None  # keyword arguments for keymap_items.new
    availability: Callable = _always


_tools = {}


def register(tool):
    if tool.id in _tools:
        raise ValueError(f"Duplicate tool id: {tool.id}")
    _tools[tool.id] = tool


def clear():
    _tools.clear()


def all_tools():
    return list(_tools.values())


def grouped():
    groups = {}
    for tool in _tools.values():
        groups.setdefault(tool.group, []).append(tool)
    return groups
