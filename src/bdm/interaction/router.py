# SPDX-License-Identifier: GPL-3.0-or-later
"""The mode's modal event router.

It takes only what belongs to the mode (clicks and wheel on the interface,
selection clicks and mode hotkeys over a 3D View) and passes everything else,
including all viewport navigation, on to Blender.
"""

import time

import bpy

from ..tools import registry
from ..ui import layout
from . import keymap, pick_math, picking
from .mode import session, shows_interface, window_region
from .state import ui

_EDGE_MARGIN = 6  # leave area borders and corners to Blender
DRAG_PIXELS = 4  # movement that turns a click into a box or lasso
_WHEEL = {"WHEELUPMOUSE": -1, "WHEELDOWNMOUSE": 1}


def ui_scale(context):
    return context.preferences.system.ui_scale


def locate(window, x, y):
    """(area, region) under window coordinates; overlapping regions win."""
    def inside(r):
        return r.width > 1 and r.height > 1 and r.x <= x < r.x + r.width and r.y <= y < r.y + r.height

    for area in window.screen.areas:
        if inside(area):
            hits = [r for r in area.regions if inside(r)]
            hits.sort(key=lambda r: r.type == "WINDOW")
            return area, hits[0] if hits else None
    return None, None


def launch(context, tool, window=None, area=None):
    """Start a registry tool in the given view. Returns True if it started."""
    if not tool.availability(context):
        ui.say(tool.requires or f"{tool.label} is not available right now", True)
        return False
    ui.say("")
    ui.flyout = ""
    ui.preselect = None
    group, name = tool.operator.split(".")
    operator = getattr(getattr(bpy.ops, group), name)
    if window is None:
        window, area = context.window, context.area
    try:
        with context.temp_override(window=window, area=area, region=window_region(area)):
            operator("INVOKE_DEFAULT", True, **tool.props)
    except RuntimeError as exc:
        ui.say(str(exc).replace("Error: ", "").strip(), True)
        return False
    return True


def click_widget(context, widget, window, area):
    if widget.kind == "group":
        ui.flyout = "" if ui.flyout == widget.group else widget.group
        ui.flyout_scroll = 0.0
    elif widget.kind in ("tool", "mode"):
        tool = registry.get(widget.tool)
        if tool is not None:
            launch(context, tool, window, area)
    elif widget.kind == "more":
        step = 50.0 * ui_scale(context)
        ui.rail_scroll = max(0.0, ui.rail_scroll + (-step if widget.id == "more:up" else step))
    elif widget.id == "exit":
        with context.temp_override(window=window, area=area, region=window_region(area)):
            bpy.ops.bdm.exit()
    elif widget.id == "search":
        launch(context, registry.get("SYS-SEARCH"), window, area)


class BDM_OT_router(bpy.types.Operator):
    bl_idname = "bdm.router"
    bl_label = "Direct Modeling Input"
    bl_options = {"INTERNAL"}

    def invoke(self, context, _event):
        self._token = session.token
        self._swallow_release = False
        self._press = None  # a click, box or lasso in progress
        self._last_click = (0.0, (0, 0))
        self._hover_time, self._hover_cost = 0.0, 0.0
        self._timer = context.window_manager.event_timer_add(0.25, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _stop(self, context):
        context.window_manager.event_timer_remove(self._timer)

    def cancel(self, context):
        self._stop(context)

    def modal(self, context, event):
        if not session.active or session.token != self._token:
            self._stop(context)
            return {"FINISHED", "PASS_THROUGH"}
        if event.type == "TIMER" or ui.hud is not None:  # a running tool owns input
            return {"PASS_THROUGH"}
        try:
            return self._route(context, event)
        except Exception as exc:  # never leave the user with a dead router
            import traceback

            traceback.print_exc()
            ui.say(f"Internal error: {exc}", True)
            return {"PASS_THROUGH"}

    def _route(self, context, event):
        if self._press is not None:
            return self._drag(context, event)
        if event.type == "LEFTMOUSE" and event.value == "RELEASE" and self._swallow_release:
            self._swallow_release = False
            return {"RUNNING_MODAL"}
        window = context.window
        area, region = locate(window, event.mouse_x, event.mouse_y)
        if area is None or area.type != "VIEW_3D" or region is None or region.type != "WINDOW":
            if event.type == "MOUSEMOVE":
                self._preselect(context, None)
            if event.type == "MOUSEMOVE" and ui.hover:
                ui.hover = ""
                for other in window.screen.areas:
                    if other.type == "VIEW_3D":
                        other.tag_redraw()
            return {"PASS_THROUGH"}

        coord = (event.mouse_x - region.x, event.mouse_y - region.y)
        widget = None
        if session.layout is not None and shows_interface(window, area, region):
            widget = session.layout.hit(*coord)

        if event.type == "MOUSEMOVE":
            hover = widget.id if widget else ""
            ui.mouse = coord
            if hover != ui.hover:
                ui.hover = hover
                area.tag_redraw()
            if widget is None and not ui.flyout and context.mode == "OBJECT":
                self._preselect(context, (window, area, region, coord))
            else:
                self._preselect(context, None)
            return {"PASS_THROUGH"}

        if event.type in _WHEEL:
            if widget is None:
                return {"PASS_THROUGH"}
            step = _WHEEL[event.type] * 48.0 * ui_scale(context)
            if widget.scroll == "flyout":
                ui.flyout_scroll = max(0.0, ui.flyout_scroll + step)
            elif widget.scroll == "rail":
                ui.rail_scroll = max(0.0, ui.rail_scroll + step)
            area.tag_redraw()
            return {"RUNNING_MODAL"}

        if event.type == "LEFTMOUSE" and event.value in {"PRESS", "DOUBLE_CLICK"}:
            return self._click(context, event, window, area, region, coord, widget)

        if event.type == "RIGHTMOUSE" and event.value == "PRESS" and (ui.flyout or widget):
            ui.flyout = ""
            area.tag_redraw()
            return {"RUNNING_MODAL"}

        if event.value == "PRESS" and not event.type.startswith(("MOUSE", "TIMER", "NDOF")):
            return self._key(context, event, window, area)
        return {"PASS_THROUGH"}

    def _click(self, context, event, window, area, region, coord, widget):
        if widget is not None:
            self._swallow_release = True
            if widget.enabled:
                click_widget(context, widget, window, area)
            area.tag_redraw()
            return {"RUNNING_MODAL"}
        x, y = coord
        scale = ui_scale(context)
        space = area.spaces.active
        on_border = (
            x < _EDGE_MARGIN or y < _EDGE_MARGIN
            or x > region.width - _EDGE_MARGIN or y > region.height - _EDGE_MARGIN
        )
        on_gizmo = space.show_gizmo and space.show_gizmo_navigate and layout.in_navigation(
            x, y, region.width, region.height, scale, layout.region_insets(area, region)
        )
        if event.alt or event.oskey or on_border or on_gizmo or context.mode != "OBJECT":
            return {"PASS_THROUGH"}
        if ui.flyout:
            ui.flyout = ""
            self._swallow_release = True
            area.tag_redraw()
        else:
            ui.say("")
            self._press = {
                "window": window, "area": area, "region": region, "points": [coord],
                "lasso": event.ctrl, "extend": event.shift, "dragged": False,
                "double": event.value == "DOUBLE_CLICK" or self._is_double(context, coord),
            }
        return {"RUNNING_MODAL"}

    def _is_double(self, context, coord):
        when, where = self._last_click
        limit = context.preferences.inputs.mouse_double_click_time / 1000.0
        reach = DRAG_PIXELS * ui_scale(context)
        return (time.monotonic() - when <= limit
                and max(abs(coord[0] - where[0]), abs(coord[1] - where[1])) <= reach)

    def _drag(self, context, event):
        """Between mouse down and up: click, box (drag) or lasso (Ctrl+drag)."""
        press = self._press
        region, start = press["region"], press["points"][0]
        coord = (event.mouse_x - region.x, event.mouse_y - region.y)
        if event.type == "MOUSEMOVE":
            limit = DRAG_PIXELS * ui_scale(context)
            if max(abs(coord[0] - start[0]), abs(coord[1] - start[1])) > limit:
                press["dragged"] = True
            if press["dragged"]:
                if press["lasso"]:
                    last = press["points"][-1]
                    if abs(coord[0] - last[0]) + abs(coord[1] - last[1]) >= 3:
                        press["points"].append(coord)
                    ui.region_shape = tuple(press["points"])
                else:
                    ui.region_shape = pick_math.rectangle(start, coord)
                ui.crossing = coord[0] < start[0]
                ui.preselect = None
                press["area"].tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type in {"ESC", "RIGHTMOUSE"} and event.value == "PRESS":
            self._press, ui.region_shape = None, ()
            self._swallow_release = True
            press["area"].tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type != "LEFTMOUSE" or event.value != "RELEASE":
            return {"RUNNING_MODAL"}
        polygon, ui.region_shape, self._press = ui.region_shape, (), None
        self._last_click = (0.0, (0, 0)) if press["dragged"] or press["double"] else (
            time.monotonic(), start)
        scale = ui_scale(context)
        window, area = press["window"], press["area"]
        with context.temp_override(window=window, area=area, region=region):
            data = region.data
            if press["dragged"]:
                if len(polygon) >= 3:
                    picking.select_region(bpy.context, region, data, polygon, ui.crossing,
                                          press["extend"])
            elif press["double"] and ui.selection.mode in ("EDGE", "FACE"):
                picking.pick_chain(bpy.context, region, data, start, press["extend"], scale)
            else:
                picking.pick(bpy.context, region, data, start, press["extend"], scale)
        for other in window.screen.areas:
            if other.type == "VIEW_3D":
                other.tag_redraw()
        return {"RUNNING_MODAL"}

    def _preselect(self, context, target):
        """Highlight what a click would select (throttled on slow scenes)."""
        found, area = None, None
        if target is not None:
            if time.monotonic() - self._hover_time < max(0.03, 3.0 * self._hover_cost):
                return
            window, area, region, coord = target
            started = time.monotonic()
            with context.temp_override(window=window, area=area, region=region):
                obj, index = picking.under_mouse(
                    bpy.context, region, region.data, coord, ui_scale(context))
            if obj is not None and picking.body_id(obj):
                found = (picking.body_id(obj), ui.selection.mode, index)
            self._hover_time = time.monotonic()
            self._hover_cost = self._hover_time - started
        if found != ui.preselect:
            ui.preselect = found
            for other in context.window.screen.areas:
                if other.type == "VIEW_3D":
                    other.tag_redraw()

    def _key(self, context, event, window, area):
        if event.type == "ESC" and ui.flyout:
            ui.flyout = ""
            area.tag_redraw()
            return {"RUNNING_MODAL"}
        if context.mode != "OBJECT":
            return {"PASS_THROUGH"}
        if event.type == "TAB" and not (event.ctrl or event.alt or event.shift):
            ui.say("Edit Mode is off in Direct Modeling: Exit first to edit the mesh", True)
            area.tag_redraw()
            return {"RUNNING_MODAL"}
        table = keymap.table(registry.all_tools())
        tool = table.get(keymap.chord(event.type, event.shift, event.ctrl, event.alt))
        if tool is None or event.oskey:
            return {"PASS_THROUGH"}
        if not event.is_repeat:
            launch(context, tool, window, area)
            area.tag_redraw()
        return {"RUNNING_MODAL"}


def register():
    bpy.utils.register_class(BDM_OT_router)


def unregister():
    bpy.utils.unregister_class(BDM_OT_router)
