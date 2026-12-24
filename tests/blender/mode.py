"""Direct Modeling mode and every tool, run headless through the real operators.

blender --background --python-exit-code 1 --python tests/blender/mode.py
"""

import importlib
import math
import os
import tempfile
import traceback

import addon_utils
import bpy
from mathutils import Vector

MODULE = "bl_ext.user_default.blender_direct_modeling"


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("OK:", message)


def load(name):
    return importlib.import_module(f"{MODULE}.{name}")


def close(a, b, tolerance=1e-4):
    return abs(a - b) <= tolerance * max(abs(b), 1.0)


def volume(obj):
    return load("core.measure").volume(load("bridge.document").get_shape(obj))


def view():
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    return window, area


def view_settings(area):
    space = area.spaces.active
    return (space.show_region_toolbar, space.show_region_tool_header,
            space.show_gizmo_tool, space.overlay.show_text)


def reset():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    load("interaction.state").ui.selection.clear()
    load("interaction.state").ui.selection.set_mode("BODY")


def active():
    return bpy.context.view_layer.objects.active


def box(**sizes):
    check(bpy.ops.bdm.add_box(**sizes) == {"FINISHED"}, "box added")
    return active()


def select_sub(obj, kind, predicate):
    """Select the ids of ``kind`` whose mesh data satisfies ``predicate``."""
    ui = load("interaction.state").ui
    picking = load("interaction.picking")
    Ref = load("core.selection").Ref
    topology = load("core.topology").Topology(load("bridge.document").get_shape(obj))
    ui.selection.set_mode(kind.upper())
    ui.selection.clear()
    found = [i for i in range(topology.count(kind)) if predicate(i)]
    for index in found:
        ui.selection.pick(Ref(picking.body_id(obj), kind, index, picking.stamp(obj)), True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return found


def top_face(obj):
    ops = load("core.ops")
    shape = load("bridge.document").get_shape(obj)
    found = select_sub(obj, "face", lambda i: ops.face_frame(shape, i)[1][2] > 0.9)
    check(len(found) == 1, "found the top face")


def expect_failure(operator, obj, message, **options):
    before = obj["bdm_brep"]
    try:
        result = operator(**options)
    except RuntimeError as exc:  # an ERROR report raises in scripted calls
        print("expected:", str(exc).strip())
        result = {"CANCELLED"}
    check(result == {"CANCELLED"} and obj["bdm_brep"] == before, message)


def test_registry():
    registry = load("tools.registry")
    keymap = load("interaction.keymap")
    table = keymap.table(registry.all_tools())
    for key, shift in (("ONE", 0), ("TWO", 0), ("THREE", 0), ("FOUR", 0), ("G", 0), ("R", 0),
                       ("S", 0), ("E", 0), ("B", 0), ("O", 0), ("Q", 0), ("X", 0), ("F", 0),
                       ("A", 1)):
        check(keymap.chord(key, shift) in table, f"hotkey {'Shift+' if shift else ''}{key} is bound")
    for tool in registry.all_tools():
        group, name = tool.operator.split(".")
        check(name in dir(getattr(bpy.ops, group)), f"{tool.id} has an operator")
        check(tool.group in ("Select", "System") or tool.icon in load("ui.icons_data").ICONS,
              f"{tool.id} has an icon")


def test_no_shadowed_operator_attributes():
    """An attribute such as ``options`` on an operator silently loses to Blender's own."""
    reserved = set(bpy.types.Operator.bl_rna.properties.keys()) - {
        "bl_idname", "bl_label", "bl_description", "bl_options", "bl_property",
        "bl_translation_context", "bl_undo_group", "bl_cursor_pending", "name",
    }
    for module in load("tools")._modules():
        for cls in module.CLASSES:
            own = set()
            for base in cls.__mro__:
                if base.__module__.startswith(MODULE):
                    own.update(vars(base))
                    own.update(getattr(base, "__annotations__", {}))
            check(not own & reserved, f"{cls.__name__} shadows nothing {sorted(own & reserved)}")


def test_mode_restores_settings():
    window, area = view()
    space = area.spaces.active
    space.show_region_toolbar, space.overlay.show_text = True, True
    before = view_settings(area)
    keys = len(bpy.context.window_manager.keyconfigs.user.keymaps["Object Mode"].keymap_items)
    check(bpy.ops.bdm.enter() == {"FINISHED"}, "entered Direct Modeling")
    mode = load("interaction.mode")
    check(mode.session.active and view_settings(area) == (False, False, False, False),
          "mode hides the Blender tool UI")
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "in_mode.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
        check(view_settings(area) == (False, False, False, False), "still in mode after saving")
        check(mode.PROP_SNAPSHOT in bpy.context.scene, "crash backup is stored on the scene")
    check(bpy.ops.bdm.exit() == {"FINISHED"}, "left Direct Modeling")
    check(view_settings(area) == before, "every viewport setting is restored")
    check(mode.PROP_SNAPSHOT not in bpy.context.scene, "backup removed on exit")
    after = len(bpy.context.window_manager.keyconfigs.user.keymaps["Object Mode"].keymap_items)
    check(after == keys, "the user's keymap is untouched")

    # A file that still carries the backup (autosave, crash) is restored on load.
    bpy.ops.bdm.enter()
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "crash.blend")
        bpy.app.handlers.save_pre.remove(mode._on_save_pre)
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
        bpy.app.handlers.save_pre.append(mode._on_save_pre)
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=True)
        window, area = view()
        check(not mode.session.active, "loading a file ends the mode")
        check(view_settings(area) == before, "recovered file gets the original settings back")
        check(mode.PROP_SNAPSHOT not in bpy.context.scene, "stale backup removed")


def test_exit_while_maximized():
    """Maximizing swaps the view into another area; restore must follow it."""
    window, area = view()
    before = view_settings(area)
    screen = window.screen.name
    bpy.ops.bdm.enter()
    with bpy.context.temp_override(window=window, area=area):
        bpy.ops.screen.screen_full_area()
    check(window.screen.name != screen, "view maximized")
    bpy.ops.bdm.exit()
    window, area = view()
    check(view_settings(area) == before, "exit while maximized restores the view")
    with bpy.context.temp_override(window=window, area=area):
        bpy.ops.screen.screen_full_area()
    window, area = view()
    check(window.screen.name == screen and view_settings(area) == before,
          "still restored after leaving the maximized view")


def test_extrude_offset_fillet_delete():
    reset()
    obj = box(width=2, depth=2, height=2)
    top_face(obj)
    check(bpy.ops.bdm.extrude(value=1.0) == {"FINISHED"} and close(volume(obj), 12), "extrude adds")
    top_face(obj)
    check(bpy.ops.bdm.extrude(value=-2.0) == {"FINISHED"} and close(volume(obj), 4), "extrude cuts")
    top_face(obj)
    expect_failure(bpy.ops.bdm.extrude, obj, "extrude through the body is refused", value=-5.0)
    check(bpy.ops.bdm.offset(value=1.0) == {"FINISHED"} and close(volume(obj), 8), "offset face")
    load("interaction.state").ui.selection.set_mode("BODY")
    check(bpy.ops.bdm.offset(value=0.5) == {"FINISHED"} and close(volume(obj), 27), "offset body")
    top_face(obj)
    check(bpy.ops.bdm.fillet(value=0.3) == {"FINISHED"}, "fillet the edges of a face")
    faces = load("core.topology").Topology(load("bridge.document").get_shape(obj)).face_count
    check(faces > 6 and volume(obj) < 27, "fillet added faces")
    check(not obj.data.validate(), "filleted mesh is clean")

    reset()
    obj = box(width=2, depth=2, height=2)
    select_sub(obj, "edge", lambda i: i == 0)
    check(bpy.ops.bdm.fillet(value=0.2, kind="CHAMFER") == {"FINISHED"} and close(volume(obj), 7.96),
          "chamfer one edge")
    select_sub(obj, "edge", lambda i: i == 0)
    expect_failure(bpy.ops.bdm.fillet, obj, "oversized fillet leaves the body untouched", value=50.0)
    check(bpy.ops.bdm.delete() == {"CANCELLED"} and obj.name in bpy.data.objects,
          "X in edge mode never deletes the body")
    topology = load("core.topology").Topology(load("bridge.document").get_shape(obj))
    ops = load("core.ops")
    shape = load("bridge.document").get_shape(obj)
    select_sub(obj, "face", lambda i: sum(abs(c) > 0.3 for c in ops.face_frame(shape, i)[1]) > 1)
    check(bpy.ops.bdm.delete() == {"FINISHED"} and close(volume(obj), 8),
          f"delete the chamfer face and heal ({topology.face_count} faces before)")
    load("interaction.state").ui.selection.set_mode("BODY")
    obj.select_set(True)
    check(bpy.ops.bdm.delete() == {"FINISHED"} and not bpy.data.objects, "delete the body")

    # A scaled body stores B-spline planes; extrude must still accept them.
    obj = box(width=2, depth=2, height=2)
    check(bpy.ops.bdm.scale(value=2.0, axis="X") == {"FINISHED"} and close(volume(obj), 16),
          "axis scale is baked into the exact geometry")
    check(tuple(obj.scale) == (1, 1, 1), "object scale stays uniform")
    top_face(obj)
    check(bpy.ops.bdm.extrude(value=1.0) == {"FINISHED"} and close(volume(obj), 24),
          "extrude works after an axis scale")


def test_booleans():
    for operation, expected in (("UNION", 8 + 8 - 4), ("DIFFERENCE", 4), ("INTERSECT", 4)):
        reset()
        second = box(width=2, depth=2, height=2)
        second.location.x = 1.0
        first = box(width=2, depth=2, height=2)
        second.select_set(True)
        bpy.context.view_layer.update()
        check(bpy.ops.bdm.boolean(operation=operation) == {"FINISHED"}
              and close(volume(first), expected) and len(bpy.data.objects) == 1,
              f"{operation.lower()} volume {expected}")
    reset()
    far = box()
    far.location.x = 10
    near = box()
    far.select_set(True)
    bpy.context.view_layer.update()
    expect_failure(bpy.ops.bdm.boolean, near, "empty intersection is refused", operation="INTERSECT")
    check(len(bpy.data.objects) == 2, "both bodies survive a failed boolean")


def test_transforms():
    reset()
    obj = box()
    check(bpy.ops.bdm.move(offset=(1, 2, 3)) == {"FINISHED"}, "move")
    bpy.context.view_layer.update()
    check(all(close(a, b) for a, b in zip(obj.location, (1, 2, 3))), "moved by the offset")
    check(bpy.ops.bdm.rotate(value=math.pi / 2, axis="Z") == {"FINISHED"}, "rotate")
    check(close(obj.rotation_euler.z, math.pi / 2), "rotated 90 degrees about its own centre")
    check(close(obj.location.x, 1) and close(obj.location.y, 2), "centre did not move")
    check(bpy.ops.bdm.scale(value=2.0) == {"FINISHED"} and all(close(s, 2) for s in obj.scale),
          "uniform scale stays on the object")
    top_face(obj)
    check(bpy.ops.bdm.extrude(value=2.0) == {"FINISHED"} and close(volume(obj), 12),
          "distance on a scaled body is in world units")


def test_selection_and_primitives():
    reset()
    ui = load("interaction.state").ui
    for mode in ("VERTEX", "EDGE", "FACE", "BODY"):
        bpy.ops.bdm.select_mode(mode=mode)
        check(ui.selection.mode == mode, f"selection mode {mode}")
    for name, expected in (("add_cylinder", 2 * math.pi), ("add_sphere", 4 * math.pi / 3),
                           ("add_cone", 2 * math.pi / 3), ("add_torus", 2 * math.pi**2 * 1.5 * 0.16)):
        getattr(bpy.ops.bdm, name)()
        check(close(volume(active()), expected), f"{name} volume")


def test_disable_inside_mode():
    bpy.ops.wm.read_homefile(use_empty=False)
    window, area = view()
    before = view_settings(area)
    bpy.ops.bdm.enter()
    addon_utils.disable(MODULE, default_set=False)
    check(view_settings(area) == before, "disabling the add-on restores the viewport")
    addon_utils.enable(MODULE, default_set=False)
    check(not load("interaction.mode").session.active, "re-enabled outside the mode")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=False)
    if MODULE not in bpy.context.preferences.addons:
        addon_utils.enable(MODULE, default_set=True)
    test_registry()
    test_no_shadowed_operator_attributes()
    test_mode_restores_settings()
    test_selection_and_primitives()
    test_extrude_offset_fillet_delete()
    test_booleans()
    test_transforms()
    # Last but one: screen switching disturbs the background context.
    test_exit_while_maximized()
    test_disable_inside_mode()
    print("MODE TEST PASSED")


try:
    main()
except BaseException:
    detail = traceback.format_exc()[-1500:]
    print("::error title=Blender mode test::" + detail.replace("%", "%25").replace("\n", "%0A"))
    raise
