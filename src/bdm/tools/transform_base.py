# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared part of Move, Rotate and Scale. They act on whole selected bodies."""

from mathutils import Vector

from ..core.errors import InvalidInputError
from ..interaction.modal import ModalTool
from ..interaction.state import ui

AXES = {"X": Vector((1, 0, 0)), "Y": Vector((0, 1, 0)), "Z": Vector((0, 0, 1))}
_CHANNELS = ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale")


def _has_selected_parent(obj, selected):
    parent = obj.parent
    while parent is not None:
        if parent in selected:
            return True
        parent = parent.parent
    return False


class TransformTool(ModalTool):
    def prepare(self, context):
        selected = set(context.selected_objects)
        self.objects = [o for o in context.selected_objects if not _has_selected_parent(o, selected)]
        if not self.objects:
            raise InvalidInputError("Select a body first (press 4 and click it)")
        context.view_layer.update()
        self._saved = [
            (obj, {name: tuple(getattr(obj, name)) for name in _CHANNELS}, obj.matrix_world.copy())
            for obj in self.objects
        ]
        centers = [
            obj.matrix_world @ (sum((Vector(c) for c in obj.bound_box), Vector()) / 8.0)
            for obj in self.objects
        ]
        self._pivot = sum(centers, Vector()) / len(centers)

    def extra_fields(self):
        if ui.selection.mode != "BODY":
            return (("Note", "whole bodies move"),)
        return ()

    def restore(self, context):
        for obj, channels, _ in getattr(self, "_saved", []):
            for name, value in channels.items():
                setattr(obj, name, value)
