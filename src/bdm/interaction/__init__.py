# SPDX-License-Identifier: GPL-3.0-or-later
"""The Direct Modeling mode: input router, picking, numeric input and state."""


def register():
    from . import mode, router

    router.register()
    mode.register()


def unregister():
    from . import mode, router

    mode.unregister()
    router.unregister()
