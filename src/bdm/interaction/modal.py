# SPDX-License-Identifier: GPL-3.0-or-later
"""Base class of every interactive tool.

Contract: live preview (throttled, coarse), typed values, Enter / LMB / RMB
confirm, Esc cancel, exactly one undo step, and the stored geometry is only
written when the whole operation has succeeded. ``execute`` runs the same
operation from the operator properties, for scripts, redo and tests.
"""

import math
import time

import bpy
from bpy_extras import view3d_utils

from ..bridge import document
from ..core import transform
from ..core.errors import InvalidInputError, KernelError
from . import numeric
from .state import ToolHud, ui

NAVIGATION = {
    "MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE", "WHEELINMOUSE", "WHEELOUTMOUSE",
    "TRACKPADPAN", "TRACKPADZOOM", "MOUSEROTATE", "MOUSESMARTZOOM",
    "NDOF_MOTION", "NUMPAD_PERIOD",
}
_CONFIRM = {"RET", "NUMPAD_ENTER", "SPACE"}
_running = []  # tools with a live preview


def abort_running():
    """Roll back live previews before the add-on goes away or a file is replaced."""
    for tool in list(_running):
        try:
            tool.restore(bpy.context)
            tool._finish(bpy.context)
        except (ReferenceError, RuntimeError, AttributeError) as exc:
            print(f"BDM: could not roll back a running tool: {exc}")
    _running.clear()


class ModalTool:
    bl_options = {"REGISTER", "UNDO"}

    value_kind = "LENGTH"  # LENGTH, ANGLE, FACTOR or None
    value_name = "Distance"
    hint = "Drag or type a value  |  Enter / LMB / RMB confirm  |  Esc cancel"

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
        pass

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

    # --- shared behaviour -----------------------------------------------
    def execute(self, context):
        try:
            self.prepare(context)
            self.apply(context, self.value)
        except KernelError as exc:
            self.restore(context)
            self.report({"ERROR"}, str(exc))
            ui.say(str(exc), True)
            return {"CANCELLED"}
        return {"FINISHED"}

    def invoke(self, context, event):
        if bpy.app.background or context.area is None or context.area.type != "VIEW_3D":
            return self.execute(context)
        self._typed = numeric.NumericInput()
        self._start = self._mouse = (event.mouse_region_x, event.mouse_region_y)
        self._pivot = None
        self._world_per_pixel = 0.01
        try:
            self.prepare(context)
        except KernelError as exc:
            self.restore(context)
            self.report({"WARNING"}, str(exc))
            ui.say(str(exc), True)
            return {"CANCELLED"}
        self._world_per_pixel = self._pixel_size(context, self._pivot)
        self._current = self.default_value()
        self._dirty, self._last, self._cost = True, 0.0, 0.0
        self._problem = ""
        try:
            self._update_hud(context)
        except Exception:
            ui.hud = None
            self.restore(context)
            raise
        self._timer = context.window_manager.event_timer_add(0.05, window=context.window)
        context.window_manager.modal_handler_add(self)
        self._done = False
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
        if self.value_kind == "LENGTH":
            units = context.scene.unit_settings
            unit = numeric.default_unit(units.system, units.length_unit)
            return self._typed.length(unit, units.scale_length)
        number = self._typed.number()
        if number is not None and self.value_kind == "ANGLE":
            return math.radians(number)
        return number

    def _update_hud(self, context):
        fields = []
        if self.value_kind:
            fields.append((self.value_name, self._value_text(context, self._current)))
        fields.extend(self.extra_fields())
        if self._problem:
            fields.append(("Problem", self._problem))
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
            self._problem = ""
        except KernelError as exc:
            self.restore(context)
            self._problem = str(exc)
        self._last = time.monotonic()
        self._cost = self._last - started
        self._update_hud(context)

    def _finish(self, context):
        self._done = True
        if self in _running:
            _running.remove(self)
        context.window_manager.event_timer_remove(self._timer)
        ui.hud = None
        if context.area:
            context.area.header_text_set(None)
            context.area.tag_redraw()

    def cancel(self, context):  # window closed or file loaded while running
        try:
            self.restore(context)
        finally:
            self._finish(context)

    def _confirm(self, context):
        if self._typed:
            typed = self._typed_value(context)
            if typed is None:
                ui.say("The typed value is not a number", True)
                return {"RUNNING_MODAL"}
            self._current = typed
        try:
            self.apply(context, self._current)
        except KernelError as exc:
            self.restore(context)
            self._finish(context)
            self.report({"ERROR"}, str(exc))
            ui.say(str(exc), True)
            return {"CANCELLED"}
        self.value = self._current
        self._finish(context)
        ui.say(f"{self.bl_label} done")
        return {"FINISHED"}

    def _abort(self, context):
        self.restore(context)
        self._finish(context)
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
        if self._done:  # rolled back from outside
            return {"CANCELLED"}
        if kind == "TIMER":
            self._refresh(context)
            return {"PASS_THROUGH"}
        if kind in NAVIGATION or (kind.startswith("NUMPAD_") and kind not in _CONFIRM
                                  and not event.unicode):
            return {"PASS_THROUGH"}
        if kind == "MOUSEMOVE":
            self._mouse = (event.mouse_region_x, event.mouse_region_y)
            if not self._typed and self.value_kind:
                self._current = self.value_from_mouse(context, self._mouse)
                self._dirty = True
                self._refresh(context)
            widget = self._widget(event)
            ui.hover = widget.id if widget else ""
            context.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.value != "PRESS":
            return {"RUNNING_MODAL"}
        if kind == "LEFTMOUSE":
            if event.alt:
                return {"PASS_THROUGH"}
            widget = self._widget(event)
            if widget is None:
                return self._confirm(context)
            if widget.id == "confirm":
                return self._confirm(context)
            if widget.id == "cancel":
                return self._abort(context)
            if widget.id.startswith("opt:"):
                self.hud_option(context, widget.id[4:])
                self._changed(context)
            return {"RUNNING_MODAL"}
        if kind == "RIGHTMOUSE" or kind in _CONFIRM:
            return self._confirm(context)
        if kind == "ESC":
            return self._abort(context)
        if self.key(context, event):
            self._changed(context)
        elif kind == "BACK_SPACE":
            self._typed.backspace()
            self._typed_changed(context)
        elif self.value_kind and self._typed.type(event.unicode):
            self._typed_changed(context)
        return {"RUNNING_MODAL"}

    def _widget(self, event):
        from .mode import session, shows_interface

        context = bpy.context
        if session.layout is None or not shows_interface(context.window, context.area, context.region):
            return None
        return session.layout.hit(event.mouse_region_x, event.mouse_region_y)

    def _typed_changed(self, context):
        value = self._typed_value(context) if self._typed else self.value_from_mouse(context, self._mouse)
        if value is not None:
            self._current = value
        self._changed(context)

    def _changed(self, context):
        self._dirty = True
        self._refresh(context, force=True)
        self._update_hud(context)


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
