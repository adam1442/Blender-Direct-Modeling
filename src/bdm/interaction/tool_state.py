# SPDX-License-Identifier: GPL-3.0-or-later
"""The life cycle of an interactive tool (no bpy).

::

    IDLE -> ACTIVE <-> DRAGGING          (gizmo handle held)
                   <-> PICKING           (choosing a point, e.g. the pivot)
    ACTIVE / DRAGGING / PICKING -> CONFIRMED | CANCELLED | FAILED

Terminal states never change again, so a tool cannot apply or roll back twice.
"""

IDLE, ACTIVE, DRAGGING, PICKING = "IDLE", "ACTIVE", "DRAGGING", "PICKING"
CONFIRMED, CANCELLED, FAILED = "CONFIRMED", "CANCELLED", "FAILED"
_END = {CONFIRMED, CANCELLED, FAILED}
_ALLOWED = {
    IDLE: {ACTIVE, CANCELLED},
    ACTIVE: {DRAGGING, PICKING} | _END,
    DRAGGING: {ACTIVE} | _END,
    PICKING: {ACTIVE} | _END,
}


class ToolState:
    def __init__(self):
        self.name = IDLE

    def to(self, name):
        if name not in _ALLOWED.get(self.name, set()):
            raise RuntimeError(f"Illegal tool state change {self.name} -> {name}")
        self.name = name

    @property
    def running(self):
        return self.name not in _END and self.name != IDLE

    def __eq__(self, other):
        return self.name == other if isinstance(other, str) else self is other

    __hash__ = object.__hash__
