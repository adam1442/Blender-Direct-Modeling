# SPDX-License-Identifier: GPL-3.0-or-later
"""Move (XFM-001) and Duplicate (ORG-001)."""

import bpy
from mathutils import Matrix, Vector

from ..bridge import document
from ..core.errors import InvalidInputError
from ..interaction import gizmo_math, snap_math, snapping
from ..interaction.state import ui
from .common import object_mode
from .registry import Tool
from .transform_base import (AXES, TransformTool, pivot_mode_property, pivot_point_property,
                             selection_roots)

_HINT = ("Drag an arrow or plane, or X Y Z (Shift: plane), G free  |  type a distance  |  "
         "P base point  |  Ctrl / Shift+Tab snap  |  Enter confirm  |  Esc cancel")


class MoveBase(TransformTool):
    hint = _HINT
    grab_key = "G"
    uses_snap = True

    def prepare(self, context):
        super().prepare(context)
        self._done_offset, self._free = Vector(), Vector()

    def point_picked(self, context, point):
        super().point_picked(context, point)
        # The point was picked on the already moved bodies.
        self._pivot = Vector(point) - self._done_offset
        self.pivot_point = self._pivot

    def default_value(self):
        self._free = Vector()
        return 0.0

    def _axis(self):
        constraint = self._constraint
        return (constraint[-1], constraint.startswith("P")) if constraint else ("", False)

    def _constrain(self, delta):
        axis, plane = self._axis()
        if not axis:
            return delta
        along = AXES[axis] * delta.dot(AXES[axis])
        return delta - along if plane else along

    def _mouse_delta(self, context, mouse):
        from bpy_extras import view3d_utils

        axis, plane = self._axis()
        anchor = self._pivot + self._done_offset
        ray_a, ray_b = self.mouse_ray(context, self._start), self.mouse_ray(context, mouse)
        if axis and not plane:
            a = gizmo_math.axis_param(*ray_a, anchor, AXES[axis])
            b = gizmo_math.axis_param(*ray_b, anchor, AXES[axis])
            return AXES[axis] * (b - a) if a is not None and b is not None else Vector()
        if axis:
            a = gizmo_math.ray_plane(*ray_a, anchor, AXES[axis])
            b = gizmo_math.ray_plane(*ray_b, anchor, AXES[axis])
            if a is not None and b is not None:
                return Vector(b) - Vector(a)
        region, data = context.region, context.region_data
        a = view3d_utils.region_2d_to_location_3d(region, data, self._start, anchor)
        b = view3d_utils.region_2d_to_location_3d(region, data, mouse, anchor)
        return self._constrain(b - a)

    def value_from_mouse(self, context, mouse):
        found = None if self._shift else self.snap(context)
        if found and found[0] == "grid":
            self._free = self._to_grid(context, self._mouse_delta(context, mouse))
        elif found:  # the base point goes to the target
            self._free = self._constrain(found[1] - self._pivot - self._done_offset)
        else:
            self._free = self._mouse_delta(context, mouse)
        axis, plane = self._axis()
        return self._free.dot(AXES[axis]) if axis and not plane else self._free.length

    def _to_grid(self, context, delta):
        """Put the base point on grid steps along the axes that are free to move."""
        anchor = self._pivot + self._done_offset
        target = anchor + delta
        step = snapping.grid_step_at(context, context.region, context.region_data, anchor,
                                     context.preferences.system.ui_scale)
        axis, plane = self._axis()
        for index, name in enumerate("XYZ"):
            if not axis or (name != axis if plane else name == axis):
                target[index] = snap_math.round_to(target[index], step)
        ui.indicator = ("grid", target)
        return target - anchor

    def _delta(self, value):
        if not self._typed:
            return self._free.copy()
        axis, plane = self._axis()
        if plane:  # a typed distance goes along the drag direction inside the plane
            other = AXES["XYZ".replace(axis, "")[0]]
            return (self._free.normalized() if self._free.length else other) * value
        return AXES[axis or "X"] * value

    def fold(self):
        self._done_offset += self._delta(self._current)

    def _move(self, vector):
        self.set_world([Matrix.Translation(vector)] * len(self._saved))

    def preview(self, context, value):
        self._move(self._done_offset + self._delta(value))

    def apply(self, context, value):
        if hasattr(self, "_typed"):  # interactive: the drags, mouse or typed value decide
            self.offset = self._done_offset + self._delta(value)
        vector = Vector(self.offset)
        if vector.length < 1e-7 and not self.allow_zero:
            raise InvalidInputError("The distance is zero: nothing to move")
        self._move(vector)

    allow_zero = False

    def gizmo(self, context):
        origin = self._pivot + self._done_offset + self._delta(self._current)
        return gizmo_math.move_handles(
            tuple(origin), tuple(tuple(AXES[a]) for a in "XYZ"), self.gizmo_size(context))

    def key(self, context, event):
        if event.type in AXES:
            constraint = ("P" if event.shift else "") + event.type
            self._fold_live(context)
            self.set_constraint("" if self._constraint == constraint else constraint)
            self.follow_mouse = True
            if not self._typed:
                self._current = self.value_from_mouse(context, self._mouse)
            return True
        return super().key(context, event)

    def extra_fields(self):
        axis, plane = self._axis()
        if axis and plane:
            axis = "XYZ".replace(axis, "") + " plane"
        snap = "off"
        if ui.snap.enabled:
            snap = snap_math.LABELS[ui.indicator[0]] if ui.indicator else "on"
        total = self._done_offset + self._delta(self._current)
        return (("Axis", axis or "free"), ("Total", f"{total.x:.3g}, {total.y:.3g}, {total.z:.3g}"),
                ("Snap", snap), *super().extra_fields())

    def hud_options(self):
        kinds = tuple((f"snap:{kind}", snap_math.LABELS[kind], kind in ui.snap.kinds)
                      for kind in snap_math.KINDS)
        return (*super().hud_options(), ("snap", "Snapping", ui.snap.enabled), *kinds)

    def hud_option(self, context, option_id):
        if option_id == "snap":
            ui.snap.enabled = not ui.snap.enabled
        elif option_id.startswith("snap:"):
            ui.snap.toggle(option_id[5:])
        else:
            super().hud_option(context, option_id)


class BDM_OT_move(MoveBase, bpy.types.Operator):
    bl_idname = "bdm.move"
    bl_label = "Move"
    bl_description = "Move selected bodies and curves"

    offset: bpy.props.FloatVectorProperty(
        name="Offset", subtype="TRANSLATION", size=3, options={"SKIP_SAVE"})
    value: bpy.props.FloatProperty(options={"HIDDEN"})
    pivot: pivot_mode_property()
    pivot_point: pivot_point_property()


class BDM_OT_duplicate(MoveBase, bpy.types.Operator):
    bl_idname = "bdm.duplicate"
    bl_label = "Duplicate"
    bl_description = "Copy selected bodies and curves, then move the copies"
    allow_zero = True

    offset: bpy.props.FloatVectorProperty(
        name="Offset", subtype="TRANSLATION", size=3, options={"SKIP_SAVE"})
    value: bpy.props.FloatProperty(options={"HIDDEN"})
    pivot: pivot_mode_property()
    pivot_point: pivot_point_property()

    def targets(self, context):
        originals = selection_roots(context)
        if not originals:
            raise InvalidInputError("Select a body first (press 4 and click it)")
        self._originals = originals
        self._original_active = context.view_layer.objects.active
        self._copies = []
        for obj in originals:
            copy = obj.copy()
            if obj.data is not None:
                copy.data = obj.data.copy()
            if document.has_shape(copy):
                copy[document.PROP_ID] = document.new_id()
            for collection in obj.users_collection or (context.collection,):
                collection.objects.link(copy)
            self._copies.append(copy)
        for obj, copy in zip(originals, self._copies):
            obj.select_set(False)
            copy.select_set(True)
            if obj == self._original_active:
                context.view_layer.objects.active = copy
        return list(self._copies)

    def discard(self, context):
        for copy in getattr(self, "_copies", []):
            data = copy.data
            bpy.data.objects.remove(copy)
            if isinstance(data, bpy.types.Mesh) and not data.users:
                bpy.data.meshes.remove(data)
        for obj in getattr(self, "_originals", []):
            obj.select_set(True)
        if getattr(self, "_originals", None):
            context.view_layer.objects.active = self._original_active
        self._copies, self._saved = [], []

    def restore(self, context):
        if getattr(self, "_copies", None):
            super().restore(context)


CLASSES = (BDM_OT_move, BDM_OT_duplicate)
TOOLS = (
    Tool("XFM-001", "Move", "move", "Transform", "bdm.move", hotkey={"type": "G"},
         availability=object_mode, description="Move bodies and curves"),
    Tool("ORG-001", "Duplicate", "duplicate", "Transform", "bdm.duplicate",
         hotkey={"type": "D", "shift": True}, availability=object_mode,
         description="Copy bodies and curves"),
)
