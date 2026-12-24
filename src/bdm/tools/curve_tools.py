# SPDX-License-Identifier: GPL-3.0-or-later
"""Trim, extend, offset, fillet, chamfer, join, explode, construction, spline edit."""

import bpy
from mathutils import Vector

from ..bridge import sketch as bridge
from ..core import curves, planes
from ..core.errors import InvalidInputError, KernelError
from ..interaction import modal, picking
from ..interaction.state import SketchOverlay, ui
from .common import object_mode, selected_bodies
from .registry import Tool
from .sketch_tools import on_plane, pick_curve, to_screen


def selected_curves(context):
    found = [o for o in selected_bodies(context) if bridge.is_curve(o)]
    for kind in ("edge", "vertex"):
        found += [o for o, _ in picking.selected_refs(context, kind)
                  if bridge.is_curve(o) and o not in found]
    return found


def require_curves(context, count=1):
    found = selected_curves(context)
    if len(found) < count:
        what = "a curve" if count == 1 else f"{count} curves"
        raise InvalidInputError(f"Select {what} first (4, then click)")
    return found


def _sampled(edges):
    return [curves.sample(e) for e in edges]


def _parse_point(text):
    try:
        point = tuple(float(v) for v in text.split(","))
    except ValueError:
        point = ()
    if len(point) != 3:
        raise InvalidInputError("A point is written as 'x,y,z'")
    return point


class _CurveTool(modal.ModalTool):
    """Shared: overlay preview that never touches Blender data."""

    def restore(self, context):
        ui.sketch = None

    def default_value(self):
        return getattr(self, "value", 0.0)


# --- trim and extend ----------------------------------------------------------
class BDM_OT_trim(_CurveTool, bpy.types.Operator):
    bl_idname = "bdm.trim"
    bl_label = "Trim / Extend"
    bl_description = "Cut away curve segments, or lengthen curve ends"

    value_kind = None
    follow_mouse = False
    hint = "Click curve parts  |  Backspace undo  |  Enter / RMB apply  |  Esc cancel"

    action: bpy.props.EnumProperty(name="Action", items=[("TRIM", "Trim", ""),
                                                        ("EXTEND", "Extend", "")],
                                   options={"SKIP_SAVE"})
    picks: bpy.props.StringProperty(name="Picks", description="x,y,z;...",
                                    options={"SKIP_SAVE"})

    def prepare(self, context):
        objects = bridge.curve_objects(context)
        if not objects:
            raise InvalidInputError("There are no curves to " + self.action.lower())
        self._objects = objects
        self._work = {o.name: bridge.world_edges(o) for o in objects}
        self._history = []
        self._hover = None

    def extra_fields(self):
        return [("Action", self.action.title()),
                ("Changes", str(len(getattr(self, "_history", []))))]

    def _operate(self, name, point):
        others = [e for key, edges in self._work.items() if key != name for e in edges]
        operation = curves.trim if self.action == "TRIM" else curves.extend
        return operation(self._work[name], point, others)

    def _click(self, name, point):
        result = self._operate(name, point)
        self._history.append((name, self._work[name]))
        self._work[name] = result

    def apply(self, context, value):
        if self.picks and not self._history:
            for text in self.picks.split(";"):
                point = _parse_point(text)
                names = [n for n, edges in self._work.items() if edges]
                name = min(names, key=lambda n: min(curves.project(e, point)[0]
                                                    for e in self._work[n]))
                self._click(name, point)
        if not self._history:
            raise InvalidInputError("Nothing was changed")
        changed = {name for name, _ in self._history}
        changes = []
        for obj in self._objects:
            if obj.name in changed:
                edges = self._work[obj.name]
                changes.append((obj, bridge.prepare_curve(obj, curves.wires(edges))))
        bridge.commit_curves(changes)
        ui.sketch = None
        ui.selection.clear()

    def _draw(self):
        overlay = SketchOverlay()
        originals = {name: edges for name, edges in reversed(self._history)}
        for name, edges in originals.items():
            overlay.removed += _sampled(edges)
            overlay.lines += _sampled(self._work[name])
        if self._hover:
            name, index, _ = self._hover
            overlay.guides = _sampled([self._work[name][index]])
        ui.sketch = overlay

    def _handle(self, context, event):
        kind = event.type
        if kind in modal.NAVIGATION:
            return {"PASS_THROUGH"}
        if kind in ("MOUSEMOVE", "LEFTMOUSE"):
            if kind == "LEFTMOUSE" and (event.value != "PRESS" or event.alt):
                return {"PASS_THROUGH"} if event.alt else {"RUNNING_MODAL"}
            if kind == "LEFTMOUSE" and self._widget(event) is not None:
                return super()._handle(context, event)
            mouse = (event.mouse_region_x, event.mouse_region_y)
            self._hover = pick_curve(context, mouse, self._work.items())
            if kind == "LEFTMOUSE" and self._hover:
                name, _, point = self._hover
                try:
                    self._click(name, point)
                except KernelError as exc:
                    ui.say(str(exc), True)
                self._hover = None
            self._draw()
            self._update_hud(context)
            context.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.value != "PRESS":
            return {"RUNNING_MODAL"}
        if kind == "BACK_SPACE" and self._history:
            name, edges = self._history.pop()
            self._work[name] = edges
            self._hover = None
            self._draw()
            self._update_hud(context)
        elif kind == "ESC":
            return self._abort(context)
        elif kind in ("RIGHTMOUSE", "RET", "NUMPAD_ENTER", "SPACE"):
            return self._confirm(context) if self._history else self._abort(context)
        return {"RUNNING_MODAL"}


# --- offset -------------------------------------------------------------------
class BDM_OT_curve_offset(_CurveTool, bpy.types.Operator):
    bl_idname = "bdm.curve_offset"
    bl_label = "Offset Curve"
    bl_description = "Parallel copy of curves: positive is outward (open curves: right)"

    hint = "Move the mouse or type  |  K sharp/round  |  Enter / LMB / RMB confirm  |  Esc cancel"

    value: bpy.props.FloatProperty(name="Distance", subtype="DISTANCE", unit="LENGTH")
    round_corners: bpy.props.BoolProperty(name="Round Corners")

    def prepare(self, context):
        self._targets = []
        for obj in require_curves(context):
            for wire in curves.wires(bridge.world_edges(obj)):
                plane = bridge.object_plane(context, obj, wire)
                self._targets.append((obj, wire, plane))

    def _compute(self, value):
        return [(obj, plane, curves.offset(wire, value, plane.normal, not self.round_corners))
                for obj, wire, plane in self._targets]

    def value_from_mouse(self, context, mouse):
        best = None
        for _, wire, plane in self._targets:
            point = on_plane(context, mouse, plane)
            if point is None:
                continue
            point = tuple(point)
            distance = min(curves.project(e, point)[0] for e in curves.edges_of(wire))
            if best is None or distance < best[0]:
                best = (distance, distance * curves.offset_side(wire, point, plane.normal))
        return best[1] if best else 0.0

    def preview(self, context, value):
        ui.sketch = None
        if abs(value) < 1e-4:
            return
        lines = [points for _, _, wires in self._compute(value)
                 for wire in wires for points in _sampled(curves.edges_of(wire))]
        ui.sketch = SketchOverlay(lines=lines)

    def apply(self, context, value):
        for obj, plane, wires in self._compute(value):
            for wire in wires:
                bridge.create_curve(context, wire, "Offset", plane, bridge.is_construction(obj))
        ui.sketch = None
        ui.selection.clear()

    def key(self, context, event):
        if event.type != "K":
            return False
        self.round_corners = not self.round_corners
        return True

    def hud_options(self):
        return [("ROUND", "Round corners", self.round_corners)]

    def hud_option(self, context, option_id):
        self.round_corners = not self.round_corners


# --- 2D fillet and chamfer ----------------------------------------------------
class BDM_OT_curve_corner(_CurveTool, bpy.types.Operator):
    bl_idname = "bdm.curve_corner"
    bl_label = "Curve Fillet / Chamfer"
    bl_description = "Round or cut curve corners (selected vertices, else all corners)"

    value: bpy.props.FloatProperty(name="Size", subtype="DISTANCE", unit="LENGTH")
    chamfer: bpy.props.BoolProperty(name="Chamfer", options={"SKIP_SAVE"})
    value_name = "Size"

    def prepare(self, context):
        self._objects = require_curves(context)
        self._edges = [e for o in self._objects for e in bridge.world_edges(o)]
        self._points = []
        for obj, ids in picking.selected_refs(context, "vertex"):
            if obj in self._objects:
                shape = bridge.world_shape(obj)
                self._points += [curves.vertex_point(shape, i) for i in ids]
        wire = curves.compound(curves.wires(self._edges))
        self._plane = bridge.object_plane(context, self._objects[0], wire)
        if not curves.corners(self._edges):
            raise InvalidInputError("The selected curves have no corner")

    def value_from_mouse(self, context, mouse):
        return abs(mouse[0] - self._start[0]) * self._world_per_pixel

    def _compute(self, value):
        return curves.modify_corners(self._edges, list(self._points), value,
                                     self._plane.normal, self.chamfer)

    def preview(self, context, value):
        ui.sketch = None
        if value < 1e-4:
            return
        wires = self._compute(value)
        ui.sketch = SketchOverlay(
            lines=[p for w in wires for p in _sampled(curves.edges_of(w))],
            removed=_sampled(self._edges))

    def apply(self, context, value):
        first, others = self._objects[0], self._objects[1:]
        prepared = bridge.prepare_curve(first, self._compute(value))
        bridge.commit_curves([(first, prepared)] + [(o, None) for o in others])
        ui.sketch = None
        ui.selection.clear()

    def key(self, context, event):
        if event.type != "K":
            return False
        self.chamfer = not self.chamfer
        return True

    def hud_options(self):
        return [("FILLET", "Fillet", not self.chamfer), ("CHAMFER", "Chamfer", self.chamfer)]

    def hud_option(self, context, option_id):
        self.chamfer = option_id == "CHAMFER"


# --- join, explode, construction ----------------------------------------------
class BDM_OT_curve_edit(bpy.types.Operator):
    bl_idname = "bdm.curve_edit"
    bl_label = "Edit Curves"
    bl_description = "Join, explode or mark curves as construction geometry"
    bl_options = {"REGISTER", "UNDO"}

    action: bpy.props.EnumProperty(name="Action", items=[
        ("JOIN", "Join", ""), ("EXPLODE", "Explode", ""), ("CONSTRUCTION", "Construction", "")])

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def _run(self, context):
        objects = require_curves(context, 2 if self.action == "JOIN" else 1)
        if self.action == "CONSTRUCTION":
            value = not all(bridge.is_construction(o) for o in objects)
            for obj in objects:
                obj[bridge.PROP_CONSTRUCTION] = value
            ui.say("Construction geometry" if value else "Normal geometry")
            return
        construction = bridge.is_construction(objects[0])
        plane = bridge.object_plane(context, objects[0])
        if self.action == "JOIN":
            active = context.view_layer.objects.active
            objects.sort(key=lambda o: o != active)
            edges = [e for o in objects for e in bridge.world_edges(o)]
            before = sum(len(curves.wires(bridge.world_edges(o))) for o in objects)
            wires = curves.join(edges)
            if len(wires) >= before:
                raise InvalidInputError("No ends of these curves touch: nothing to join")
            keep = objects[0]
            prepared = bridge.prepare_curve(keep, wires[:1])
            for wire in wires[1:]:
                bridge.create_curve(context, wire, "Curve", plane, construction)
            bridge.commit_curves([(keep, prepared)] + [(o, None) for o in objects[1:]])
        else:
            parts = []
            for obj in objects:
                edges = bridge.world_edges(obj)
                if len(edges) > 1:
                    parts.append((obj, curves.explode(edges)))
            if not parts:
                raise InvalidInputError("These curves are already single segments")
            for obj, wires in parts:
                for wire in wires:
                    bridge.create_curve(context, wire, "Curve", bridge.object_plane(context, obj),
                                        bridge.is_construction(obj))
                bridge.remove_object(obj)
        ui.selection.clear()

    def execute(self, context):
        try:
            self._run(context)
        except KernelError as exc:
            self.report({"WARNING"}, str(exc))
            ui.say(str(exc), True)
            return {"CANCELLED"}
        bridge.after_edit(context)
        return {"FINISHED"}


# --- spline points --------------------------------------------------------------
class BDM_OT_spline_edit(_CurveTool, bpy.types.Operator):
    bl_idname = "bdm.spline_edit"
    bl_label = "Edit Spline"
    bl_description = "Drag the points of a spline"

    value_kind = None
    follow_mouse = False
    hint = "Drag points  |  T through / control points  |  Enter / RMB apply  |  Esc cancel"

    index: bpy.props.IntProperty(name="Point", options={"SKIP_SAVE"})
    location: bpy.props.StringProperty(name="New Location", description="x,y,z",
                                       options={"SKIP_SAVE"})

    def prepare(self, context):
        found = require_curves(context)
        edges = bridge.world_edges(found[0])
        if len(edges) != 1:
            raise InvalidInputError("Select a single spline curve")
        self._object, self._edge = found[0], edges[0]
        self._through = found[0].get(bridge.PROP_SPLINE) == "through"
        self._plane = bridge.object_plane(context, found[0])
        self._load()
        self._drag = None

    def _load(self):
        self._points, self._closed = curves.spline_points(self._edge, self._through)
        self._moved = False

    def _result(self):
        return curves.move_spline_points(self._edge, self._points, self._through)

    def _show(self, context):
        guide = self._points + (self._points[:1] if self._closed else [])
        overlay = SketchOverlay(points=list(self._points))
        if not self._through:
            overlay.guides = [guide]
        try:
            overlay.lines = _sampled([self._result()])
        except KernelError as exc:
            ui.say(str(exc), True)
        ui.sketch = overlay
        if context.area:
            context.area.tag_redraw()

    def apply(self, context, value):
        if self.location:
            if not 0 <= self.index < len(self._points):
                raise InvalidInputError("That point does not exist")
            self._points[self.index] = _parse_point(self.location)
            self._moved = True
        if not self._moved:
            raise InvalidInputError("No point was moved")
        wire = curves.chain_wire([self._result()])
        bridge.commit_curves([(self._object, bridge.prepare_curve(self._object, [wire]))])
        self._object[bridge.PROP_SPLINE] = "through" if self._through else "control"
        ui.sketch = None
        ui.selection.clear()

    def extra_fields(self):
        kind = "through points" if getattr(self, "_through", False) else "control points"
        return [("Points", f"{len(getattr(self, '_points', []))} {kind}")]

    def invoke(self, context, event):
        result = super().invoke(context, event)
        if result == {"RUNNING_MODAL"} and hasattr(self, "_timer"):
            self._show(context)
        return result

    def _handle(self, context, event):
        kind = event.type
        if kind in modal.NAVIGATION:
            return {"PASS_THROUGH"}
        mouse = (event.mouse_region_x, event.mouse_region_y)
        if kind == "MOUSEMOVE":
            self._raw = mouse
            self._shift, self._ctrl = event.shift, event.ctrl
            if self._drag is not None:
                found = self.snap(context)
                point = found[1] if found else on_plane(context, mouse, self._plane)
                if point is not None:
                    local = planes.to_local(self._plane, tuple(point))
                    lift = planes.height(self._plane, self._points[self._drag])
                    world = planes.to_world(self._plane, *local)
                    self._points[self._drag] = planes.add(
                        world, planes.mul(self._plane.normal, lift))
                    self._moved = True
                    self._show(context)
            return {"RUNNING_MODAL"}
        if kind == "LEFTMOUSE":
            if event.alt:
                return {"PASS_THROUGH"}
            if event.value == "RELEASE":
                self._drag, ui.indicator = None, None
                return {"RUNNING_MODAL"}
            if self._widget(event) is not None:
                return super()._handle(context, event)
            near = []
            for i, point in enumerate(self._points):
                screen = to_screen(context, point)
                if screen is not None and (screen - Vector(mouse)).length < 14.0:
                    near.append(((screen - Vector(mouse)).length, i))
            self._drag = min(near)[1] if near else None
            return {"RUNNING_MODAL"}
        if event.value != "PRESS":
            return {"RUNNING_MODAL"}
        if kind == "ESC":
            return self._abort(context)
        if kind == "T" and not self._moved:
            self._through = not self._through
            self._load()
            self._show(context)
            self._update_hud(context)
        elif kind in ("RIGHTMOUSE", "RET", "NUMPAD_ENTER", "SPACE"):
            return self._confirm(context) if self._moved else self._abort(context)
        return {"RUNNING_MODAL"}


def _tool(tool_id, label, icon, operator, description, hotkey=None, **props):
    return Tool(tool_id, label, icon, "Curve", operator, hotkey=hotkey,
                availability=object_mode, props=props, description=description)


CLASSES = (BDM_OT_trim, BDM_OT_curve_offset, BDM_OT_curve_corner, BDM_OT_curve_edit,
           BDM_OT_spline_edit)
TOOLS = (
    _tool("CRV-001", "Trim", "trim", "bdm.trim", "Remove curve segments", {"type": "T"},
          action="TRIM"),
    _tool("CRV-002", "Extend", "extend", "bdm.trim", "Lengthen to the next curve",
          {"type": "T", "shift": True}, action="EXTEND"),
    _tool("CRV-003", "Offset Curve", "curve_offset", "bdm.curve_offset", "Parallel curve",
          {"type": "O", "shift": True}),
    _tool("CRV-004", "Curve Fillet", "curve_fillet", "bdm.curve_corner", "Round corners",
          {"type": "B", "shift": True}, chamfer=False),
    _tool("CRV-005", "Curve Chamfer", "curve_chamfer", "bdm.curve_corner", "Cut corners",
          {"type": "B", "alt": True}, chamfer=True),
    _tool("CRV-006", "Join", "join", "bdm.curve_edit", "Merge touching curves", {"type": "J"},
          action="JOIN"),
    _tool("CRV-007", "Explode", "explode", "bdm.curve_edit", "Split into segments",
          {"type": "J", "alt": True}, action="EXPLODE"),
    _tool("CRV-008", "Construction", "construction", "bdm.curve_edit",
          "Toggle construction geometry", {"type": "X", "shift": True}, action="CONSTRUCTION"),
    _tool("CRV-009", "Edit Spline", "spline_edit", "bdm.spline_edit", "Drag spline points"),
)
