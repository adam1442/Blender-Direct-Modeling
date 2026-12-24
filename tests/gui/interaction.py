"""Drive the modal tools with simulated input in a real window.

Run with scripts/test_gui_linux.sh. Each ``yield`` lets Blender process events
and redraw before the next step.
"""

import importlib
import os
import subprocess
import traceback

import addon_utils
import bpy
from bpy_extras import view3d_utils
from mathutils import Euler, Vector

MODULE = "bl_ext.user_default.blender_direct_modeling"
SHOTS = os.environ.get("BDM_SHOTS", "")
WAIT = 0.12


def load(name):
    return importlib.import_module(f"{MODULE}.{name}")


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("OK:", message, flush=True)


class Driver:
    def __init__(self):
        self.window = bpy.context.window_manager.windows[0]
        self.area = next(a for a in self.window.screen.areas if a.type == "VIEW_3D")
        self.region = next(r for r in self.area.regions if r.type == "WINDOW")
        self.rv3d = self.area.spaces.active.region_3d
        self.mouse = (self.region.x + 300, self.region.y + 200)
        self.ui = load("interaction.state").ui

    def event(self, kind, value="PRESS", **options):
        self.window.event_simulate(type=kind, value=value, x=int(self.mouse[0]),
                                   y=int(self.mouse[1]), **options)

    def screen(self, point):
        xy = view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, Vector(point))
        return (self.region.x + xy.x, self.region.y + xy.y)

    def move(self, position, **options):
        self.mouse = position
        self.event("MOUSEMOVE", "NOTHING", **options)
        yield WAIT

    def key(self, kind, unicode=None, **mods):
        if unicode:
            self.event(kind, unicode=unicode, **mods)
        else:
            self.event(kind, **mods)
        self.event(kind, "RELEASE", **mods)
        yield WAIT

    def type(self, text):
        names = {"0": "ZERO", "1": "ONE", "2": "TWO", "3": "THREE", "4": "FOUR", "5": "FIVE",
                 "6": "SIX", "7": "SEVEN", "8": "EIGHT", "9": "NINE", ".": "PERIOD",
                 "*": "EIGHT", "+": "EQUAL", "-": "MINUS", "/": "SLASH", "m": "M"}
        for character in text:
            yield from self.key(names[character], unicode=character)

    def click(self, position, **mods):
        yield from self.move(position)
        self.event("LEFTMOUSE", **mods)
        yield WAIT
        self.event("LEFTMOUSE", "RELEASE", **mods)
        yield 0.5  # longer than the double-click time

    def double_click(self, position):
        yield from self.move(position)
        # Queued together: software rendering is too slow to space them out.
        for value in ("PRESS", "RELEASE", "PRESS", "RELEASE"):
            self.event("LEFTMOUSE", value)
        yield 0.8

    def drag(self, start, end, steps=4, release=True, **mods):
        yield from self.move(start, **mods)
        self.event("LEFTMOUSE", **mods)
        yield WAIT
        for i in range(1, steps + 1):
            yield from self.move(tuple(a + (b - a) * i / steps for a, b in zip(start, end)), **mods)
        if release:
            self.event("LEFTMOUSE", "RELEASE", **mods)
            yield 0.5

    def shot(self, name):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            subprocess.run(["import", "-window", "root", os.path.join(SHOTS, name + ".png")],
                           check=False)

    @property
    def running(self):
        return self.ui.hud.title if self.ui.hud else None

    def handle_point(self, handle_id, along=0.7):
        """Window position on a gizmo handle of the running tool."""
        handle = next(h for h in self.ui.gizmo if h.id == handle_id)
        if handle.kind == "ring":
            line = handle.lines[0]
            for point in line[3::5]:  # a part of the ring away from other handles
                local = self.screen(point)
                probe = load("interaction.gizmo_math").hit(
                    self.ui.gizmo, lambda p: self.screen(p), local)
                if probe is not None and probe.id == handle_id:
                    return local
        a, b = handle.lines[0][0], handle.lines[0][-1]
        return self.screen([x + (y - x) * along for x, y in zip(a, b)])


def refs(driver):
    return driver.ui.selection.refs()


def near(a, b, tolerance=1e-3):
    return all(abs(x - y) <= tolerance for x, y in zip(a, b))


def scenario():
    bpy.ops.wm.read_homefile(use_empty=True)
    yield 0.5
    if MODULE not in bpy.context.preferences.addons:
        addon_utils.enable(MODULE, default_set=True)
    yield 0.5
    driver = Driver()
    ui = driver.ui
    window, area, region = driver.window, driver.area, driver.region
    with bpy.context.temp_override(window=window, area=area, region=region):
        for location in ((-1.6, 0, 0), (1.6, 0, 0)):
            bpy.context.scene.cursor.location = location
            bpy.ops.bdm.add_box(width=1.6, depth=1.6, height=1.6)
        bpy.context.scene.cursor.location = (0, 0, 0)
        bpy.ops.bdm.enter()
    first, second = sorted((o for o in bpy.context.scene.objects), key=lambda o: o.location.x)
    driver.rv3d.view_rotation = Euler((1.0, 0.0, 0.6)).to_quaternion()
    driver.rv3d.view_location = (0, 0, 0)
    driver.rv3d.view_distance = 11.0
    yield 1.0
    region = driver.region = next(r for r in area.regions if r.type == "WINDOW")
    top = driver.screen((-1.6, 0, 0.8))

    # --- picking -----------------------------------------------------------
    yield from driver.key("THREE", unicode="3")
    check(ui.selection.mode == "FACE", "3 switches to face mode")
    yield from driver.move(top)
    yield from driver.move((top[0] + 2, top[1]))
    check(ui.preselect is not None and ui.preselect[1] == "FACE", "hover pre-highlights a face")
    driver.shot("01_hover")
    yield from driver.click(top)
    check(len(refs(driver)) == 1, "click selects one face")
    yield from driver.click(driver.screen((1.6, 0, 0.8)), shift=True)
    check(len(refs(driver)) == 2, "shift+click adds")
    yield from driver.click(driver.screen((1.6, 0, 0.8)), shift=True)
    check(len(refs(driver)) == 1, "shift+click again removes")

    low = (region.x + 130, region.y + 60)
    high = (region.x + region.width - 120, region.y + region.height - 90)
    yield from driver.drag(low, high)
    check(len(refs(driver)) == 6, f"box selects the visible faces ({len(refs(driver))})")
    yield from driver.key("Z", alt=True)
    check(ui.through, "Alt+Z toggles select-through")
    yield from driver.drag(low, high)
    check(len(refs(driver)) == 12, f"box through selects all faces ({len(refs(driver))})")
    yield from driver.key("Z", alt=True)

    # Crossing (right to left) versus window, in body mode.
    yield from driver.key("FOUR", unicode="4")
    a, b = driver.screen((-1.6, 0, 0)), driver.screen((1.6, 0, 0))
    yield from driver.drag((a[0] - 150, a[1] + 150), (a[0] + 10, a[1] - 150))
    check(not bpy.context.selected_objects, "window box ignores a partly covered body")
    yield from driver.drag((a[0] + 10, a[1] + 150), (a[0] - 150, a[1] - 150))
    check(list(bpy.context.selected_objects) == [first], "crossing box takes it")

    # Ctrl+drag lasso around the second body.
    corners = [(b[0] - 140, b[1] - 130), (b[0] + 140, b[1] - 130), (b[0] + 140, b[1] + 130),
               (b[0] - 140, b[1] + 130)]
    yield from driver.move(corners[0])
    driver.event("LEFTMOUSE", ctrl=True)
    yield WAIT
    for point in corners[1:]:
        yield from driver.move(point, ctrl=True)
    driver.shot("02_lasso")
    driver.event("LEFTMOUSE", "RELEASE", ctrl=True)
    yield 0.5
    check(list(bpy.context.selected_objects) == [second], "lasso selects the body inside")

    yield from driver.key("TWO", unicode="2")
    edge = driver.screen((-1.6, -0.8, 0.8))
    yield from driver.click(edge)
    check(len(refs(driver)) == 1, "click selects one edge")
    yield from driver.double_click(edge)
    check(len(refs(driver)) == 4, f"double-click selects the edge loop ({len(refs(driver))})")
    driver.shot("03_loop")
    yield from driver.key("A", alt=True)
    check(not refs(driver), "Alt+A clears")

    # --- move gizmo ----------------------------------------------------------
    yield from driver.key("FOUR", unicode="4")
    yield from driver.click(driver.screen((-1.6, 0, 0)))
    check(list(bpy.context.selected_objects) == [first], "click selects a body")
    yield from driver.key("G")
    check(driver.running == "Move" and ui.gizmo, "G shows the move gizmo")
    yield from driver.move(driver.screen((0, 2, 0)))
    check(near(first.location, (-1.6, 0, 0)), "nothing moves before a handle or axis")
    start = driver.handle_point("Z")
    yield from driver.drag(start, (start[0] + 30, start[1] + 90))
    check(first.location.z > 0.2 and near(first.location.xy, (-1.6, 0)),
          f"dragging the Z arrow moves along Z only ({first.location.z:.2f})")
    driver.shot("04_move")
    yield from driver.type("2*250mm")
    yield 0.3
    check(near(first.location, (-1.6, 0, 0.5)), f"typed expression replaces the drag {tuple(first.location)}")
    yield from driver.key("RET")
    check(driver.running is None and near(first.location, (-1.6, 0, 0.5)), "Enter confirms")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.ed.undo()
    yield 0.5
    first, second = sorted((o for o in bpy.context.scene.objects), key=lambda o: o.location.x)
    check(near(first.location, (-1.6, 0, 0)), "one undo step reverts the move")

    # Shift precision and plane handle.
    yield from driver.click(driver.screen((-1.6, 0, 0)))
    yield from driver.key("G")
    start = driver.handle_point("PZ", along=0.0)
    handle = next(h for h in ui.gizmo if h.id == "PZ")
    start = driver.screen([sum(p[i] for p in handle.fill) / 4 for i in range(3)])
    end = (start[0] + 80, start[1] + 20)
    yield from driver.drag(start, end)
    coarse = first.location.copy()
    check(abs(coarse.z) < 1e-4 and (coarse - Vector((-1.6, 0, 0))).length > 0.2,
          "plane handle keeps Z")
    yield from driver.key("ESC")
    check(near(first.location, (-1.6, 0, 0)), "Esc restores")
    yield from driver.key("G")
    handle = next(h for h in ui.gizmo if h.id == "PZ")
    start = driver.screen([sum(p[i] for p in handle.fill) / 4 for i in range(3)])
    yield from driver.drag(start, (start[0] + 80, start[1] + 20), shift=True)
    fine = (first.location - Vector((-1.6, 0, 0))).length
    check(fine < 0.3 * (coarse - Vector((-1.6, 0, 0))).length, "Shift drags precisely")
    yield from driver.key("ESC")

    # --- snapping: base point to another body's corner -------------------------
    yield from driver.key("G")
    yield from driver.key("P")
    corner = driver.screen((-0.8, -0.8, 0.8))
    yield from driver.move((corner[0] + 4, corner[1] - 3))
    check(ui.indicator is not None and ui.indicator[0] == "endpoint", "endpoint indicator")
    yield from driver.click((corner[0] + 4, corner[1] - 3))
    check(driver.running == "Move", "picking the base point keeps the tool running")
    yield from driver.key("G")
    target = driver.screen((0.8, -0.8, 0.8))
    yield from driver.move((target[0] - 4, target[1] + 3))
    yield 1.5  # let the throttled preview and the indicator draw
    driver.shot("05_snap")
    check(ui.indicator is not None and ui.indicator[0] == "endpoint", "target indicator")
    yield from driver.key("RET")
    check(near(first.location, (0.0, 0, 0)), f"corner snapped onto corner {tuple(first.location)}")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.ed.undo()
    yield 0.5
    first, second = sorted((o for o in bpy.context.scene.objects), key=lambda o: o.location.x)

    # A base point picked after a drag must not count the drag twice.
    yield from driver.click(driver.screen((-1.6, 0, 0)))
    yield from driver.key("G")
    yield from driver.key("Z")
    yield from driver.type("1")
    yield 0.3
    yield from driver.key("P")
    yield from driver.click(driver.screen((-0.8, -0.8, 1.8)))
    yield from driver.key("G")
    yield from driver.move(driver.screen((0.8, -0.8, 0.8)))
    yield from driver.key("RET")
    check(near(first.location, (0.0, 0, 0.0)), f"base point after a drag {tuple(first.location)}")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.ed.undo()
    yield 0.5
    first, second = sorted((o for o in bpy.context.scene.objects), key=lambda o: o.location.x)

    # An unusable value never applies anything.
    yield from driver.click(driver.screen((-1.6, 0, 0)))
    yield from driver.key("G")
    yield from driver.type("1/0")
    yield from driver.key("RET")
    check(driver.running == "Move" and ui.error,
          "Enter on an invalid expression keeps the tool running and says why")
    yield from driver.key("ESC")
    check(near(first.location, (-1.6, 0, 0)), "Esc then restores the preview")

    # Midpoint and on-face targets.
    yield from driver.click(driver.screen((-1.6, 0, 0)))
    yield from driver.key("G")
    yield from driver.key("P")
    yield from driver.move(driver.screen((1.6, -0.8, 0.8)))
    check(ui.indicator and ui.indicator[0] == "midpoint", f"midpoint indicator {ui.indicator}")
    yield from driver.move(driver.screen((1.95, -0.3, 0.8)))
    check(ui.indicator and ui.indicator[0] == "face", f"on-face indicator {ui.indicator}")
    yield from driver.move(driver.screen((1.2, -0.8, 0.8)))
    check(ui.indicator and ui.indicator[0] == "edge", f"on-edge indicator {ui.indicator}")
    yield from driver.move(driver.screen((0.0, -2.0, 0.0)))
    check(ui.indicator and ui.indicator[0] == "grid", f"grid indicator {ui.indicator}")
    yield from driver.key("ESC")
    yield from driver.key("ESC")
    check(driver.running is None, "Esc leaves picking, then the tool")

    # --- rotate and scale ----------------------------------------------------
    yield from driver.click(driver.screen((-1.6, 0, 0)))
    yield from driver.key("R")
    start = driver.handle_point("RZ")
    yield from driver.drag(start, (start[0] + 40, start[1] + 40))
    check(abs(first.rotation_euler.z) > 0.05 and abs(first.rotation_euler.x) < 1e-4,
          "ring drag rotates about Z")
    driver.shot("06_rotate")
    yield from driver.type("45")
    yield 0.3
    check(abs(abs(first.rotation_euler.z) - 0.7854) < 1e-3, "typed angle")
    yield from driver.key("ESC")
    check(abs(first.rotation_euler.z) < 1e-5, "rotate cancelled")

    volume = load("core.measure").volume
    shape = load("bridge.document").get_shape
    yield from driver.key("S")
    start = driver.handle_point("X", along=0.9)
    yield from driver.drag(start, (start[0] + 60, start[1]))
    driver.shot("07_scale")
    yield from driver.type("2")
    yield 0.3
    yield from driver.key("RET")
    check(abs(volume(shape(first)) - 2 * 1.6 ** 3) < 1e-3 and near(first.scale, (1, 1, 1)),
          "axis scale is baked about the pivot")
    check(near(first.location, (-1.6, 0, 0)), "pivot stayed")

    yield from driver.key("S")
    check(("Axis", "uniform") in ui.hud.fields, "the axis lock is not remembered")
    yield from driver.key("ESC")
    yield from driver.key("G")
    yield from driver.type("2")
    yield from driver.key("Z")
    yield from driver.key("RET")
    check(near(first.location, (-1.6, 0, 2)), f"G 2 Z moves 2 along Z {tuple(first.location)}")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.ed.undo()
    yield 0.5
    first, second = sorted((o for o in bpy.context.scene.objects), key=lambda o: o.location.x)
    yield from driver.click(driver.screen((-1.6, 0, 0)))

    # --- duplicate and align ---------------------------------------------------
    yield from driver.key("D", shift=True)
    check(len(bpy.context.scene.objects) == 3, "Shift+D makes a copy")
    yield from driver.key("ESC")
    check(len(bpy.context.scene.objects) == 2 and list(bpy.context.selected_objects) == [first],
          "Esc removes the copy")
    yield from driver.key("D", shift=True)
    yield from driver.key("Y")
    yield from driver.type("3")
    yield 0.3
    yield from driver.key("RET")
    check(len(bpy.context.scene.objects) == 3, "duplicate confirmed")
    copy = bpy.context.view_layer.objects.active
    check(near(copy.location, (-1.6, 3, 0))
          and copy["bdm_body_id"] != first["bdm_body_id"] and copy.data != first.data,
          "independent copy at the typed offset")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.ed.undo()
        yield 0.5
        check(len(bpy.context.scene.objects) == 2, "one undo removes the duplicate")
        bpy.ops.ed.redo()
    yield 0.5
    check(len(bpy.context.scene.objects) == 3, "redo brings it back")
    first, second = sorted((o for o in bpy.context.scene.objects if o.location.y < 1),
                           key=lambda o: o.location.x)
    copy = next(o for o in bpy.context.scene.objects if o.location.y > 1)
    yield from driver.click(driver.screen((-1.6, 3, 0)))
    yield from driver.click(driver.screen((1.6, 0, 0)), shift=True)
    yield from driver.key("L", alt=True)
    check(driver.running == "Align", "Alt+L starts align")
    yield 0.3
    check(abs(copy.location.x - 1.6) < 1e-3, "align previews on X to the active body")
    driver.shot("08_align")
    yield from driver.key("RET")
    check(abs(copy.location.x - 1.6) < 1e-3, "align confirmed")

    # --- a follow-the-mouse tool: typed value, unit, then confirm by click -------
    yield from driver.key("THREE", unicode="3")
    yield from driver.click(driver.screen((1.6, 0, 0.8)))
    count = len(refs(driver))
    before = volume(shape(second))
    yield from driver.key("E")
    check(count == 1 and driver.running == "Extrude" and ui.gizmo, "E shows the arrow")
    yield from driver.move(driver.screen((1.6, 0, 2.0)))
    yield 0.3
    driver.shot("08b_extrude")
    yield from driver.click(driver.screen((1.6, 0, 2.0)))
    check(driver.running is None and volume(shape(second)) > before + 1.0,
          "a click on the arrow confirms the extrude")
    yield from driver.key("TWO", unicode="2")
    yield from driver.click(driver.screen((0.8, -0.8, 0.0)))
    check(len(refs(driver)) == 1, "picked a vertical edge")
    yield from driver.key("B")
    yield from driver.key("C", unicode="c")
    yield from driver.type("0.2")
    check(any(o[2] and "Chamfer" in o[1] for o in ui.hud.options),
          "C switches to chamfer")
    yield from driver.key("RET")
    check(driver.running is None, "chamfer confirmed")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.ed.undo()
    yield 0.5
    yield from driver.key("FOUR", unicode="4")

    # --- mode buttons and cleanup ----------------------------------------------
    yield from driver.key("TAB", shift=True)
    check(not ui.snap.enabled, "Shift+Tab toggles snapping")
    yield from driver.key("A")
    check(len(bpy.context.selected_objects) == 3, "A selects all")
    driver.shot("09_end")
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.bdm.exit()
    yield 0.3


def main():
    steps = scenario()

    def tick():
        try:
            return next(steps)
        except StopIteration:
            print("GUI TEST PASSED", flush=True)
        except BaseException:
            traceback.print_exc()
            print("GUI TEST FAILED", flush=True)
            driver = Driver()
            driver.shot("failure")
        os._exit(0)

    bpy.app.timers.register(tick, first_interval=1.0, persistent=True)


main()
