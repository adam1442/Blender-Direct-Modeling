# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender Direct Modeling: registration only.

Nothing here imports bpy or OCP at module level, so ``bdm.core`` can be
imported by plain CPython in unit tests.
"""


def register():
    from . import interaction, tools, ui
    from .bridge import sync

    sync.register()
    tools.register()
    ui.register()
    interaction.register()


def unregister():
    from . import interaction, tools, ui
    from .bridge import sync

    interaction.unregister()
    ui.unregister()
    tools.unregister()
    sync.unregister()
