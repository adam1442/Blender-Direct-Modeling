# SPDX-License-Identifier: GPL-3.0-or-later
"""Enter and leave Direct Modeling, restoring every setting that was changed.

Changed while active, and nothing else: in the host 3D View the Blender toolbar,
tool settings bar, tool gizmo and overlay text are hidden, the active tool is set
to the plain selection tool and the object mode to Object. No keyconfig,
preference or theme value is ever written.
"""

import json
import time

import bpy
from bpy.app.handlers import persistent

from . import modal
from .state import ui

PROP_SNAPSHOT = "bdm_mode_snapshot"  # crash/recover backup, stored on the scene
SELECT_TOOL = "builtin.select"


class _Session:
    active = False
    token = 0           # a router started for an older token stops itself
    window = 0          # as_pointer() of the host window
    area = 0            # as_pointer() of the host area
    space = 0           # as_pointer() of its SpaceView3D, which survives maximizing
    snapshot = None
    handles = ()
    layout = None       # last drawn ui.layout.Layout
    last_autosave = 0.0


session = _Session()


def _views():
    for window in bpy.context.window_manager.windows:
        for index, area in enumerate(window.screen.areas):
            if area.type == "VIEW_3D":
                yield window, index, area


def window_region(area):
    return next((r for r in area.regions if r.type == "WINDOW"), None)


def shows_interface(window, area, region):
    """Is this the one region that carries the toolbar?

    Normally the host view. If the host is not on screen (maximized area or
    another workspace) the interface follows to the first 3D View of the screen.
    Only one region (of a quad view) carries it.
    """
    if not session.active or window.as_pointer() != session.window:
        return False
    views = [a for a in window.screen.areas if a.type == "VIEW_3D"]
    target = next((a for a in views if a.as_pointer() == session.area), views[0] if views else None)
    return target is not None and area == target and region == window_region(area)


def _tool_id(window):
    tool = window.workspace.tools.from_space_view3d_mode("OBJECT", create=False)
    return tool.idname if tool else SELECT_TOOL


def _set_tool(window, area, idname):
    try:
        with bpy.context.temp_override(window=window, area=area, region=window_region(area)):
            bpy.ops.wm.tool_set_by_id(name=idname)
    except (RuntimeError, TypeError) as exc:
        print(f"BDM: could not activate tool {idname}: {exc}")


def _settings(space):
    """(owner, attribute, value while the mode is active)"""
    return (
        (space, "show_region_toolbar", False),
        (space, "show_region_tool_header", False),
        (space, "show_gizmo_tool", False),
        (space.overlay, "show_text", False),
    )


def take_snapshot(window, area):
    space = area.spaces.active
    obj = window.view_layer.objects.active
    return {
        "workspace": window.workspace.name,
        "screen": window.screen.name,
        "area": list(window.screen.areas).index(area),
        "settings": [getattr(owner, name) for owner, name, _ in _settings(space)],
        "tool": _tool_id(window),
        "object": obj.name if obj else "",
        "mode": obj.mode if obj else "OBJECT",
    }


def _snapshot_area(snapshot):
    screen = bpy.data.screens.get(snapshot["screen"])
    if screen is None or snapshot["area"] >= len(screen.areas):
        return None
    area = screen.areas[snapshot["area"]]
    return area if area.type == "VIEW_3D" else None


def _host_space(snapshot):
    """The SpaceView3D whose settings were changed, wherever its area is now.

    Maximizing moves the space into a temporary area, so areas cannot be trusted.
    """
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.as_pointer() == session.space:
                    return space
    area = _snapshot_area(snapshot)
    return area.spaces.active if area else None


def _area_of(window, space):
    return next(
        (a for a in window.screen.areas
         if a.type == "VIEW_3D" and a.spaces.active.as_pointer() == space.as_pointer()),
        None,
    )


def _apply(space):
    for owner, name, value in _settings(space):
        setattr(owner, name, value)


def _restore_settings(space, snapshot):
    for (owner, name, _), value in zip(_settings(space), snapshot["settings"]):
        setattr(owner, name, value)


def _store(snapshot):
    for scene in bpy.data.scenes:
        if snapshot is None:
            if PROP_SNAPSHOT in scene:
                del scene[PROP_SNAPSHOT]
        elif scene.library is None:
            scene[PROP_SNAPSHOT] = json.dumps(snapshot)


def _add_draw_handlers():
    from ..ui import draw

    space = bpy.types.SpaceView3D
    session.handles = (
        space.draw_handler_add(draw.draw_overlay, (), "WINDOW", "POST_PIXEL"),
        space.draw_handler_add(draw.draw_scene, (), "WINDOW", "POST_VIEW"),
    )


def _remove_draw_handlers():
    for handle in session.handles:
        bpy.types.SpaceView3D.draw_handler_remove(handle, "WINDOW")
    session.handles = ()


def redraw():
    for _, _, area in _views():
        area.tag_redraw()


def enter(window, area):
    if session.active:
        return
    snapshot = take_snapshot(window, area)
    obj = window.view_layer.objects.active
    if obj is not None and obj.mode != "OBJECT":
        with bpy.context.temp_override(window=window, area=area, region=window_region(area)):
            bpy.ops.object.mode_set(mode="OBJECT")
    session.window, session.area = window.as_pointer(), area.as_pointer()
    session.space = area.spaces.active.as_pointer()
    session.snapshot = snapshot
    session.active = True
    session.token += 1
    session.last_autosave = time.monotonic()
    ui.reset()
    _set_tool(window, area, SELECT_TOOL)
    _apply(area.spaces.active)
    _store(snapshot)
    _add_draw_handlers()
    if not bpy.app.timers.is_registered(_autosave_tick):
        bpy.app.timers.register(_autosave_tick, first_interval=5.0, persistent=True)
    redraw()


def exit(restore_tool=True):  # noqa: A001 - mirrors enter()
    if not session.active:
        return
    snapshot = session.snapshot
    session.active = False
    session.token += 1
    _remove_draw_handlers()
    if bpy.app.timers.is_registered(_autosave_tick):
        bpy.app.timers.unregister(_autosave_tick)
    space = _host_space(snapshot)
    if space is not None:
        _restore_settings(space, snapshot)
    window = next((w for w in bpy.context.window_manager.windows
                   if w.as_pointer() == session.window), None)
    if window is not None and restore_tool:
        workspace = bpy.data.workspaces.get(snapshot["workspace"])
        # A maximized screen belongs to the same workspace: nothing to switch.
        if workspace is not None and window.workspace != workspace:
            window.workspace = workspace  # applied by Blender after this event
            bpy.app.timers.register(
                lambda: _restore_tool_and_mode(window, space, snapshot), first_interval=0.1)
        else:
            _restore_tool_and_mode(window, space, snapshot)
    _store(None)
    session.snapshot = session.layout = None
    ui.reset()
    redraw()


def _restore_tool_and_mode(window, space, snapshot):
    area = _area_of(window, space) if space is not None else None
    if area is None:
        return
    _set_tool(window, area, snapshot["tool"])
    _restore_object_mode(window, area, snapshot)


def _restore_object_mode(window, area, snapshot):
    obj = bpy.data.objects.get(snapshot["object"])
    if snapshot["mode"] == "OBJECT" or obj is None or obj.name not in window.view_layer.objects:
        return
    try:
        window.view_layer.objects.active = obj
        with bpy.context.temp_override(window=window, area=area, region=window_region(area)):
            bpy.ops.object.mode_set(mode=snapshot["mode"])
    except RuntimeError as exc:
        print(f"BDM: could not restore object mode: {exc}")


def _autosave_tick():
    """Blender never autosaves while a modal operator runs, so do it ourselves."""
    if not session.active:
        return None
    paths = bpy.context.preferences.filepaths
    if (
        paths.use_auto_save_temporary_files
        and ui.hud is None
        and time.monotonic() - session.last_autosave >= paths.auto_save_time * 60
        and "save_auto_save" in dir(bpy.ops.wm)
    ):
        window = next((w for w in bpy.context.window_manager.windows), None)
        if window is not None:
            try:
                with bpy.context.temp_override(window=window):
                    bpy.ops.wm.save_auto_save()
                session.last_autosave = time.monotonic()
            except RuntimeError as exc:
                print(f"BDM: autosave failed: {exc}")
    return 5.0


# Files must never be written with the mode's viewport settings in them.
@persistent
def _on_save_pre(*_args):
    if session.active:
        space = _host_space(session.snapshot)
        if space is not None:
            _restore_settings(space, session.snapshot)
    _store(None)


@persistent
def _on_save_post(*_args):
    if session.active:
        space = _host_space(session.snapshot)
        if space is not None:
            _apply(space)
        _store(session.snapshot)


@persistent
def _on_load_pre(*_args):
    modal.abort_running()
    exit(restore_tool=False)


@persistent
def _on_load(*_args):
    # A file written without save handlers (autosave, crash) still has the backup.
    for scene in bpy.data.scenes:
        text = scene.get(PROP_SNAPSHOT)
        if not text:
            continue
        try:
            snapshot = json.loads(text)
            area = _snapshot_area(snapshot)
            if area is not None:
                _restore_settings(area.spaces.active, snapshot)
        except (ValueError, KeyError, TypeError) as exc:
            print(f"BDM: could not restore the viewport: {exc}")
    _store(None)


@persistent
def _on_undo(*_args):
    # Undo can bring back an old backup property; keep it in step with reality.
    _store(session.snapshot if session.active else None)


def _handlers():
    handlers = bpy.app.handlers
    return (
        (handlers.save_pre, _on_save_pre),
        (handlers.save_post, _on_save_post),
        (handlers.save_post_fail, _on_save_post),
        (handlers.load_pre, _on_load_pre),
        (handlers.load_post, _on_load),
        (handlers.undo_post, _on_undo),
        (handlers.redo_post, _on_undo),
    )


def register():
    for target, function in _handlers():
        if function not in target:
            target.append(function)


def unregister():
    modal.abort_running()
    exit()
    for target, function in _handlers():
        if function in target:
            target.remove(function)
