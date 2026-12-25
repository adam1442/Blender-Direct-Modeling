# SPDX-License-Identifier: GPL-3.0-or-later
"""Base class of every interactive tool (how to add one: docs/ADDING_TOOLS.md).

Contract: live preview (throttled, coarse), typed values with expressions and
units, Enter / LMB / RMB confirm, Esc cancel, exactly one undo step, and the
stored geometry is only written when the whole operation has succeeded.
``execute`` runs the same operation from the operator properties, for scripts,
redo and tests. The life cycle is ``tool_state.ToolState``; gizmo handles,
snapping and Shift precision are handled here for every tool.
"""

import math
import textwrap
import time

import bpy
from bpy_extras import view3d_utils

from ..bridge import document
from ..bridge import sketch as sketch_bridge
from ..core import transform
from ..core.errors import InvalidInputError, KernelError
from . import gizmo_math, numeric, snap_math, snapping, tool_state
from .state import ToolHud, ui
from .tool_state import ACTIVE, CANCELLED, CONFIRMED, DRAGGING, FAILED, PICKING

NAVIGATION = {
    "MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE", "WHEELINMOUSE", "WHEELOUTMOUSE",
    "TRACKPADPAN", "TRACKPADZOOM", "MOUSEROTATE", "MOUSESMARTZOOM",
    "NDOF_MOTION", "NUMPAD_PERIOD",
}
_CONFIRM = {"RET", "NUMPAD_ENTER", "SPACE"}
_running = []  # tools with a live preview
PRECISION = 0.1  # mouse speed while Shift is held
GIZMO_PIXELS = 90.0
_SNAP_KEYS = dict(zip(("ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN"), snap_math.KINDS))
_MODIFIERS = {"LEFT_CTRL", "RIGHT_CTRL", "LEFT_SHIFT", "RIGHT_SHIFT"}


def abort_running():
    """Roll back live previews before the add-on goes away or a file is replaced."""
    for tool in list(_running):
        try:
            tool.restore(bpy.context)
            tool.discard(bpy.context)
            tool._finish(bpy.context, CANCELLED)
        except (ReferenceError, RuntimeError, AttributeError) as exc:
            print(f"BDM: could not roll back a running tool: {exc}")
    _running.clear()


class ModalTool:
    bl_options = {"REGISTER", "UNDO"}

    value_kind = "LENGTH"  # LENGTH, ANGLE, FACTOR or None
    value_name = "Distance"
    hint = "Drag or type a value  |  Enter / LMB / RMB confirm  |  Esc cancel"
    follow_mouse = True   # the value follows the mouse without a held button
    uses_snap = False
    _ctrl = _shift = False

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    # --- implemented by tools -------------------------------------------
    def prepare(self, context):
        """Collect targets; raise InvalidInputError if the selection cannot work."""

    def preview(self, context, value):
        pass

    def apply(self, context, value):
        """Compute everything first, then change Blender data."""
        raise NotImplementedError

    def restore(self, context):
        """Undo the preview."""

    def discard(self, context):
        """Remove anything ``prepare`` created; called only when not confirmed."""

    def gizmo(self, context):
        """``[gizmo_math.Handle, ...]`` to show and drag."""
        return []

    def drag_start(self, context, handle):
        self._start = self._mouse

    def drag_end(self, context):
        pass

    def point_picked(self, context, point):
        """A point chosen after ``begin_pick``."""

    def needs_snap_point(self):
        """False if the pick only uses the mouse position (``self._raw``)."""
        return True

    def snap_exclude(self):
        return ()

    def value_from_mouse(self, context, mouse):
        return (mouse[0] - self._start[0]) * self._world_per_pixel

    def default_value(self):
        return self.value

    def hud_options(self):
        return ()

    def hud_option(self, context, option_id):
        pass

    def key(self, context, event):
        return False

    def extra_fields(self):
        return ()

    # --- services for tools ---------------------------------------------
    def begin_pick(self, context):
        if self.follow_mouse and self.value_kind and not self._typed:
            # Drop the unfinished mouse offset so the point is picked on still geometry.
            self.follow_mouse = False
            self._current = self.default_value()
            self._dirty = True
            self._refresh(context, force=True)
        self._state.to(PICKING)
        ui.say("Click the point to use (Esc: back)")

    def snap(self, context, force=False):
        """Target under the mouse as ``(kind, point)``; shows the indicator."""
        from .mode import session

        kinds = ui.snap.active(self._ctrl)
        if force and not kinds:
            kinds = set(ui.snap.kinds)
        elif not session.active:  # no indicator is drawn outside the mode
            kinds = set()
        found = None
        if kinds and context.region_data is not None:
            found = snapping.find(
                context, context.region, context.region_data, self._raw, kinds,
                # A base point is usually picked on the moving bodies themselves.
                () if self._state == PICKING else self.snap_exclude(),
                ui.through, context.preferences.system.ui_scale,
            )
        ui.indicator = found
        return found

    def gizmo_size(self, context):
        return (self._pixel_size(context, self._pivot) * GIZMO_PIXELS
                * context.preferences.system.ui_scale)

    # --- shared behaviour -----------------------------------------------
    def execute(self, context):
        try:
            self.prepare(context)
            self.apply(context, getattr(self, "value", 0.0))
        except KernelError as exc:
            self.restore(context)
            self.discard(context)
            self.report({"ERROR"}, str(exc))
            ui.say(str(exc), True)
            return {"CANCELLED"}
        sketch_bridge.after_edit(context)
        return {"FINISHED"}

    def invoke(self, context, event):
        if bpy.app.background or context.area is None or context.area.type != "VIEW_3D":
            return self.execute(context)
        self._typed = numeric.NumericInput()
        self._start = self._mouse = self._raw = (event.mouse_region_x, event.mouse_region_y)
        self._state = tool_state.ToolState()
        self._pivot = None
        self._world_per_pixel = 0.01
        try:
            self.prepare(context)
        except KernelError as exc:
            self.restore(context)
            self.discard(context)
            self.report({"WARNING"}, str(exc))
            ui.say(str(exc), True)
            return {"CANCELLED"}
        self._world_per_pixel = self._pixel_size(context, self._pivot)
        self._current = self.default_value()
        self._dirty, self._last, self._cost = True, 0.0, 0.0
        self._problem = ""
        ui.preselect, ui.indicator, ui.hot_handle = None, None, ""
        try:
            self._update_gizmo(context)
            self._update_hud(context)
        except Exception:
            ui.hud, ui.gizmo = None, ()
            self.restore(context)
            self.discard(context)
            raise
        self._timer = context.window_manager.event_timer_add(0.05, window=context.window)
        context.window_manager.modal_handler_add(self)
        self._state.to(ACTIVE)
        _running.append(self)
        return {"RUNNING_MODAL"}

    def _pixel_size(self, context, pivot):
        region, data = context.region, context.region_data
        if region is None or data is None:
            return 0.01
        if pivot is None:
            pivot = data.view_location
        center = view3d_utils.location_3d_to_region_2d(region, data, pivot)
        if center is None:
            return data.view_distance / 1000.0
        a = view3d_utils.region_2d_to_location_3d(region, data, center, pivot)
        b = view3d_utils.region_2d_to_location_3d(region, data, (center[0] + 100, center[1]), pivot)
        return (b - a).length / 100.0

    def _value_text(self, context, value):
        if self._typed:
            return self._typed.text + "_"
        if self.value_kind == "ANGLE":
            return f"{math.degrees(value):.1f} deg"
        if self.value_kind == "FACTOR":
            return f"{value:.3f}"
        units = context.scene.unit_settings
        if units.system == "NONE":
            return f"{value:.4g}"
        return bpy.utils.units.to_string(
            units.system, "LENGTH", value * units.scale_length, precision=4
        )

    def _typed_value(self, context):
        units = context.scene.unit_settings
        unit = numeric.default_unit(units.system, units.length_unit)
        scale = units.scale_length if units.system != "NONE" else 1.0
        return self._typed.value(self.value_kind, unit, scale)

    def _update_gizmo(self, context):
        from .mode import session

        ui.gizmo = tuple(self.gizmo(context)) if session.active else ()

    def _handle_at(self, context, mouse):
        region, data = context.region, context.region_data
        # While the value follows the mouse, a click must always confirm; the
        # gizmo moves with the cursor and would otherwise swallow it.
        if not ui.gizmo or region is None or data is None or self.follow_mouse:
            return None

        def project(point):
            return view3d_utils.location_3d_to_region_2d(region, data, point)

        return gizmo_math.hit(ui.gizmo, project, mouse,
                              gizmo_math.TOLERANCE * context.preferences.system.ui_scale)

    def _update_hud(self, context):
        fields = []
        if self.value_kind:
            fields.append((self.value_name, self._value_text(context, self._current)))
        fields.extend(self.extra_fields())
        if self._problem:  # wrapped, so the reason and the advice are not cut off
            fields.append(("Problem", ""))
            fields.extend((line, "") for line in textwrap.wrap(self._problem, 34))
        ui.hud = ToolHud(self.bl_label, tuple(fields), tuple(self.hud_options()), self.hint)
        from .mode import session

        if not session.active:  # started from the panel: no viewport HUD is drawn
            text = "   ".join(f"{label}: {value}" for label, value in fields)
            context.area.header_text_set(f"{self.bl_label}   {text}   |   {self.hint}")
        context.area.tag_redraw()

    def _refresh(self, context, force=False):
        # Slow operations preview less often, so the interface stays responsive.
        if not self._dirty or (
            not force and time.monotonic() - self._last < max(0.04, 2.0 * self._cost)
        ):
            return
        started = time.monotonic()
        self._dirty = False
        try:
            self.preview(context, self._current)
            self._update_gizmo(context)
            self._problem = ""
        except KernelError as exc:
            self.restore(context)
            self._problem = str(exc)
        self._last = time.monotonic()
        self._cost = self._last - started
        self._update_hud(context)
        if context.area:  # timer refreshes would otherwise stay invisible
            context.area.tag_redraw()

    def _finish(self, context, outcome):
        self._state.to(outcome)
        if self in _running:
            _running.remove(self)
        context.window_manager.event_timer_remove(self._timer)
        ui.hud = None
        ui.gizmo, ui.indicator, ui.hot_handle = (), None, ""
        ui.sketch = None
        if context.area:
            context.area.header_text_set(None)
            context.area.tag_redraw()

    def cancel(self, context):  # window closed or file loaded while running
        try:
            self.restore(context)
            self.discard(context)
        finally:
            self._finish(context, CANCELLED)

    def _confirm(self, context):
        if self._typed:
            typed = self._typed_value(context)
            if typed is None:
                ui.say(f"'{self._typed.text}' is not a valid value", True)
                return {"RUNNING_MODAL"}
            self._current = typed
        try:
            self.apply(context, self._current)
        except KernelError as exc:
            self.restore(context)
            self.discard(context)
            self._finish(context, FAILED)
            self.report({"ERROR"}, str(exc))
            ui.say(str(exc), True)
            return {"CANCELLED"}
        if self.value_kind:
            self.value = self._current
        self._finish(context, CONFIRMED)
        ui.say(f"{self.bl_label} done")
        sketch_bridge.after_edit(context)
        return {"FINISHED"}

    def _abort(self, context):
        self.restore(context)
        self.discard(context)
        self._finish(context, CANCELLED)
        ui.say(f"{self.bl_label} cancelled")
        return {"CANCELLED"}

    def modal(self, context, event):
        try:
            return self._handle(context, event)
        except Exception as exc:  # restore the preview before giving up
            import traceback

            traceback.print_exc()
            ui.say(f"{self.bl_label} failed: {exc}", True)
            self.report({"ERROR"}, f"{self.bl_label} failed: {exc}")
            return self._abort(context)

    def _handle(self, context, event):
        kind = event.type
        if not self._state.running:  # rolled back from outside
            return {"CANCELLED"}
        if kind == "TIMER":
            self._refresh(context)
            self._update_gizmo(context)  # keeps its screen size after zooming
            return {"PASS_THROUGH"}
        if kind in NAVIGATION or (kind.startswith("NUMPAD_") and kind not in _CONFIRM
                                  and not event.unicode):
            return {"PASS_THROUGH"}
        if kind == "MOUSEMOVE":
            return self._mouse_move(context, event)
        if kind in _MODIFIERS:  # Ctrl inverts snapping even without mouse motion
            self._shift, self._ctrl = event.shift, event.ctrl
            self._follow(context)
            return {"RUNNING_MODAL"}
        if kind == "LEFTMOUSE" and event.value == "RELEASE" and self._state == DRAGGING:
            self._state.to(ACTIVE)
            self.drag_end(context)
            ui.indicator = None
            self._changed(context)
            return {"RUNNING_MODAL"}
        if kind == "LEFTMOUSE" and event.value in {"PRESS", "DOUBLE_CLICK"}:
            return self._press(context, event)
        if event.value != "PRESS":
            return {"RUNNING_MODAL"}
        if kind == "ESC" and self._state == PICKING:
            self._state.to(ACTIVE)
            ui.indicator = None
            return {"RUNNING_MODAL"}
        if kind == "RIGHTMOUSE" or kind in _CONFIRM:
            return self._confirm(context)
        if kind == "ESC":
            return self._abort(context)
        self._shift, self._ctrl = event.shift, event.ctrl
        if kind == "TAB" and event.shift:
            ui.snap.enabled = not ui.snap.enabled
            self._follow(context)
        elif event.alt and kind in _SNAP_KEYS:
            ui.snap.toggle(_SNAP_KEYS[kind])
            self._follow(context)
        elif event.alt and kind == "Z":
            ui.through = not ui.through
        elif self._typed and event.unicode.isalpha() and self._typed.type(event.unicode):
            self._typed_changed(context)  # unit letters win over tool keys
            return {"RUNNING_MODAL"}
        elif self.key(context, event):
            pass
        elif kind == "BACK_SPACE":
            self._typed.backspace()
            self._typed_changed(context)
            return {"RUNNING_MODAL"}
        elif self.value_kind and self._typed.type(event.unicode):
            self._typed_changed(context)
            return {"RUNNING_MODAL"}
        self._changed(context)
        return {"RUNNING_MODAL"}

    def _mouse_move(self, context, event):
        raw = (event.mouse_region_x, event.mouse_region_y)
        factor = PRECISION if event.shift else 1.0
        self._mouse = tuple(m + (new - old) * factor
                            for m, new, old in zip(self._mouse, raw, self._raw))
        self._raw = raw
        self._shift, self._ctrl = event.shift, event.ctrl
        if self._state == PICKING:
            self.snap(context, force=True)
        else:
            self._follow(context)
            if self._state == ACTIVE:
                handle = self._handle_at(context, raw)
                ui.hot_handle = handle.id if handle else ""
        widget = self._widget(event)
        ui.hover = widget.id if widget else ""
        context.area.tag_redraw()
        return {"RUNNING_MODAL"}

    def _follow(self, context):
        dragging = self._state == DRAGGING
        if not self._typed and self.value_kind and (
                dragging or (self.follow_mouse and self._state == ACTIVE)):
            self._current = self.value_from_mouse(context, self._mouse)
            self._dirty = True
            self._refresh(context)

    def _press(self, context, event):
        if event.alt:
            return {"PASS_THROUGH"}
        widget = self._widget(event)
        if widget is not None:
            if widget.id == "confirm":
                return self._confirm(context)
            if widget.id == "cancel":
                return self._abort(context)
            if widget.id.startswith("opt:"):
                self.hud_option(context, widget.id[4:])
                self._changed(context)
            return {"RUNNING_MODAL"}
        self._raw = (event.mouse_region_x, event.mouse_region_y)
        if self._state == PICKING:
            # Picking a body or an edge must not depend on the snap settings.
            found = self.snap(context, force=True) if self.needs_snap_point() \
                else (None, None)
            if found:
                self._state.to(ACTIVE)
                self.point_picked(context, found[1])
                ui.indicator = None
                self._changed(context)
            return {"RUNNING_MODAL"}
        handle = self._handle_at(context, self._raw)
        if handle is not None:
            self._mouse = self._raw
            self._state.to(DRAGGING)
            ui.hot_handle = handle.id
            self.drag_start(context, handle)
            self._changed(context)
            return {"RUNNING_MODAL"}
        return self._confirm(context)

    def _widget(self, event):
        from .mode import session, shows_interface

        context = bpy.context
        if session.layout is None or not shows_interface(context.window, context.area, context.region):
            return None
        return session.layout.hit(event.mouse_region_x, event.mouse_region_y)

    def _typed_changed(self, context):
        if self._typed:
            value = self._typed_value(context)
        elif self.follow_mouse:
            value = self.value_from_mouse(context, self._mouse)
        else:
            value = self.default_value()
        if value is not None:
            self._current = value
        self._changed(context)

    def _changed(self, context):
        if not self._state.running:
            return
        self._dirty = True
        self._refresh(context, force=True)
        self._update_gizmo(context)
        self._update_hud(context)
        context.area.tag_redraw()


class ShapeTool(ModalTool):
    """A tool that replaces the geometry of one or more bodies."""

    value: bpy.props.FloatProperty(name="Distance", subtype="DISTANCE", unit="LENGTH")

    def compute(self, context, value):
        """``[(obj, new_shape), ...]``; must not change Blender data."""
        raise NotImplementedError

    def prepare(self, context):
        self._touched = []

    def local(self, obj, value):
        return transform.local_length(value, tuple(obj.scale))

    def is_idle(self, value):
        return abs(value) < 1e-5

    def preview(self, context, value):
        if self.is_idle(value):
            self.restore(context)
            return
        results = self.compute(context, value)
        for obj, shape in results:
            if obj not in self._touched:
                self._touched.append(obj)
            document.preview_mesh(obj, shape)

    def apply(self, context, value):
        if self.is_idle(value):
            raise InvalidInputError(f"{self.value_name} is zero: nothing to do")
        prepared = [
            (obj, document.prepare(shape, obj.get(document.PROP_QUALITY, "NORMAL")))
            for obj, shape in self.compute(context, value)
        ]
        for obj, result in prepared:
            document.commit(obj, result)
        ui.selection.clear()  # ids of the old shape are meaningless now
        self._touched = []

    def restore(self, context):
        for obj in getattr(self, "_touched", []):
            document.rebuild(obj)
        self._touched = []
