# SPDX-License-Identifier: GPL-3.0-or-later
"""One module per tool family. bpy is imported lazily so the registry stays testable."""

from . import registry


def _modules():
    from . import add_box, add_primitives, body_tools

    return (add_box, add_primitives, body_tools)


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
