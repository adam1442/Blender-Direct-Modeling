"""Phase 2: kernel operations and the Blender-free interface logic."""

import math

import pytest

from bdm.core import measure, ops, primitives, topology, transform
from bdm.core.errors import InvalidInputError, KernelError
from bdm.core.selection import Ref, Selection
from bdm.interaction import keymap, numeric, pick_math
from bdm.tools import registry
from bdm.ui import layout
from bdm.ui.icons_data import ICONS


def box(size=2.0):
    return primitives.make_box(size, size, size)


def top(shape):
    count = topology.Topology(shape).face_count
    return next(i for i in range(count) if ops.face_frame(shape, i)[1][2] > 0.9)


def vol(shape):
    return pytest.approx(measure.volume(shape), rel=1e-6)


@pytest.mark.parametrize("distance, expected", [(1.0, 12.0), (-0.5, 6.0)])
def test_extrude(distance, expected):
    shape = box()
    result = ops.extrude_faces(shape, [top(shape)], distance)
    assert vol(result) == expected
    assert topology.Topology(result).face_count == 6  # coplanar faces merged


def test_extrude_accepts_flat_bsplines_and_refuses_curved():
    scaled = transform.bake_scale(box(), (2.0, 1.0, 1.0))
    assert vol(ops.extrude_faces(scaled, [top(scaled)], 1.0)) == 24.0
    sphere = primitives.make_sphere(1.0)
    with pytest.raises(InvalidInputError):
        ops.extrude_faces(sphere, [0], 1.0)


@pytest.mark.parametrize("distance", [0.0, -2.0, -5.0, float("nan")])
def test_extrude_bad_distance(distance):
    shape = box()
    with pytest.raises(KernelError):
        ops.extrude_faces(shape, [top(shape)], distance)


def test_offset_face_body_and_cylinder():
    shape = box()
    assert vol(ops.offset_faces(shape, [top(shape)], 1.0)) == 12.0
    assert vol(ops.offset_faces(shape, [], 0.5)) == 27.0
    assert vol(ops.offset_faces(shape, [], -0.5)) == 1.0
    cylinder = primitives.make_cylinder(1.0, 2.0)
    assert vol(ops.offset_faces(cylinder, [0], 0.5)) == math.pi * 1.5**2 * 2
    for bad in (-1.5,):
        with pytest.raises(KernelError):
            ops.offset_faces(shape, [], bad)


def test_chamfer_delete_and_face_edges():
    shape = box()
    chamfered = ops.chamfer_edges(shape, [0], 0.3)
    assert vol(chamfered) == 8 - 0.3 * 0.3 / 2 * 2
    bevel = next(
        i for i in range(7)
        if sum(abs(c) > 0.3 for c in ops.face_frame(chamfered, i)[1]) > 1
    )
    assert vol(ops.delete_faces(chamfered, [bevel])) == 8.0
    with pytest.raises(KernelError):
        ops.delete_faces(shape, [0])
    assert len(ops.face_edges(shape, [0])) == 4
    assert len(ops.face_edges(shape, range(6))) == 12


@pytest.mark.parametrize("name, expected", [
    ("UNION", 8 + 3 * math.pi * 0.25 - 2 * math.pi * 0.25 + math.pi * 0.25),
    ("DIFFERENCE", 8 - math.pi * 0.5),
    ("INTERSECT", math.pi * 0.5),
])
def test_boolean(name, expected):
    result = ops.boolean(name, box(), [primitives.make_cylinder(0.5, 4.0)])
    assert measure.volume(result) == pytest.approx(expected, rel=1e-6)


def test_boolean_refuses_empty_and_missing_tools():
    with pytest.raises(KernelError):
        ops.boolean("DIFFERENCE", box(), [box(5.0)])
    with pytest.raises(InvalidInputError):
        ops.boolean("UNION", box(), [])
    with pytest.raises(InvalidInputError):
        ops.boolean("GLUE", box(), [box()])


def test_selection_toggle_modes_and_stale_refs():
    selection = Selection()
    selection.set_mode("FACE")
    a, b = Ref("x", "face", 0, "h1"), Ref("x", "face", 1, "h1")
    selection.pick(a)
    selection.pick(b, extend=True)
    assert selection.valid({"x": "h1"}) == {"x": [("face", 0), ("face", 1)]}
    assert selection.valid({"x": "h2"}) == {}
    selection.pick(a, extend=True)
    assert selection.refs() == (b,)
    selection.pick(None, extend=True)
    assert selection.refs() == (b,)
    selection.pick(None)
    assert not selection.refs()
    selection.pick(a)
    selection.set_mode("EDGE")
    assert not selection.refs()
    with pytest.raises(ValueError):
        selection.set_mode("LOOP")


def test_numeric_input():
    value = numeric.NumericInput()
    assert not value.type("m") and value.number() is None
    for character in "12,5":
        assert value.type(character)
    assert value.number() == 12.5
    value.type("-")
    assert value.number() == -12.5
    value.type("m")
    value.type("m")
    assert value.length("m") == pytest.approx(-0.0125)
    value.backspace()
    value.backspace()
    assert value.length("cm") == pytest.approx(-0.125)
    assert value.length("mm", scale_length=0.001) == pytest.approx(-12.5)
    assert value.length(None) == -12.5
    assert not value.type("z") and not value.type("")
    assert numeric.default_unit("NONE", "METERS") is None
    assert numeric.default_unit("METRIC", "ADAPTIVE") == "m"
    assert numeric.default_unit("IMPERIAL", "ADAPTIVE") == "ft"
    assert numeric.default_unit("METRIC", "MILLIMETERS") == "mm"


def test_pick_math():
    assert pick_math.point_segment((0, 1), (-1, 0), (1, 0)) == (1.0, 0.5)
    assert pick_math.point_segment((3, 0), (0, 0), (0, 0))[0] == 3.0
    assert pick_math.nearest_points((0, 0), [((5, 0), "a"), ((1, 0), "b"), ((99, 0), "c")], 10) == ["b", "a"]
    found = pick_math.nearest_segments((0, 0), [((-1, 3), (1, 3), "far"), ((-1, 1), (1, 1), "near")], 5)
    assert [payload for _, payload in found] == ["near", "far"]


def test_keymap_table_and_conflicts():
    one = registry.Tool("a", "A", "box", "Solid", "bdm.a", hotkey={"type": "A", "shift": True},
                        alt_hotkey={"type": "DEL"})
    table = keymap.table([one])
    assert table[keymap.chord("A", shift=True)] is one and table[keymap.chord("DEL")] is one
    assert keymap.chord("A") not in table
    assert keymap.label(one.hotkey) == "Shift+A" and keymap.label({"type": "ONE"}) == "1"
    with pytest.raises(ValueError):
        keymap.table([one, registry.Tool("b", "B", "box", "Solid", "bdm.b", hotkey={"type": "DEL"})])


def test_registry_orders_groups_and_hides_empty_ones():
    registry.clear()
    registry.register(registry.Tool("v", "V", "frame", "View", "bdm.v"))
    registry.register(registry.Tool("s", "S", "box", "Solid", "bdm.s"))
    assert list(registry.grouped()) == ["Solid", "View"]
    registry.clear()


def test_icons_are_in_bounds_and_cover_groups():
    for group in ("solid", "modify", "transform", "view", "sketch", "surface", "io"):
        assert group in ICONS
    for strokes, fills in ICONS.values():
        assert strokes
        for shape in (*strokes, *fills):
            assert all(0 <= v <= 24 for point in shape for v in point)


def make(width=1200, height=800, **options):
    items = [layout.Item(f"t{i}", f"Tool {i}", "box", "E", description="Does things") for i in range(8)]
    options.setdefault("groups", [(name, items) for name in ("Solid", "Modify", "Transform", "View")])
    options.setdefault("modes", [layout.Item(f"m{i}", f"Mode {i}", "select_face", str(i)) for i in range(4)])
    return layout.build(width, height, **options)


def inside(widget, width, height):
    return widget.x >= 0 and widget.y >= 0 and widget.x + widget.w <= width + 0.01 \
        and widget.y + widget.h <= height + 0.01


@pytest.mark.parametrize("width, height, scale", [(1920, 1080, 1.0), (1280, 720, 1.5),
                                                  (900, 420, 1.0), (2560, 1440, 2.0)])
def test_layout_stays_on_screen(width, height, scale):
    hud = type("Hud", (), {"title": "Extrude", "fields": (("Distance", "1 m"),),
                           "options": (("a", "A", True), ("b", "B", False), ("c", "C", False))})
    result = make(width, height, scale=scale, flyout="Modify", hud=hud, message="Hi", hint="Press keys")
    for widget in result.widgets:
        assert inside(widget, width, height), widget


def test_layout_hit_test_and_click_through():
    result = make()
    group = result.find("group:Solid")
    assert result.hit(group.x + 1, group.y + 1) == group
    assert result.hit(600, 400) is None  # the middle of the viewport belongs to Blender
    mode = result.find("mode:m2")
    assert result.hit(mode.x + 2, mode.y + 2).tool == "m2"
    assert result.find("exit") and result.find("search")
    assert result.find("tool:t0") is None  # flyout closed


def test_layout_flyout_scrolls_on_small_screens():
    result = make(900, 320, flyout="Solid")
    assert result.find("tool:t0") and not result.find("tool:t7")
    scrolled = make(900, 320, flyout="Solid", flyout_scroll=10_000)
    assert scrolled.find("tool:t7") and not scrolled.find("tool:t0")
    assert 0 < scrolled.flyout_scroll < 10_000  # clamped


def test_layout_rail_scrolls_on_small_screens():
    result = make(900, 250)
    assert result.find("more:down") and not result.find("group:View")
    scrolled = make(900, 250, rail_scroll=10_000)
    assert scrolled.find("group:View") and scrolled.find("more:up")


def test_layout_tooltip_shows_hotkey_and_is_not_clickable():
    result = make(flyout="Solid", hover="tool:t1")
    tip = result.find("tooltip")
    assert "(E)" in tip.label
    assert result.hit(tip.x + 2, tip.y + 2) is None or result.hit(tip.x + 2, tip.y + 2).id != "tooltip"


class Region:
    def __init__(self, kind, x, y, width, height):
        self.type, self.x, self.y, self.width, self.height = kind, x, y, width, height


def test_region_insets_and_navigation_area():
    window = Region("WINDOW", 100, 100, 1000, 600)
    area = type("Area", (), {"regions": [
        window, Region("HEADER", 100, 674, 1000, 26), Region("UI", 880, 100, 220, 574),
        Region("TOOLS", 100, 100, 1, 574), Region("HUD", 110, 110, 100, 100),
    ]})
    insets = layout.region_insets(area, window)
    assert insets == (0, 220, 26, 0)
    assert layout.in_navigation(770, 560, 1000, 600, 1.0, insets)
    assert not layout.in_navigation(400, 300, 1000, 600, 1.0, insets)
