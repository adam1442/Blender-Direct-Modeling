# SPDX-License-Identifier: GPL-3.0-or-later
"""One module per tool. bpy is imported lazily so the registry stays testable."""

from . import registry


def _modules():
    from . import add_box

    return (add_box,)


def register():
    import bpy

    for module in _modules():
        for cls in module.CLASSES:
            bpy.utils.register_class(cls)
        registry.register(module.TOOL)


def unregister():
    import bpy

    registry.clear()
    for module in reversed(_modules()):
        for cls in reversed(module.CLASSES):
            bpy.utils.unregister_class(cls)
