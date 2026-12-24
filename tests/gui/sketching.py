"""Draw and edit curves with simulated mouse and keyboard input.

BDM_GUI_TEST=tests/gui/sketching.py scripts/test_gui_linux.sh /path/to/blender
"""

import os
import traceback
from pathlib import Path

# Share the Driver of the interaction test without running its scenario.
_source = (Path(__file__).parent / "interaction.py").read_text()
exec(_source[:_source.rindex("\nmain()")], globals())  # noqa: S102
from mathutils import Euler, Vector  # noqa: E402

_CODES = {"0": "ZERO", "1": "ONE", "2": "TWO", "3": "THREE", "4": "FOUR", "5": "FIVE",
          "6": "SIX", "7": "SEVEN", "8": "EIGHT", "9": "NINE", ".": "PERIOD"}


def curves():
    return [o for o in bpy.context.scene.objects if o.get("bdm_kind") == "wire"]


def faces():
    total = set()
    for obj in bpy.context.scene.objects:
        if "bdm_regions" in obj:
            total |= {(obj.name, d.value) for d in obj.data.attributes["bdm_face_id"].data}
    return len(total)


def size(obj):
    bpy.context.view_layer.update()
    values = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return tuple(round(max(v[i] for v in values) - min(v[i] for v in values), 2) for i in range(3))


def scenario():
    addon_utils.enable(MODULE, default_set=True)
    yield 0.5
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    d = Driver()
    scene_ui = d.ui
    window, area, region = d.window, d.area, d.region
    yield from d.move((region.x + 40, region.y + 40))  # leaving the splash closes it
    yield from d.key("ESC")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.bdm.enter()
    d.rv3d.view_perspective = "ORTHO"
    d.rv3d.view_rotation = Euler((0, 0, 0)).to_quaternion()
    d.rv3d.view_location = (0, 0, 0)
    d.rv3d.view_distance = 16.0
    yield 1.0

    # --- rectangle with typed width and height ----------------------------------
    yield from d.move(d.screen((-3, -2, 0)))
    yield from d.key("R", shift=True)
    check(scene_ui.hud is not None and scene_ui.hud.title, "Shift+R starts the rectangle tool")
    yield from d.click(d.screen((-3, -2, 0)))
    yield from d.move(d.screen((1, 1, 0)))
    check(scene_ui.sketch is not None and scene_ui.sketch.lines, "a preview is shown")
    d.shot("01_rect_preview")
    for character in "4":
        yield from d.key(_CODES[character], unicode=character)
    yield from d.key("TAB")
    check(any("locked" in text for _, text in scene_ui.hud.fields), "the typed width is locked")
    yield from d.key(_CODES["3"], unicode="3")
    yield from d.key("RET")
    check(scene_ui.hud is None and len(curves()) == 1, "Enter creates the rectangle")
    check(size(curves()[0]) == (4.0, 3.0, 0.0), f"with the typed size {size(curves()[0])}")
    check(faces() == 1, "a region face appears")

    # --- circle by clicks ---------------------------------------------------------
    yield from d.key("C", unicode="c")
    yield from d.click(d.screen((-1, -0.5, 0)))
    yield from d.click(d.screen((0, -0.5, 0)))
    check(len(curves()) == 2 and faces() == 2, "a clicked circle makes a hole")
    d.shot("02_hole")

    # --- Esc leaves nothing behind -----------------------------------------------
    yield from d.key("L", unicode="l")
    yield from d.click(d.screen((3, 3, 0)))
    yield from d.move(d.screen((3, 3, 0)))
    yield from d.key("ESC")
    check(scene_ui.hud is None and scene_ui.sketch is None and len(curves()) == 2,
          "Esc cancels without creating anything")

    # --- polyline, finished with the right button ---------------------------------
    yield from d.key("L", shift=True)
    for point in ((2, 0, 0), (4, 0, 0), (4, 2, 0)):
        yield from d.click(d.screen(point))
    yield from d.key("BACK_SPACE")
    yield from d.click(d.screen((4, -2, 0)))
    yield from d.move(d.screen((5, -2, 0)))
    d.event("RIGHTMOUSE")
    yield 0.3
    d.event("RIGHTMOUSE", "RELEASE")
    yield 0.3
    check(len(curves()) == 3 and len(curves()[-1].data.edges) == 2,
          "right button finishes a polyline")

    # --- trim by clicking, then undo ------------------------------------------------
    yield from d.key("L", unicode="l")
    yield from d.click(d.screen((-4, 3, 0)))
    yield from d.click(d.screen((3, 3, 0)))
    yield from d.key("L", unicode="l")
    yield from d.click(d.screen((0, 4, 0)))
    yield from d.click(d.screen((0, 2, 0)))
    cross = curves()[-2]
    before = cross["bdm_brep"]
    name = cross.name
    yield from d.key("T", unicode="t")
    yield from d.move(d.screen((2, 3, 0)))
    yield from d.click(d.screen((2, 3, 0)))
    check(scene_ui.sketch is not None and scene_ui.sketch.removed, "trim shows what goes")
    d.shot("03_trim")
    yield from d.key("RET")
    check(scene_ui.hud is None and size(bpy.data.objects[name])[0] == 4.0,
          f"trim applied {size(bpy.data.objects[name])}")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.ed.undo()
    yield 0.6
    check(bpy.data.objects[name]["bdm_brep"] == before, "one undo restores the line")

    # --- offset with a typed distance ----------------------------------------------
    rect = curves()[0]
    yield from d.key("FOUR", unicode="4")
    yield from d.click(d.screen((-3, 0.5, 0)))
    check(rect in bpy.context.selected_objects, "a curve can be clicked")
    count = len(curves())
    yield from d.key("O", shift=True)
    yield from d.move(d.screen((-3.6, 0.5, 0)))
    check(scene_ui.sketch is not None and scene_ui.sketch.lines, "offset preview")
    for character in "0.5":
        yield from d.key(_CODES[character], unicode=character)
    yield from d.key("RET")
    check(len(curves()) == count + 1 and size(curves()[-1])[:2] == (5.0, 4.0),
          "typed offset goes outward")

    # --- curve fillet -----------------------------------------------------------------
    yield from d.click(d.screen((-3, 0.5, 0)))
    brep = rect["bdm_brep"]
    yield from d.key("B", shift=True)
    for character in "0.5":
        yield from d.key(_CODES[character], unicode=character)
    yield from d.key("RET")
    check(rect["bdm_brep"] != brep and scene_ui.hud is None, "corners rounded")
    d.shot("04_fillet")

    # --- spline and point editing ---------------------------------------------------
    yield from d.key("S", shift=True)
    for point in ((-5, -4, 0), (-3, -3, 0), (-1, -4, 0)):
        yield from d.click(d.screen(point))
    yield from d.key("RET")
    spline = curves()[-1]
    check(spline.get("bdm_spline") == "through", "Enter finishes a spline")
    select = bpy.context.view_layer.objects
    for obj in select:
        obj.select_set(obj == spline)
    select.active = spline
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.bdm.spline_edit("INVOKE_DEFAULT")
    yield 0.4
    yield from d.drag(d.screen((-3, -3, 0)), d.screen((-3, -5, 0)))
    d.shot("05_spline_edit")
    yield from d.key("RET")
    bpy.context.view_layer.update()
    check(min((spline.matrix_world @ v.co).y for v in spline.data.vertices) < -4.8,
          "a spline point was dragged")

    # --- construction plane from three points, view alignment -------------------------
    yield from d.key("V", shift=True)
    yield from d.key("G", shift=True)
    check(not bpy.context.scene.get("bdm_grid", True), "Shift+G hides the grid")
    yield from d.key("G", shift=True)
    yield 0.5
    d.shot("06_end")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.bdm.exit()
    yield 0.3


main()
