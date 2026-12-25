"""Place primitives and run the Phase 5 tools with simulated mouse and keyboard.

BDM_GUI_TEST=tests/gui/solids.py scripts/test_gui_linux.sh /path/to/blender
"""

import math
import os
import traceback
from pathlib import Path

# Share the Driver of the interaction test without running its scenario.
_source = (Path(__file__).parent / "interaction.py").read_text()
exec(_source[:_source.rindex("\nmain()")], globals())  # noqa: S102
from mathutils import Euler, Vector  # noqa: E402

_CODES = {"0": "ZERO", "1": "ONE", "2": "TWO", "3": "THREE", "4": "FOUR", "5": "FIVE",
          "6": "SIX", "7": "SEVEN", "8": "EIGHT", "9": "NINE", ".": "PERIOD"}


def solids():
    return [o for o in bpy.context.scene.objects
            if o.get("bdm_kind") == "solid" and "bdm_regions" not in o]


def volume(obj):
    return load("core.measure").volume(load("bridge.document").get_shape(obj))


def close(value, expected, tolerance=1e-3):
    return abs(value - expected) <= tolerance * max(1.0, abs(expected))


def scenario():
    addon_utils.enable(MODULE, default_set=True)
    yield 0.5
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    d = Driver()
    ui = d.ui
    window, area, region = d.window, d.area, d.region
    yield from d.move((region.x + 40, region.y + 40))
    yield from d.key("ESC")
    context = dict(window=window, area=area, region=region)
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.enter()

    def view(rotation, distance=16.0):
        d.rv3d.view_perspective = "ORTHO"
        d.rv3d.view_rotation = Euler(rotation).to_quaternion()
        d.rv3d.view_location = (0, 0, 0)
        d.rv3d.view_distance = distance

    def start(operator, **options):
        with bpy.context.temp_override(**context):
            getattr(bpy.ops.bdm, operator)("INVOKE_DEFAULT", **options)

    def clear():
        with bpy.context.temp_override(**context):
            for obj in list(bpy.data.objects):
                bpy.data.objects.remove(obj)
            bpy.ops.ed.undo_push(message="clear")
        ui.selection.clear()

    def type_text(text):
        for character in text:
            yield from d.key(_CODES[character], unicode=character)

    view((0, 0, 0))
    yield 1.0

    # --- box: two clicks and a typed height, snapped to the grid -------------------
    start("add_box")
    yield 0.3
    check(ui.hud is not None and ui.hud.title == "Box", "the box tool starts")
    yield from d.key("TAB", shift=True)  # snapping on
    snapping = ui.snap.enabled
    if not snapping:
        yield from d.key("TAB", shift=True)
    yield from d.click(d.screen((-2.02, -1.01, 0)))
    yield from d.click(d.screen((1.01, 0.99, 0)))
    d.shot("box_base")
    yield from type_text("2")
    yield from d.key("RET")
    check(ui.hud is None and len(solids()) == 1, "typed height + Enter places the box")
    box = solids()[0]
    check(close(volume(box), 12.0, 0.05), f"3 x 2 x 2 from the clicks ({volume(box):.3f})")
    check(abs(box.location.z - 1.0) < 1e-3, "it stands on the construction plane")

    with bpy.context.temp_override(**context):
        bpy.ops.ed.undo()
    yield 0.5
    check(not solids(), "one undo removes the box")

    # --- cylinder: Esc cancels; click, typed radius, typed height ------------------
    start("add_cylinder")
    yield 0.3
    yield from d.click(d.screen((0, 0, 0)))
    yield from d.key("ESC")
    check(ui.hud is None and not solids(), "Esc leaves no body behind")
    start("add_cylinder")
    yield 0.3
    yield from d.click(d.screen((0, 0, 0)))
    yield from type_text("1.5")
    yield from d.key("RET")
    yield from type_text("2")
    yield from d.key("RET")
    check(len(solids()) == 1 and close(volume(solids()[0]), math.pi * 4.5),
          "cylinder with typed radius and height")

    # --- box height by mouse in a tilted view --------------------------------------
    clear()
    view((1.1, 0.0, 0.7))
    yield 0.6
    start("add_box")
    yield 0.3
    yield from d.click(d.screen((-1, -1, 0)))
    yield from d.click(d.screen((1, 1, 0)))
    yield from d.click(d.screen((1, 1, 2)))
    box = solids()[0]
    check(close(volume(box), 8.0, 0.08), f"height follows the mouse ({volume(box):.3f})")

    # --- extrude: symmetric key, Tab to draft, live preview ------------------------
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.add_box(width=2, depth=2, height=2)
        bpy.ops.ed.undo_push(message="box")
    view((0, 0, 0))
    yield from d.key("THREE", unicode="3")
    yield from d.click(d.screen((0, 0, 1)))
    yield from d.key("E", unicode="e")
    check(ui.hud.title == "Extrude", "E starts extrude")
    for label in ("Symmetric", "Two sides", "One side"):
        yield from d.key("S", unicode="s")
        check(any(text == label for _, text, _ in ui.hud.options), f"S switches to {label}")
    yield from type_text("1")
    yield from d.key("TAB")
    check(any(label == "Draft" for label, _ in ui.hud.fields), "Tab moves to the draft angle")
    yield from type_text("45")
    d.shot("extrude_draft")
    yield from d.key("RET")
    box = solids()[0]
    check(len(solids()) == 1 and close(volume(box), 8 + 28 / 3),
          f"drafted extrude, previews leave nothing behind ({volume(box):.3f})")

    # --- extrude up to a body picked by click, with every snap kind switched off ----
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.add_box(width=2, depth=2, height=2)
        bpy.context.scene.cursor.location = (0, 0, 4)
        bpy.ops.bdm.add_box(width=6, depth=6, height=1)
        bpy.context.scene.cursor.location = (0, 0, 0)
    source, plate = sorted(solids(), key=lambda o: o.location.z)
    view((math.pi / 2, 0.0, 0.0))  # front view
    d.rv3d.view_location = (0, 0, 2)
    yield 0.6
    yield from d.key("Z", alt=True)
    from_top = load("interaction.picking")
    ui.selection.pick(load("core.selection").Ref(
        from_top.body_id(source), "face", next(
            i for i in range(6) if load("core.ops").face_frame(
                load("bridge.document").get_shape(source), i)[1][2] > 0.9),
        from_top.stamp(source)))
    yield from d.key("Z", alt=True)
    yield from d.key("E", unicode="e")
    yield from d.key("T", unicode="t")
    yield from d.click(d.screen((2.5, 0, 4)))
    check(any(label == "Up to" for label, _ in ui.hud.fields), "T then a click picks the body")
    yield from d.key("RET")
    check(close(volume(source), 18.0), f"extruded up to the plate ({volume(source):.3f})")

    # --- a sidebar button places the primitive at the cursor -------------------------
    clear()
    view((0, 0, 0))
    yield 0.3
    sidebar = next(r for r in area.regions if r.type == "UI")
    with bpy.context.temp_override(window=window, area=area, region=sidebar):
        bpy.ops.bdm.add_box("INVOKE_DEFAULT")
    check(len(solids()) == 1 and ui.hud is None, "sidebar Box places at once")

    # --- push/pull ------------------------------------------------------------------
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.add_box(width=2, depth=2, height=2)
    yield from d.click(d.screen((0, 0, 1)))
    yield from d.key("P", unicode="p")
    yield from type_text("1")
    yield from d.key("RET")
    check(close(volume(solids()[0]), 12.0), "P, typed distance: pulled")

    # --- push/pull a sketch region into the box cuts it ----------------------------
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.add_box(width=4, depth=4, height=2)
    yield from d.click(d.screen((0, 0, 1)))
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.plane(action="FACE")
        bpy.ops.bdm.sketch(shape="RECT_CENTER", points="0,0;0.5,0.5")
    yield 0.5
    yield from d.key("THREE", unicode="3")
    yield from d.click(d.screen((0.2, 0.1, 1)))
    yield from d.key("P", unicode="p")
    yield from type_text("1")
    yield from d.key("ESC")
    check(close(volume(solids()[0]), 32.0), "Esc restores the geometry")
    yield from d.click(d.screen((0.2, 0.1, 1)))
    yield from d.key("P", unicode="p")
    yield from d.key("MINUS", unicode="-")
    yield from type_text("1")
    d.shot("region_cut")
    yield from d.key("RET")
    check(len(solids()) == 1 and close(volume(solids()[0]), 31.0),
          f"the region pushed in cuts ({volume(solids()[0]):.3f}) {ui.message}")
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.plane(action="XY")

    # --- boolean: failure reason, F fuzzy retry -------------------------------------
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.add_box(width=2, depth=2, height=2)
        bpy.context.scene.cursor.location = (2.00005, 0, 0)
        bpy.ops.bdm.add_box(width=2, depth=2, height=2)
        bpy.context.scene.cursor.location = (0, 0, 0)
    first, second = sorted(solids(), key=lambda o: o.location.x)
    for obj in (first, second):
        obj.select_set(True)
    bpy.context.view_layer.objects.active = first
    start("boolean", operation="UNION")
    yield 0.6
    check("Fuzzy value" in " ".join(label for label, _ in ui.hud.fields),
          f"the problem and the retry are shown {ui.hud.fields}")
    yield 1.5
    area.tag_redraw()  # Xvfb presents one frame late
    yield 1.5
    d.shot("boolean_problem")
    yield from d.key("F", unicode="f")
    check(not any(label == "Problem" for label, _ in ui.hud.fields), "F applies the fuzzy value")
    yield from d.key("RET")
    check(len(solids()) == 1 and close(volume(solids()[0]), 16.0), "fuzzy union")

    # --- cut with the XZ plane, offset typed ------------------------------------------
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.add_box(width=2, depth=2, height=2)
    yield 0.3
    yield from d.key("K", unicode="k")
    yield 0.6
    check(ui.hud is not None and ui.hud.title == "Cut", "K starts cut")
    yield from d.key("B", unicode="b")
    check(("ABOVE", "Keep above", True) in ui.hud.options, "B cycles the kept side")
    yield from d.key("B", unicode="b")
    yield from d.key("B", unicode="b")
    d.shot("cut_preview")
    check(len(bpy.context.scene.objects) == 2, "the preview shows the second piece")
    yield from type_text("0.5")
    yield from d.key("RET")
    check(sorted(round(volume(o), 3) for o in solids()) == [2.0, 6.0],
          f"cut at the typed offset {[volume(o) for o in solids()]}")
    check(len(bpy.context.scene.objects) == 2, "no preview body remains")

    # --- revolve a region, typed angle ----------------------------------------------
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.sketch(shape="RECT_CORNER", points="1,-0.5;2,0.5")
    yield 0.5
    yield from d.click(d.screen((1.5, 0, 0)))
    yield from d.key("V", unicode="v")
    check(ui.hud is not None and ui.hud.title == "Revolve", "V starts revolve")
    yield 0.5
    d.shot("revolve_preview")
    yield from type_text("90")
    yield from d.key("RET")
    check(len(solids()) == 1 and close(volume(solids()[0]), 0.75 * math.pi),
          f"quarter ring {[volume(o) for o in solids()]} {ui.message}")

    # --- revolve about an edge picked by click ---------------------------------------
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.sketch(shape="RECT_CORNER", points="1,-0.5;2,0.5")
    yield 0.5
    yield from d.click(d.screen((1.5, 0, 0)))
    yield from d.key("V", unicode="v")
    yield from d.key("E", unicode="e")
    yield from d.click(d.screen((1, 0.2, 0)))
    check(("Axis", "Picked") in ui.hud.fields, f"E picks an edge as the axis {ui.hud.fields}")
    yield from d.key("RET")
    check(len(solids()) == 1 and close(volume(solids()[0]), math.pi),
          f"solid of revolution about that edge {[volume(o) for o in solids()]}")

    # --- a primitive placed on the side face of a body follows that face -------------
    clear()
    with bpy.context.temp_override(**context):
        bpy.ops.bdm.add_box(width=4, depth=4, height=4)
    view((math.pi / 2, 0.0, 0.0))  # looking at the -Y face
    yield 0.6
    start("add_cylinder")
    yield 0.3
    yield from d.click(d.screen((0, -2, 0)))
    yield from type_text("0.5")
    yield from d.key("RET")
    yield from type_text("1")
    yield from d.key("RET")
    added = [o for o in solids() if close(volume(o), math.pi * 0.25)]
    check(len(added) == 1, "cylinder placed on the face")
    bpy.context.view_layer.update()
    axis = added[0].matrix_world.to_3x3() @ Vector((0, 0, 1))
    check(abs(axis.y + 1) < 1e-3 and abs(added[0].location.y + 2.5) < 1e-3,
          f"it stands out of the face {tuple(axis)} {tuple(added[0].location)}")
    view((0, 0, 0))
    yield 0.3

    # --- slice and imprint by keys ---------------------------------------------------
    for operator, check_ in (("slice", lambda: len(solids()) == 2),
                             ("imprint", lambda: "done" in ui.message)):
        clear()
        with bpy.context.temp_override(**context):
            bpy.ops.bdm.add_box(width=2, depth=2, height=2)
            bpy.context.scene.cursor.location = (1, 0, 0)
            bpy.ops.bdm.add_box(width=2, depth=2, height=2)
            bpy.context.scene.cursor.location = (0, 0, 0)
        first, second = sorted(solids(), key=lambda o: o.location.x)
        for obj in (first, second):
            obj.select_set(True)
        bpy.context.view_layer.objects.active = first
        yield 0.3
        if operator == "slice":
            yield from d.key("K", shift=True)
        else:
            yield from d.key("I", unicode="i")
        yield 0.6
        check(ui.hud is not None and ui.hud.title.lower() == operator, f"hotkey starts {operator}")
        yield from d.key("RET")
        check(ui.hud is None and check_(), f"{operator} confirmed: {ui.message}")

    with bpy.context.temp_override(**context):
        bpy.ops.bdm.exit()
    yield 0.3


main()
