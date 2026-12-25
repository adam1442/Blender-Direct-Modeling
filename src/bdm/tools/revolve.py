# SPDX-License-Identifier: GPL-3.0-or-later
"""Revolve faces, regions or curves about any axis (SLD-003)."""

import math

import bpy
from mathutils import Vector

from ..bridge import document, sketch
from ..core import curves, solids
from ..core.errors import InvalidInputError
from ..core.topology import Topology
from ..interaction import picking
from ..interaction.state import SketchOverlay, ui
from .common import (Change, ChangeTool, combine_in_world, is_curve, object_mode, region,
                     require_uniform, transformed, world_shape)
from .registry import Tool

_AXES = ("AUTO", "X", "Y", "Z", "CUSTOM")
FULL = 2.0 * math.pi


def _straight(edge):
    """``(origin, direction)`` of a straight edge, else None."""
    points = curves.sample(edge, 8)
    start, end = Vector(points[0]), Vector(points[-1])
    axis = end - start
    if axis.length < 1e-6:
        return None
    axis.normalize()
    if any((Vector(p) - start).cross(axis).length > 1e-6 for p in points):
        return None
    return tuple(start), tuple(axis)


def _line_of(obj):
    edges = curves.edges_of(world_shape(obj))
    return _straight(edges[0]) if len(edges) == 1 else None


class BDM_OT_revolve(ChangeTool, bpy.types.Operator):
    bl_idname = "bdm.revolve"
    bl_label = "Revolve"
    bl_description = ("Revolve faces, regions or curves. The axis is a selected straight edge "
                      "or line, a plane axis (X/Y/Z) or two picked points")
    value_kind = "ANGLE"
    value_name = "Angle"
    hint = ("X Y Z plane axis  E pick edge  P two points  B add/cut/new  |  Type or move for the angle  "
            "|  Enter / LMB / RMB confirm  |  Esc cancel")

    value: bpy.props.FloatProperty(
        name="Angle", subtype="ANGLE", default=FULL, min=-FULL, max=FULL, options={"SKIP_SAVE"})
    axis: bpy.props.EnumProperty(
        name="Axis", items=[(a, a.title(), "") for a in _AXES], default="AUTO",
        options={"SKIP_SAVE"})
    axis_origin: bpy.props.FloatVectorProperty(name="Axis Point", options={"SKIP_SAVE"})
    axis_direction: bpy.props.FloatVectorProperty(
        name="Axis Direction", default=(0.0, 0.0, 1.0), options={"SKIP_SAVE"})
    mode: bpy.props.EnumProperty(
        name="Mode", items=[(m, m.title(), "") for m in solids.MODES], default="AUTO",
        options={"SKIP_SAVE"})

    def prepare(self, context):
        super().prepare(context)
        self.faces = picking.selected_refs(context, "face")
        selected = [o for o in context.selected_objects if is_curve(o)]
        self.curves, self._found = [], None
        edges = picking.selected_refs(context, "edge")
        if edges:
            obj, ids = edges[0]
            require_uniform(obj)
            topology = Topology(world_shape(obj))
            self._found = _straight(topology.edge(ids[0]))
            if self._found is None:
                raise InvalidInputError("The selected edge is not straight: it cannot be an axis")
        for obj in selected:
            line = _line_of(obj)
            # With faces selected any line is the axis; among curves a construction line is.
            if line and self._found is None and (
                    self.faces or (sketch.is_construction(obj) and len(selected) > 1)):
                self._found = line
            elif not self.faces:
                self.curves.append(obj)
        if not self.faces and not self.curves:
            raise InvalidInputError("Select a flat face, a sketch region or a curve to revolve")
        self._picked, self._picking_edge = [], False

    def axis_line(self, context):
        plane = sketch.active_plane(context.scene)
        if self.axis == "CUSTOM":
            return tuple(self.axis_origin), tuple(self.axis_direction)
        if self.axis == "AUTO" and self._found:
            return self._found
        direction = {"X": plane.x_axis, "Z": plane.normal}.get(self.axis, plane.y_axis)
        return tuple(plane.origin), tuple(direction)

    def compute(self, context, value):
        origin, direction = self.axis_line(context)
        self._overlay(origin, direction)
        changes, loose, sources = [], [], []
        for obj, ids in self.faces:
            require_uniform(obj)
            inverse = obj.matrix_world.inverted_safe()
            local_origin = tuple(inverse @ Vector(origin))
            local_direction = tuple((inverse.to_3x3() @ Vector(direction)).normalized())
            shape = document.get_shape(obj)
            tools = solids.revolve_tools(shape, ids, local_origin, local_direction, value)
            tools = [transformed(t, obj.matrix_world) for t in tools]
            loose += tools
            sources.append(obj)
        if loose:
            # The source solid takes part: its swept face is added to or cut from it.
            exclude = [o for o in sources if region(o)]
            changes += combine_in_world(context, loose, self.mode, exclude)
        if self.curves:
            wires = [world_shape(o) for o in self.curves]
            surface = solids.revolve_wires(wires, origin, direction, value)
            changes.append(Change(None, surface, "Revolve"))
        return changes

    def is_idle(self, value):
        return abs(value) < 1e-4

    def _overlay(self, origin, direction):
        o, d = Vector(origin), Vector(direction).normalized()
        ui.sketch = SketchOverlay(lines=[[tuple(o - d * 5.0), tuple(o + d * 5.0)]],
                                  points=[tuple(o)], dashed=True)

    def value_from_mouse(self, context, mouse):
        moved = mouse[0] - self._start[0]
        if abs(moved) < 4.0:
            return FULL
        return max(-FULL, min(FULL, math.radians(moved * 0.5)))

    def extra_fields(self):
        names = {"AUTO": "Selected line" if getattr(self, "_found", None) else "Plane Y",
                 "CUSTOM": "Picked"}
        return [("Axis", names.get(self.axis, f"Plane {self.axis}"))]

    def hud_options(self):
        items = [(a, f"Axis {a}", self.axis == a) for a in ("X", "Y", "Z")]
        return (*items, ("EDGE", "Pick edge", False), ("PICK", "2 points", self.axis == "CUSTOM"),
                ("MODE", f"Mode: {self.mode.title()}", self.mode != "AUTO"))

    def hud_option(self, context, option_id):
        if option_id == "EDGE":
            self._picked, self._picking_edge = [], True
            self.begin_pick(context)
            ui.say("Click a straight edge or line to revolve about")
        elif option_id == "PICK":
            self._picked, self._picking_edge = [], False
            self.begin_pick(context)
            ui.say("Click the first point of the axis")
        elif option_id == "MODE":
            self.mode = solids.MODES[(solids.MODES.index(self.mode) + 1) % len(solids.MODES)]
        else:
            self.axis = option_id

    def _pick_edge(self, context):
        objects = [o for o in context.visible_objects
                   if document.has_shape(o) and o not in self._temps]
        found = picking._nearest_sub(
            objects, context.region, context.region_data, self._raw, "edge",
            12.0 * context.preferences.system.ui_scale, ui.through)
        if found is None:
            ui.say("No edge under the mouse (E to try again)", True)
            return
        obj, index, _ = found
        require_uniform(obj)
        line = _straight(Topology(world_shape(obj)).edge(index))
        if line is None:
            ui.say("That edge is not straight (E to try again)", True)
            return
        self.axis_origin, self.axis_direction = line
        self.axis = "CUSTOM"

    def needs_snap_point(self):
        return not self._picking_edge

    def point_picked(self, context, point):
        if self._picking_edge:
            self._picking_edge = False
            self._pick_edge(context)
            return
        self._picked.append(Vector(point))
        if len(self._picked) == 1:
            self._state.to("picking")
            ui.say("Click the second point of the axis")
            return
        start, end = self._picked[-2:]
        if (end - start).length < 1e-6:
            ui.say("The two axis points must differ", True)
            return
        self.axis_origin, self.axis_direction = start, (end - start).normalized()
        self.axis = "CUSTOM"

    def key(self, context, event):
        options = {"X": "X", "Y": "Y", "Z": "Z", "P": "PICK", "E": "EDGE", "B": "MODE"}
        if event.type not in options:
            return False
        self.hud_option(context, options[event.type])
        return True


CLASSES = (BDM_OT_revolve,)
TOOL = Tool("SLD-003", "Revolve", "revolve", "Solid", "bdm.revolve",
            hotkey={"type": "V"}, availability=object_mode,
            description="Revolve a profile about an axis")
