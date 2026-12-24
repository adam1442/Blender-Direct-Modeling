# SPDX-License-Identifier: GPL-3.0-or-later
"""Toolbar generated from the tool registry."""


def register():
    import bpy

    from .panel import BDM_PT_toolbar

    bpy.utils.register_class(BDM_PT_toolbar)


def unregister():
    import bpy

    from .panel import BDM_PT_toolbar

    bpy.utils.unregister_class(BDM_PT_toolbar)
