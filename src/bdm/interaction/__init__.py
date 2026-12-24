# SPDX-License-Identifier: GPL-3.0-or-later
"""Picking, snapping, gizmos and numeric input. Phase 0 only has the keymap."""

from . import keymap


def register():
    keymap.register()


def unregister():
    keymap.unregister()
