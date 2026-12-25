# SPDX-License-Identifier: GPL-3.0-or-later
"""Extrude (SLD-001) and contextual push/pull (SLD-002)."""

import math

import bpy

from ..bridge import document
from ..core import solids
from ..core.errors import InvalidInputError
from ..interaction import picking, scene_cache
from ..interaction.state import ui
from .common import (Change, ChangeTool, FaceDistanceTool, combine_in_world, is_solid,
                     object_mode, require_faces, shape_in, transformed, world_shape)
from .registry import Tool

_SIDE_LABELS = {"ONE": "One side", "SYMMETRIC": "Symmetric", "BOTH": "Two sides"}
_MODE_LABELS = {"AUTO": "Auto", "NEW": "New", "ADD": "Add", "CUT": "Cut"}
# field -> (operator property, label, value kind)
_FIELDS = {"value": ("Distance", "LENGTH"), "distance2": ("Distance 2", "LENGTH"),
           "draft": ("Draft", "ANGLE")}


def _cycle(names, current):
    names = list(names)
    return names[(names.index(current) + 1) % len(names)]


class BDM_OT_extrude(ChangeTool, FaceDistanceTool, bpy.types.Operator):
    bl_idname = "bdm.extrude"
    bl_label = "Extrude"
    bl_description = "Extrude flat faces or sketch regions, with symmetric, draft and to-object"
    hint = ("S sides  B add/cut/new  T up to a body  Tab next value  |  "
            "Enter / LMB / RMB confirm  |  Esc cancel")

    side: bpy.props.EnumProperty(
        name="Sides", items=[(s, _SIDE_LABELS[s], "") for s in solids.SIDES],
        default="ONE", options={"SKIP_SAVE"})
    distance2: bpy.props.FloatProperty(
        name="Distance 2", subtype="DISTANCE", unit="LENGTH", default=1.0, min=0.0,
        options={"SKIP_SAVE"})
    draft: bpy.props.FloatProperty(
        name="Draft", subtype="ANGLE", default=0.0, min=-math.radians(85),
        max=math.radians(85), options={"SKIP_SAVE"},
        description="Positive widens along the extrusion")
    mode: bpy.props.EnumProperty(
        name="Mode", items=[(m, _MODE_LABELS[m], "") for m in solids.MODES],
        default="AUTO", options={"SKIP_SAVE"})
    to_object: bpy.props.StringProperty(name="Up To Object", options={"SKIP_SAVE"})

    def prepare(self, context):
        super().prepare(context)
        self.targets = require_faces(context, "extrude")
        self.set_pivot(self.targets[0][0], self.targets[0][1][0])
        self._field = "value"

    def is_idle(self, value):
        if self.to_object:
            return False
        return abs(self._distance(value)) < 1e-5

    # --- value fields -------------------------------------------------------
    def _distance(self, value):
        return value if getattr(self, "_field", "value") == "value" else self.value

    def _store(self):
        """Move the value being edited into its operator property."""
        if self._field == "value":
            self.value = self._current
        else:
            setattr(self, self._field, self._current)

    def _edit(self, context, field):
        if self._typed:
            typed = self._typed_value(context)
            if typed is None:
                ui.say(f"'{self._typed.text}' is not a valid value", True)
                return
            self._current = typed
            self._typed.clear()
        self._store()
        self._field = field
        self.value_name, self.value_kind = _FIELDS[field]
        self._current = getattr(self, field)
        self.follow_mouse = False

    def _fields(self):
        names = ["value"] + (["distance2"] if self.side == "BOTH" else []) + ["draft"]
        return [] if self.to_object and self._field == "draft" else names

    def extra_fields(self):
        context = bpy.context
        result = []
        for name in ("value", "distance2", "draft"):
            if name == self._field or (name == "distance2" and self.side != "BOTH"):
                continue
            if name == "draft" and abs(self.draft) < 1e-9:
                continue
            label, kind = _FIELDS[name]
            previous, self.value_kind = self.value_kind, kind
            typed, self._typed.text = self._typed.text, ""
            result.append((label, self._value_text(context, getattr(self, name))))
            self.value_kind, self._typed.text = previous, typed
        if self.to_object:
            result.append(("Up to", self.to_object))
        return result

    def _confirm(self, context):
        if self._field != "value":
            self._edit(context, "value")
        return super()._confirm(context)

    def gizmo(self, context):
        return super().gizmo(context) if self._field == "value" and not self.to_object else []

    # --- operation ----------------------------------------------------------
    def compute(self, context, value):
        distance = self._distance(value)
        draft = value if self._field == "draft" else self.draft
        distance2 = value if self._field == "distance2" else self.distance2
        target = None
        if self.to_object:
            target = bpy.data.objects.get(self.to_object)
            if target is None or not document.has_shape(target):
                raise InvalidInputError(f"'{self.to_object}' is not a BDM body")
        changes, loose = [], []
        for obj, ids in self.targets:
            if obj == target:
                raise InvalidInputError("Pick a different body to extrude up to")
            shape = document.get_shape(obj)
            if target is not None:
                tools = solids.extrude_to_tools(shape, ids, shape_in(obj, target), draft)
            else:
                tools = solids.extrude_tools(
                    shape, ids, self.local(obj, distance), self.side,
                    self.local(obj, distance2), draft)
            if not is_solid(obj) or self.mode == "NEW":  # regions, surfaces
                loose += [transformed(t, obj.matrix_world) for t in tools]
                continue
            mode = self.mode
            if mode == "AUTO":
                if target is not None:
                    mode = "CUT" if solids.contact(solids.new_body(tools), shape) == "CUT" \
                        else "ADD"
                else:
                    mode = "ADD" if distance > 0 else "CUT"
            changes.append(Change(obj, solids.apply_tools(shape, tools, mode)))
        if loose:
            exclude = [o for o, _ in self.targets] + ([target] if target else [])
            changes += combine_in_world(context, loose, self.mode, exclude)
        return changes

    # --- interaction ----------------------------------------------------------
    def hud_options(self):
        return (
            ("SIDE", _SIDE_LABELS[self.side], self.side != "ONE"),
            ("MODE", f"Mode: {_MODE_LABELS[self.mode]}", self.mode != "AUTO"),
            ("TARGET", "Up to object", bool(self.to_object)),
        )

    def hud_option(self, context, option_id):
        if option_id == "SIDE":
            if self._field == "distance2":
                self._edit(context, "value")
            self.side = _cycle(solids.SIDES, self.side)
        elif option_id == "MODE":
            self.mode = _cycle(solids.MODES, self.mode)
        elif option_id == "TARGET":
            if self.to_object:
                self.to_object = ""
            else:
                self.begin_pick(context)

    def key(self, context, event):
        options = {"S": "SIDE", "B": "MODE", "T": "TARGET"}
        if event.type in options:
            self.hud_option(context, options[event.type])
        elif event.type == "TAB":
            names = self._fields()
            if names:
                self._edit(context, _cycle(names, self._field) if self._field in names
                           else names[0])
        else:
            return False
        return True

    def needs_snap_point(self):
        return False

    def point_picked(self, context, point):
        sources = [o for o, _ in self.targets]
        candidates = [o for o in context.visible_objects
                      if document.has_shape(o) and o not in sources and o not in self._temps]
        origin, direction = scene_cache.ray(context.region, context.region_data, self._raw)
        hit = scene_cache.cast(candidates, origin, direction)
        if hit is None:
            ui.say("Click another body to extrude up to (T to try again)", True)
            return
        self.to_object = hit[0].name


class BDM_OT_push_pull(ChangeTool, FaceDistanceTool, bpy.types.Operator):
    bl_idname = "bdm.push_pull"
    bl_label = "Push/Pull"
    bl_description = "Move faces or regions: outwards adds material, inwards removes it"

    def prepare(self, context):
        super().prepare(context)
        self.targets = picking.selected_refs(context, "face")
        if not self.targets:
            raise InvalidInputError("Press 3 and click a face or a sketch region")
        self.set_pivot(self.targets[0][0], self.targets[0][1][0])

    def is_idle(self, value):
        return abs(value) < 1e-5

    def compute(self, context, value):
        changes, loose, sources = [], [], []
        for obj, ids in self.targets:
            shape = document.get_shape(obj)
            if not is_solid(obj):  # a sketch region or a surface is a profile
                loose += [transformed(t, obj.matrix_world)
                          for t in solids.extrude_tools(shape, ids, self.local(obj, value))]
                sources.append(obj)
            else:
                changes.append(Change(obj, solids.push_pull(shape, ids, self.local(obj, value))))
        if loose:
            exclude = sources + [c.target for c in changes]
            changes += combine_in_world(context, loose, "AUTO", exclude)
        return changes


CLASSES = (BDM_OT_extrude, BDM_OT_push_pull)
TOOLS = (
    Tool("SLD-001", "Extrude", "extrude", "Solid", "bdm.extrude", hotkey={"type": "E"},
         availability=object_mode, description="Extrude faces and regions"),
    Tool("SLD-002", "Push/Pull", "pushpull", "Solid", "bdm.push_pull", hotkey={"type": "P"},
         availability=object_mode, description="Move faces; adds or removes by direction"),
)
