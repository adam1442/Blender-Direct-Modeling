# SPDX-License-Identifier: GPL-3.0-or-later
"""Keymap generated from the tool registry."""

from ..tools import registry

_items = []


def register():
    import bpy

    config = bpy.context.window_manager.keyconfigs.addon
    if config is None:  # background mode
        return
    keymap = config.keymaps.new(name="3D View", space_type="VIEW_3D")
    for tool in registry.all_tools():
        if tool.hotkey:
            item = keymap.keymap_items.new(tool.operator, **tool.hotkey)
            _items.append((keymap, item))


def unregister():
    for keymap, item in _items:
        keymap.keymap_items.remove(item)
    _items.clear()
