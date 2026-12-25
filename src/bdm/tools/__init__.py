# SPDX-License-Identifier: GPL-3.0-or-later
"""One module per tool. bpy is imported lazily so the registry stays testable."""

import importlib

from . import registry

# Registration order is the toolbar order inside each group.
MODULES = (
    "select_modes", "select_tools", "sketch_tools", "curve_tools", "plane_tools", "add_box", "add_primitives", "extrude", "revolve", "boolean", "split", "fillet", "offset",
    "delete", "body_tools", "move", "rotate", "scale", "align", "view_tools", "system",
)


def _modules():
    return [importlib.import_module(f"{__name__}.{name}") for name in MODULES]


def _tools_of(module):
    return getattr(module, "TOOLS", None) or (module.TOOL,)


def register():
    import bpy

    for module in _modules():
        for cls in module.CLASSES:
            bpy.utils.register_class(cls)
        for tool in _tools_of(module):
            registry.register(tool)


def unregister():
    import bpy

    registry.clear()
    for module in reversed(_modules()):
        for cls in reversed(module.CLASSES):
            bpy.utils.unregister_class(cls)
