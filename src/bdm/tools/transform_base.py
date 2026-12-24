# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared part of Move, Rotate, Scale and Duplicate: bodies, pivot, gizmo drags.

They act on whole selected bodies (solids and curves alike). A drag stays "live"
so a typed value can still replace it; starting another constraint folds it into
the accumulated transform.
"""

import bpy
from bpy_extras import view3d_utils
from mathutils import Matrix, Vector

from ..core.errors import InvalidInputError
from ..interaction.modal import ModalTool
from ..interaction.state import ui

AXES = {"X": Vector((1, 0, 0)), "Y": Vector((0, 1, 0)), "Z": Vector((0, 0, 1))}
_CHANNELS = ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale")

PIVOTS = (
    ("MEDIAN", "Median", "Centre of the selection"),
    ("ACTIVE", "Active", "Centre of the active body"),
    ("CURSOR", "3D Cursor", ""),
    ("ORIGIN", "World Origin", ""),
    ("INDIVIDUAL", "Individual", "Each body around its own centre"),
    ("PICKED", "Picked Point", "A point chosen with snapping (P)"),
)


def pivot_mode_property():
    return bpy.props.EnumProperty(name="Pivot", items=PIVOTS, default="MEDIAN")  # remembered


def pivot_point_property():
    return bpy.props.FloatVectorProperty(
        name="Pivot Point", subtype="TRANSLATION", size=3, options={"SKIP_SAVE"})


def _has_selected_parent(obj, selected):
    parent = obj.parent
    while parent is not None:
        if parent in selected:
            return True
        parent = parent.parent
    return False


def selection_roots(context):
    """Selected objects whose parents are not also selected."""
    selected = set(context.selected_objects)
    return [o for o in context.selected_objects if not _has_selected_parent(o, selected)]


def center_of(obj):
    return obj.matrix_world @ (sum((Vector(c) for c in obj.bound_box), Vector()) / 8.0)


class TransformTool(ModalTool):
    grab_key = ""  # pressing the tool's own key again follows the mouse freely

    def targets(self, context):
        objects = selection_roots(context)
        if not objects:
            raise InvalidInputError("Select a body first (press 4 and click it)")
        return objects

    def prepare(self, context):
        self.objects = self.targets(context)
        context.view_layer.update()
        self._saved = [
            (obj, {name: tuple(getattr(obj, name)) for name in _CHANNELS}, obj.matrix_world.copy())
            for obj in self.objects
        ]
        self._centers = {obj: center_of(obj) for obj in self.objects}
        self._active = context.view_layer.objects.active
        self._cursor = context.scene.cursor.location.copy()
        if hasattr(self, "_typed") and self.pivot == "PICKED":
            self.pivot = "MEDIAN"  # a picked point is only valid for one run
        self._pivot = self.common_pivot()
        self._constraint = ""  # "", "X", "PZ" (plane), "RZ" (ring), "ALL"
        self._live = False     # a finished drag that typing may still replace
        if hasattr(self, "_typed"):  # interactive
            from ..interaction.mode import session

            # In the mode the gizmo leads; without it (panel use) grab at once.
            self.follow_mouse = not session.active

    def common_pivot(self):
        mode = self.pivot
        if mode == "ACTIVE" and self._active in self._centers:
            return self._centers[self._active].copy()
        if mode == "CURSOR":
            return self._cursor.copy()
        if mode == "ORIGIN":
            return Vector()
        if mode == "PICKED":
            return Vector(self.pivot_point)
        return sum(self._centers.values(), Vector()) / len(self._centers)

    def pivot_for(self, obj):
        return self._centers[obj] if self.pivot == "INDIVIDUAL" else self._pivot

    def body_axes(self):
        """World directions of the active body's own axes."""
        obj = self._active if self._active in self._centers else self.objects[0]
        matrix = next(m for o, _, m in self._saved if o == obj).to_3x3()
        return tuple(tuple((matrix @ AXES[a]).normalized()) for a in "XYZ")

    def view_axis_towards_viewer(self, context):
        return context.region_data.view_rotation @ Vector((0, 0, 1))

    def screen(self, context, point):
        return view3d_utils.location_3d_to_region_2d(context.region, context.region_data, point)

    def mouse_ray(self, context, mouse):
        region, data = context.region, context.region_data
        return (view3d_utils.region_2d_to_origin_3d(region, data, mouse),
                view3d_utils.region_2d_to_vector_3d(region, data, mouse))

    def set_world(self, matrices):
        for (obj, _, matrix), transform in zip(self._saved, matrices):
            obj.matrix_world = transform @ matrix

    def restore(self, context):
        for obj, channels, _ in getattr(self, "_saved", []):
            for name, value in channels.items():
                setattr(obj, name, value)

    def snap_exclude(self):
        return tuple(self.objects)

    # --- constraints, drags and pivot -----------------------------------
    def fold(self):
        """Make the live drag permanent; overridden per tool."""

    def _fold_live(self, context, typed_too=False):
        """Fold a finished drag. A value typed with no drag yet follows the new
        constraint instead (``G 2 X``), unless another drag starts."""
        if self._live or (typed_too and self._typed):
            self.fold_value(context)
        self._live = False

    def fold_value(self, context):
        if self._typed:
            typed = self._typed_value(context)
            if typed is not None:
                self._current = typed
        self.fold()
        self._typed.clear()
        self._current = self.default_value()
        self._start = self._mouse

    def drag_start(self, context, handle):
        self._fold_live(context, typed_too=True)
        self.set_constraint(handle.id)
        self._start = self._mouse

    def drag_end(self, context):
        self._live = True

    def set_constraint(self, constraint):
        self._constraint = constraint

    def point_picked(self, context, point):
        self._fold_live(context, typed_too=True)
        self.pivot = "PICKED"
        self.pivot_point = point
        self._pivot = Vector(point)
        ui.say("Pivot set")

    def key(self, context, event):
        if event.type == self.grab_key and not event.shift and not event.alt:
            self._fold_live(context, typed_too=True)
            self.set_constraint("")
            self.follow_mouse = True
            self._start = self._mouse
            return True
        if event.type == "P":
            self.begin_pick(context)
            return True
        if event.type == "O":
            self.hud_option(context, "pivot")
            return True
        return False

    def hud_options(self):
        label = next(name for key, name, _ in PIVOTS if key == self.pivot)
        return (("pivot", f"Pivot: {label}", False), ("pick", "Pick pivot (P)", False))

    def hud_option(self, context, option_id):
        if option_id == "pick":
            self.begin_pick(context)
        elif option_id == "pivot":
            self._fold_live(context)
            modes = [key for key, _, _ in PIVOTS if key != "PICKED"]
            current = modes.index(self.pivot) if self.pivot in modes else -1
            self.pivot = modes[(current + 1) % len(modes)]
            self.restore(context)
            self._pivot = self.common_pivot()

    def extra_fields(self):
        if ui.selection.mode != "BODY":
            return (("Note", "whole bodies move"),)
        return ()
