# SPDX-License-Identifier: GPL-3.0-or-later
"""Viewport interface, header button and fallback panel."""


def register():
    import bpy

    from .panel import BDM_PT_toolbar, draw_header

    bpy.utils.register_class(BDM_PT_toolbar)
    bpy.types.VIEW3D_HT_header.append(draw_header)


def unregister():
    import bpy

    from .panel import BDM_PT_toolbar, draw_header

    bpy.types.VIEW3D_HT_header.remove(draw_header)
    bpy.utils.unregister_class(BDM_PT_toolbar)
