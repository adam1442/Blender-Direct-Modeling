"""Live dimensions while drawing (no bpy)."""

import math

import pytest

from bdm.core.errors import InvalidInputError
from bdm.interaction.sketch_state import SHAPES, SketchState


def near(value):
    return pytest.approx(value, abs=1e-6)


def start(shape, *points):
    state = SketchState(shape)
    for point in points:
        state.add(point)
    return state


def test_typed_length_and_angle_replace_the_mouse():
    state = start("LINE", (1, 1))
    assert [d[0] for d in state.dimensions((4, 5))] == ["Length", "Angle"]
    assert state.dimensions((4, 5))[0][2] == near(5)
    state.lock("Length", 10)
    assert state.resolve((4, 5)) == near((7, 9))
    state.lock("Angle", 0.0)
    assert state.resolve((4, 5)) == near((11, 1))
    assert state.add((4, 5)) is True


def test_rectangle_width_and_height_keep_the_mouse_quadrant():
    state = start("RECT_CORNER", (0, 0))
    state.lock("Width", 3)
    assert state.resolve((-1, 2)) == near((-3, 2))
    state.lock("Height", 1)
    assert state.resolve((-1, -2)) == near((-3, -1))
    center = start("RECT_CENTER", (0, 0))
    center.lock("Width", 4)
    assert center.resolve((1, 1)) == near((2, 1))


def test_third_step_dimensions():
    slot = start("SLOT", (0, 0), (4, 0))
    slot.lock("Width", 2)
    assert slot.resolve((1, -7)) == near((0, -1))
    arc = start("ARC_3POINT", (0, 0), (2, 0))
    arc.lock("Radius", 1)
    assert arc.resolve((1, 0.2)) == near((1, 1))
    arc.lock("Radius", 0.5)
    with pytest.raises(InvalidInputError):
        arc.resolve((1, 1))


def test_arc_sweep_can_pass_half_a_turn():
    state = start("ARC_CENTER", (0, 0), (1, 0))
    for degrees in (60, 120, 170, 230):
        state.track((math.cos(math.radians(degrees)), math.sin(math.radians(degrees))))
    assert state.sweep == near(math.radians(230))
    state.lock("Sweep", -math.pi / 2)
    assert state.resolve((5, 5)) == near((0, -1))
    assert state.add((5, 5)) is True
    assert state.params()["sweep"] == near(-math.pi / 2)


def test_sides_are_a_dimension_of_the_polygon():
    state = start("POLYGON", (0, 0))
    state.lock("Sides", 8)
    assert state.sides == 8
    with pytest.raises(InvalidInputError):
        state.lock("Sides", 2)


def test_open_ended_shapes_close_on_the_first_point_and_step_back():
    state = start("POLYLINE", (0, 0), (1, 0), (1, 1))
    assert state.closing((0.01, 0.0), 0.05) and not state.closing((0.5, 0), 0.05)
    state.remove_last()
    assert len(state.points) == 2


def test_degenerate_points_are_refused():
    with pytest.raises(InvalidInputError):
        start("LINE", (0, 0), (0, 0))
    with pytest.raises(InvalidInputError):
        start("CIRCLE_3POINT", (0, 0), (1, 0), (2, 0))


@pytest.mark.parametrize("shape", [s for s in SHAPES if s != "ARC_TANGENT"])
def test_every_shape_can_be_drawn(shape):
    state = SketchState(shape)
    for point in ((0, 0), (2, 0.5), (1, 2))[:SHAPES[shape].points or 3]:
        state.track(point)
        state.add(point)
    assert not state.build_edges(state.points).IsNull()


def test_tangent_arc_needs_a_tangent():
    state = SketchState("ARC_TANGENT")
    state.add((0, 0))
    with pytest.raises(InvalidInputError):
        state.add((1, 1))
    state.tangent = (1.0, 0.0)
    assert state.add((1, 1)) is True
