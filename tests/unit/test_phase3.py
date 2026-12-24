import math

import pytest

from bdm.core import chains, expression, measure, ops, primitives, snap_points, transform
from bdm.core.selection import Ref, Selection
from bdm.core.topology import Topology
from bdm.interaction import gizmo_math, numeric, pick_math, snap_math, tool_state


@pytest.mark.parametrize("text, kind, unit, expected", [
    ("2*3+1", "LENGTH", "m", 7.0),
    ("10mm+1cm", "LENGTH", "m", 0.02),
    ("2*10mm", "LENGTH", "m", 0.02),
    ("10mm+5", "LENGTH", "mm", 0.015),
    ("1in", "LENGTH", "m", 0.0254),
    ("(1+2)*2m/4", "LENGTH", "mm", 1.5),
    ("-2^2", "FACTOR", None, -4.0),
    ("sqrt(9)/2", "FACTOR", None, 1.5),
    ("90/2", "ANGLE", None, math.pi / 4),
    ("pi rad", "ANGLE", None, math.pi),
    ("1,5", "LENGTH", None, 1.5),
])
def test_expressions(text, kind, unit, expected):
    assert expression.evaluate(text, kind, unit) == pytest.approx(expected)


@pytest.mark.parametrize("text", ["", "1+", "(2", "1/0", "2m*2m", "abc", "__import__", "9^999",
                                  "1 2", "10mm"])
def test_bad_expressions_give_none(text):
    assert expression.evaluate(text, "FACTOR") is None


def test_expression_respects_scene_unit_scale():
    assert expression.evaluate("1m", "LENGTH", "m", 0.001) == pytest.approx(1000.0)
    assert expression.evaluate("5", "LENGTH", "mm", 0.001) == pytest.approx(5.0)


def test_typed_buffer_accepts_expressions_but_not_axis_keys():
    value = numeric.NumericInput()
    assert not value.type("*") and not value.type("g")
    for character in "(2+3)*2mm":
        assert value.type(character), character
    assert not value.type("x") and not value.type("z")
    assert value.length("m") == pytest.approx(0.01)


def test_snap_points_and_intersections():
    kinds = [k for k, _ in snap_points.points(primitives.make_box(2, 2, 2))]
    assert (kinds.count("endpoint"), kinds.count("midpoint"), kinds.count("center")) == (8, 12, 6)
    cylinder = snap_points.points(primitives.make_cylinder(1, 2))
    assert ("center", (0.0, 0.0, 1.0)) in cylinder
    a = primitives.make_polyline([(-1, 0, 0), (1, 0, 0)])
    b = primitives.make_polyline([(0.5, -1, 0), (0.5, 1, 0)])
    assert snap_points.intersections(a, b) == [(0.5, 0.0, 0.0)]
    assert snap_points.intersections(primitives.make_box(1, 1, 1)) == []
    bow = primitives.make_polyline([(0, 0, 0), (2, 2, 0), (2, 0, 0), (0, 2, 0)])
    assert snap_points.intersections(bow) == [pytest.approx((1.0, 1.0, 0.0))]


def test_closest_point_is_exact():
    box = primitives.make_box(2, 2, 2)
    assert snap_points.closest_point(box, "face", 0, (-5, 0.2, 0.3)) == pytest.approx((-1, 0.2, 0.3))
    circle = primitives.make_circle(2.0)
    assert snap_points.closest_point(circle, "edge", 0, (5, 0, 0)) == pytest.approx((2, 0, 0))


def test_chains():
    box = primitives.make_box(2, 2, 2)
    assert chains.tangent_edges(box, 0) == [0]
    assert len(chains.chain_or_loop(box, 0)) == 4
    assert chains.tangent_faces(box, 0) == [0]
    rounded = ops.fillet_edges(box, [0], 0.3)
    sizes = [len(chains.tangent_faces(rounded, i)) for i in range(Topology(rounded).face_count)]
    assert sorted(set(sizes)) == [1, 3]  # the fillet joins its two neighbours
    assert max(len(chains.tangent_edges(rounded, i))
               for i in range(Topology(rounded).edge_count)) == 3


def test_curves_scale_and_bound_exactly():
    circle = primitives.make_circle(1.0)
    stretched = transform.apply_affine(circle, ((2, 0, 0), (0, 1, 0), (0, 0, 1)), (1, 0, 0))
    low, high = measure.bounds(stretched)
    assert low == pytest.approx((-1, -1, 0), abs=1e-5) and high == pytest.approx((3, 1, 0), abs=1e-5)


def test_region_selection_window_and_crossing():
    box = pick_math.rectangle((10, 10), (0, 0))
    line = [(5, 5), (20, 5)]
    assert not pick_math.in_region(box, line, [(0, 1)])
    assert pick_math.in_region(box, line, [(0, 1)], crossing=True)
    assert pick_math.in_region(box, [(-5, 5), (20, 5)], [(0, 1)], crossing=True)
    big = [(-50, -50), (50, -50), (0, 60)]
    assert pick_math.in_region(box, big, triangles=[(0, 1, 2)], crossing=True)
    assert not pick_math.in_region(box, [(30, 30), (40, 30)], [(0, 1)], crossing=True)


def test_snap_priority_grid_and_toggles():
    candidates = [("midpoint", (1, 0), "m"), ("endpoint", (6, 0), "e"), ("endpoint", (99, 0), "far")]
    assert snap_math.best(candidates, (0, 0)) == ("endpoint", "e")
    assert snap_math.best(candidates, (500, 0)) is None
    assert snap_math.grid_step(0.01) == pytest.approx(0.2)
    assert snap_math.grid_step(0.001) == pytest.approx(0.02)
    assert snap_math.grid_step(0.1, 10) == pytest.approx(1.0)
    settings = snap_math.Settings()
    assert settings.active() and not settings.active(invert=True)
    settings.toggle("grid")
    assert "grid" not in settings.active()
    settings.enabled = False
    assert not settings.active() and settings.active(invert=True)


def _flat(point):  # orthographic top view, 100 px per unit
    return (point[0] * 100, point[1] * 100)


AXES = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def test_gizmo_hit_testing():
    move = gizmo_math.move_handles((0, 0, 0), AXES, 1.0)
    assert gizmo_math.hit(move, _flat, (70, 2)).id == "X"
    assert gizmo_math.hit(move, _flat, (-2, 70)).id == "Y"
    assert gizmo_math.hit(move, _flat, (35, 35)).id == "PZ"
    assert gizmo_math.hit(move, _flat, (-60, -60)) is None
    rings = gizmo_math.rotate_handles((0, 0, 0), AXES, 1.0, (0, 0, 1))
    assert gizmo_math.hit(rings, _flat, (70.7, 70.7)).id == "RZ"
    assert gizmo_math.hit(rings, _flat, (120, 0)).id == "RV"
    scale = gizmo_math.scale_handles((0, 0, 0), AXES, 1.0, (0, 0, 1))
    assert gizmo_math.hit(scale, _flat, (0, 0)).id == "ALL"
    assert gizmo_math.hit(gizmo_math.arrow_handle((0, 0, 0), (0, 2, 0), 1.0), _flat, (1, 50))


def test_gizmo_drag_math():
    down = (0, 0, -1)
    assert gizmo_math.axis_param((3, 1, 5), down, (1, 0, 0), (1, 0, 0)) == pytest.approx(2.0)
    assert gizmo_math.axis_param((0, 0, 5), down, (0, 0, 0), (0, 0, 1)) is None
    assert gizmo_math.ray_plane((3, 1, 5), down, (0, 0, 1), (0, 0, 1)) == pytest.approx((3, 1, 1))
    turn = gizmo_math.screen_angle((0, 0), (1, 0), (0, 1), (0, 0, 1), down)
    assert turn == pytest.approx(math.pi / 2)
    assert gizmo_math.screen_angle((0, 0), (1, 0), (0, 1), (0, 0, -1), down) == pytest.approx(-turn)


def test_tool_state_machine():
    state = tool_state.ToolState()
    for name in ("ACTIVE", "DRAGGING", "ACTIVE", "PICKING", "ACTIVE", "CONFIRMED"):
        state.to(name)
    assert not state.running
    for name in ("ACTIVE", "CANCELLED", "CONFIRMED"):
        with pytest.raises(RuntimeError):
            state.to(name)


def test_selection_replace_and_extend():
    selection = Selection()
    refs = [Ref("b", "edge", i, "s") for i in range(3)]
    selection.select(refs[:2])
    selection.select(refs[1:], extend=True)
    assert selection.refs() == tuple(refs)
    selection.select(refs[2:])
    assert selection.refs() == (refs[2],)
