# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw sketch curves on the active construction plane (SKT-001..014)."""

import math

import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

from ..bridge import sketch as bridge
from ..core import curves, planes, sketch
from ..core.errors import InvalidInputError, KernelError
from ..interaction import modal, pick_math, tool_state
from ..interaction.sketch_state import SHAPES, SketchState
from ..interaction.state import SketchOverlay, ui
from .common import object_mode
from .registry import Tool

END_PIXELS = 14.0


def screen_ray(context, mouse):
    region, data = context.region, context.region_data
    return (view3d_utils.region_2d_to_origin_3d(region, data, mouse),
            view3d_utils.region_2d_to_vector_3d(region, data, mouse))


def on_plane(context, mouse, plane):
    """World point of the plane under the mouse, or None when seen edge-on."""
    origin, direction = screen_ray(context, mouse)
    normal = Vector(plane.normal)
    facing = direction.dot(normal)
    if abs(facing) < 1e-3:
        return None
    return origin + direction * ((Vector(plane.origin) - origin).dot(normal) / facing)


def to_screen(context, point):
    return view3d_utils.location_3d_to_region_2d(context.region, context.region_data, point)


def pick_curve(context, mouse, items, radius=12.0):
    """Nearest curve on screen: ``(key, edge index, world point)`` or None.

    ``items`` yields ``(key, [world edges])``.
    """
    radius *= context.preferences.system.ui_scale
    best = None
    for key, edges in items:
        for index, edge in enumerate(edges):
            points = curves.sample(edge, 64)
            screen = [to_screen(context, p) for p in points]
            for (a, b), sa, sb in zip(zip(points, points[1:]), screen, screen[1:]):
                if sa is None or sb is None:
                    continue
                distance, t = pick_math.point_segment(mouse, sa, sb)
                if distance <= radius and (best is None or distance < best[0]):
                    point = tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
                    best = (distance, key, index, point)
    return best[1:] if best else None


def _parse_points(text):
    try:
        points = [tuple(float(v) for v in item.split(",")) for item in text.split(";") if item]
    except ValueError:
        points = [()]
    if any(len(p) != 2 for p in points):
        raise InvalidInputError("Points are written as 'u,v;u,v'")
    return points


class BDM_OT_sketch(modal.ModalTool, bpy.types.Operator):
    bl_idname = "bdm.sketch"
    bl_label = "Sketch"
    bl_description = "Draw a curve on the active construction plane"

    value_kind = None
    follow_mouse = False

    shape: bpy.props.EnumProperty(
        name="Shape", items=[(k, v.label, "") for k, v in SHAPES.items()], default="LINE",
        options={"SKIP_SAVE"})
    points: bpy.props.StringProperty(name="Points", description="u,v;u,v on the plane",
                                     options={"SKIP_SAVE"})
    sides: bpy.props.IntProperty(name="Sides", default=6, min=3, max=256)
    circumscribed: bpy.props.BoolProperty(name="Circumscribed")
    closed: bpy.props.BoolProperty(name="Closed", options={"SKIP_SAVE"})
    construction: bpy.props.BoolProperty(name="Construction", options={"SKIP_SAVE"})

    @property
    def hint(self):
        more = "  |  Enter / RMB finish  |  C close" if not SHAPES[self.shape].points else ""
        return (f"Click or type, Tab next value  |  Backspace removes{more}  |  "
                "X construction  |  Esc cancel")

    # --- life cycle -----------------------------------------------------------
    def prepare(self, context):
        self.plane = bridge.active_plane(context.scene)
        self.pen = SketchState(self.shape, self.sides, self.circumscribed)
        self.pen.closed = self.closed
        self._cursor = (0.0, 0.0)
        self._on_plane = False
        self._tangent = None

    def default_value(self):
        return 0.0

    def restore(self, context):
        ui.sketch = None

    def apply(self, context, value):
        if not hasattr(self, "_from_modal"):  # scripted: take the properties
            points = _parse_points(self.points)
            self.pen.points = points
            if self.shape == "ARC_TANGENT" and len(points) == 2:
                found = self._curve_end(context, planes.to_world(self.plane, *points[0]))
                self.pen.tangent = found[1] if found else None
        points = self.pen.points
        if len(points) < max(2, self.pen.spec.points):
            raise InvalidInputError(f"{self.pen.spec.label} needs more points")
        wire = sketch.build(self.shape, self.plane, points, self.pen.params())
        spline = {"SPLINE": "through", "SPLINE_CONTROL": "control"}.get(self.shape, "")
        bridge.create_curve(context, wire, self.pen.spec.label, self.plane,
                            self.construction, spline)
        self.points = ";".join(f"{u!r},{v!r}" for u, v in points)
        self.closed = self.pen.closed
        self.sides = self.pen.sides
        ui.sketch = None
        ui.selection.clear()

    # --- input ------------------------------------------------------------------
    def _curve_end(self, context, world, pixels=None):
        """``(end point, outward tangent in plane coordinates)`` near ``world``."""
        best = None
        for obj in bridge.curve_objects(context):
            for edge in bridge.world_edges(obj):
                first, last = curves._range(edge)
                for t, sign in ((first, -1.0), (last, 1.0)):
                    end = curves.point_at(edge, t)
                    if pixels is None:
                        distance = math.dist(end, world)
                        limit = 1e-4
                    else:
                        a, b = to_screen(context, end), to_screen(context, world)
                        if a is None or b is None:
                            continue
                        distance, limit = (a - b).length, pixels
                    if distance <= limit and (best is None or distance < best[0]):
                        tangent = planes.mul(curves.tangent_at(edge, t), sign)
                        flat = (planes.dot(tangent, self.plane.x_axis),
                                planes.dot(tangent, self.plane.y_axis))
                        best = (distance, end, flat)
        return best[1:] if best else None

    def _locate(self, context):
        """Update the cursor (plane coordinates) from the mouse and snapping."""
        found = self.snap(context) if context.region_data is not None else None
        world = found[1] if found else on_plane(context, self._raw, self.plane)
        self._on_plane = world is not None
        if world is None:
            ui.say("The construction plane is seen edge-on: orbit or align the view", True)
            return
        self._cursor = planes.to_local(self.plane, tuple(world))
        if self.pen.points:  # the shape's own first point is a snap target too
            first = planes.to_world(self.plane, *self.pen.points[0])
            a = to_screen(context, first)
            if a is not None and (a - Vector(self._raw)).length < 10.0 \
                    and not self.pen.spec.points and len(self.pen.points) > 2:
                self._cursor = self.pen.points[0]
                ui.indicator = ("endpoint", Vector(first))
        if self.shape == "ARC_TANGENT" and not self.pen.points:
            end = self._curve_end(context, tuple(world), END_PIXELS)
            self._tangent = None
            if end:
                self._cursor = planes.to_local(self.plane, end[0])
                self._tangent = end[1]
                ui.indicator = ("endpoint", Vector(end[0]))
        self.pen.track(self._cursor)

    def _dimensions(self):
        return self.pen.dimensions(self._resolved())

    def _resolved(self):
        try:
            return self.pen.resolve(self._cursor)
        except InvalidInputError:
            return self._cursor

    def _format(self, context, kind, value):
        if kind == "FACTOR":
            return f"{value:.0f}"
        previous, self.value_kind = self.value_kind, kind
        typed, self._typed.text = self._typed.text, ""
        text = modal.ModalTool._value_text(self, context, value)
        self._typed.text = typed
        self.value_kind = previous
        return text

    def _fields(self, context):
        dims = self._dimensions()
        result = []
        for i, (name, kind, value) in enumerate(dims):
            active = i == self.pen.field % len(dims)
            if active and self._typed:
                text = self._typed.text + "_"
            else:
                text = self._format(context, kind, value)
                if name in self.pen.locks:
                    text += " (locked)"
            result.append(((f"> {name}" if active else name), text))
        return result

    def extra_fields(self):
        context = bpy.context
        return [("Step", self.pen.prompt), ("Plane", self.plane.name), *self._fields(context)]

    def hud_options(self):
        items = [("CONSTRUCTION", "Construction", self.construction)]
        if self.shape == "POLYGON":
            items.append(("CIRCUMSCRIBED", "Around circle", self.pen.circumscribed))
        if not self.pen.spec.points:
            items.append(("CLOSE", "Close", False))
        return items

    def hud_option(self, context, option_id):
        if option_id == "CONSTRUCTION":
            self.construction = not self.construction
        elif option_id == "CIRCUMSCRIBED":
            self.circumscribed = self.pen.circumscribed = not self.pen.circumscribed
        elif option_id == "CLOSE":
            self._close = True

    # --- preview ----------------------------------------------------------------
    def preview(self, context, value):
        points = self.pen.preview_points(self._cursor) if self._on_plane else self.pen.points
        overlay = SketchOverlay(dashed=self.construction)
        overlay.points = [planes.to_world(self.plane, *p) for p in self.pen.points]
        if len(points) >= 2:
            params = self.pen.params()
            if self.shape == "ARC_TANGENT":
                params["tangent"] = self.pen.tangent
            try:
                wire = sketch.build(self.shape, self.plane, points, params)
                overlay.lines = [curves.sample(e) for e in curves.edges_of(wire)]
            except KernelError:
                overlay.guides = [[planes.to_world(self.plane, *p) for p in points]]
            if self.shape in ("SPLINE_CONTROL", "ARC_CENTER", "ELLIPSE", "POLYGON", "SLOT"):
                overlay.guides = [[planes.to_world(self.plane, *p) for p in points]]
        if self._on_plane:
            anchor = planes.to_world(self.plane, *self._resolved())
            overlay.points.append(anchor)
            overlay.labels = [(anchor, [f"{n}: {t}" for n, t in self._fields(context)])]
        ui.sketch = overlay

    def _update(self, context):
        self._dirty = True
        self._refresh(context, force=True)
        self._update_hud(context)
        context.area.tag_redraw()

    # --- events -----------------------------------------------------------------
    def _lock_typed(self, context):
        """Turn the typed text into a locked dimension; False if it is invalid."""
        dims = self._dimensions()
        if not self._typed or not dims:
            return True
        name, kind, _ = dims[self.pen.field % len(dims)]
        previous, self.value_kind = self.value_kind, kind
        value = self._typed_value(context)
        self.value_kind = previous
        if value is None:
            ui.say(f"'{self._typed.text}' is not a valid value", True)
            return False
        try:
            self.pen.lock(name, value)
        except InvalidInputError as exc:
            ui.say(str(exc), True)
            return False
        self._typed.clear()
        return True

    def _place(self, context):
        if not self._lock_typed(context):
            return {"RUNNING_MODAL"}
        if not self._on_plane and not self.pen.locks:
            return {"RUNNING_MODAL"}
        try:
            if self.pen.closing(self._resolved(), 1e-6):
                self.pen.closed = True
                return self._finish_drawing(context)
            if self.shape == "ARC_TANGENT" and not self.pen.points:
                if self._tangent is None:
                    raise InvalidInputError("Click the end of a curve to continue it")
                self.pen.tangent = self._tangent
            done = self.pen.add(self._cursor)
        except KernelError as exc:
            ui.say(str(exc), True)
            return {"RUNNING_MODAL"}
        if done:
            return self._finish_drawing(context)
        self._update(context)
        return {"RUNNING_MODAL"}

    def _finish_drawing(self, context):
        self._from_modal = True
        ui.sketch = None
        return self._confirm(context)

    def _finish_open(self, context):
        if self.pen.spec.points:
            return self._place(context) if self.pen.points else self._abort(context)
        if len(self.pen.points) < 2:
            return self._abort(context)
        return self._finish_drawing(context)

    def _handle(self, context, event):
        kind = event.type
        if not self._state.running:
            return {"CANCELLED"}
        if kind == "TIMER":
            return {"PASS_THROUGH"}
        if kind in modal.NAVIGATION or (kind.startswith("NUMPAD_") and not event.unicode
                                        and kind != "NUMPAD_ENTER"):
            return {"PASS_THROUGH"}
        self._shift, self._ctrl = event.shift, event.ctrl
        if kind == "MOUSEMOVE" or kind in ("LEFT_CTRL", "RIGHT_CTRL"):
            if kind == "MOUSEMOVE":
                self._raw = (event.mouse_region_x, event.mouse_region_y)
                widget = self._widget(event)
                ui.hover = widget.id if widget else ""
            self._locate(context)
            self._update(context)
            return {"RUNNING_MODAL"}
        if event.value not in {"PRESS", "DOUBLE_CLICK"}:
            return {"RUNNING_MODAL"}
        self._close = False
        if kind == "LEFTMOUSE":
            if event.alt:
                return {"PASS_THROUGH"}
            widget = self._widget(event)
            if widget is not None:
                if widget.id == "confirm":
                    return self._finish_open(context)
                if widget.id == "cancel":
                    return self._abort(context)
                if widget.id.startswith("opt:"):
                    self.hud_option(context, widget.id[4:])
            else:
                self._raw = (event.mouse_region_x, event.mouse_region_y)
                self._locate(context)
                return self._place(context)
        elif kind == "RIGHTMOUSE":
            return self._finish_open(context)
        elif kind in ("RET", "NUMPAD_ENTER", "SPACE"):
            if self.pen.spec.points or self._typed or self.pen.locks:
                return self._place(context)
            return self._finish_open(context)
        elif kind == "ESC":
            return self._abort(context)
        elif kind == "TAB" and event.shift:
            ui.snap.enabled = not ui.snap.enabled
        elif kind == "TAB":
            if self._lock_typed(context):
                self.pen.field += 1
        elif kind == "BACK_SPACE":
            if self._typed:
                self._typed.backspace()
            else:
                self.pen.remove_last()
        elif self._typed and event.unicode.isalpha() and self._typed.type(event.unicode):
            pass  # unit letters belong to the value
        elif kind == "C" and not self.pen.spec.points:
            self._close = True
        elif kind == "X":
            self.construction = not self.construction
        elif self._dimensions():
            self._typed.type(event.unicode)
        if self._close and len(self.pen.points) >= 3:
            self.pen.closed = True
            return self._finish_drawing(context)
        self._update(context)
        return {"RUNNING_MODAL"}

    def invoke(self, context, event):
        from ..interaction.mode import session

        if not bpy.app.background and not session.active:
            self.report({"WARNING"}, "Enter Direct Modeling to draw curves")
            return {"CANCELLED"}
        result = super().invoke(context, event)
        if result == {"RUNNING_MODAL"} and self._state == tool_state.ACTIVE:
            self._raw = (event.mouse_region_x, event.mouse_region_y)
        return result


def _tool(tool_id, label, icon, shape, description, hotkey=None):
    return Tool(tool_id, label, icon, "Sketch", "bdm.sketch", hotkey=hotkey,
                availability=object_mode, props={"shape": shape}, description=description)


CLASSES = (BDM_OT_sketch,)
TOOLS = (
    _tool("SKT-001", "Line", "line", "LINE", "Straight segment", {"type": "L"}),
    _tool("SKT-002", "Polyline", "polyline", "POLYLINE", "Connected segments",
          {"type": "L", "shift": True}),
    _tool("SKT-003", "Rectangle", "rectangle", "RECT_CORNER", "From two corners",
          {"type": "R", "shift": True}),
    _tool("SKT-004", "Center Rect", "rect_center", "RECT_CENTER", "From center and corner"),
    _tool("SKT-005", "3-Point Rect", "rect_3point", "RECT_3POINT", "Side, then height"),
    _tool("SKT-006", "Circle", "circle", "CIRCLE", "Center and radius", {"type": "C"}),
    _tool("SKT-007", "2-Point Circle", "circle_2point", "CIRCLE_2POINT", "From a diameter"),
    _tool("SKT-008", "3-Point Circle", "circle_3point", "CIRCLE_3POINT", "Through three points"),
    _tool("SKT-009", "Center Arc", "arc", "ARC_CENTER", "Center, start, angle"),
    _tool("SKT-009B", "3-Point Arc", "arc_3point", "ARC_3POINT", "Start, end, middle",
          {"type": "C", "shift": True}),
    _tool("SKT-009C", "Tangent Arc", "arc_tangent", "ARC_TANGENT", "Continue a curve"),
    _tool("SKT-010", "Ellipse", "ellipse", "ELLIPSE", "Center and two radii"),
    _tool("SKT-011", "Polygon", "polygon", "POLYGON", "Regular polygon",
          {"type": "P", "shift": True}),
    _tool("SKT-012", "Slot", "slot", "SLOT", "Rounded slot"),
    _tool("SKT-013", "Spline", "spline", "SPLINE", "Through points", {"type": "S", "shift": True}),
    _tool("SKT-014", "CV Spline", "spline_cv", "SPLINE_CONTROL", "By control points"),
)
