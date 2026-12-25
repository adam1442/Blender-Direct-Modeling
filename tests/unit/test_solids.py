"""Phase 5 kernel: every result is checked against an analytic volume."""

import math

import pytest

from bdm.core import booleans, curves, ops, primitives, solids
from bdm.core.errors import InvalidInputError, KernelError
from bdm.core.measure import is_valid, volume
from bdm.core.topology import Topology
from bdm.core.transform import apply_affine

IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def box(w=2.0, d=2.0, h=2.0, at=(0.0, 0.0, 0.0)):
    return apply_affine(primitives.make_box(w, d, h), IDENTITY, at)


def face(shape, normal, centre=None):
    for index in range(Topology(shape).face_count):
        try:
            c, n = ops.face_frame(shape, index)
        except KernelError:
            continue
        if sum(a * b for a, b in zip(n, normal)) > 0.999 and \
                (centre is None or math.dist(c, centre) < 1e-6):
            return index
    raise AssertionError(f"no face with normal {normal}")


def close(shape, expected):
    assert is_valid(shape)
    assert volume(shape) == pytest.approx(expected, rel=1e-5)


def square(side=2.0, z=0.0, x=0.0):
    """A sheet face in the XY plane, like a sketch region."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace

    h = side / 2.0
    wire = primitives.make_polyline(
        [(x - h, -h, z), (x + h, -h, z), (x + h, h, z), (x - h, h, z)], closed=True)
    from bdm.core.ocp import static
    from OCP.TopoDS import TopoDS

    return BRepBuilderAPI_MakeFace(static(TopoDS, "Wire")(wire), True).Face()


# --- booleans -------------------------------------------------------------------
@pytest.mark.parametrize("name, expected", [("UNION", 12.0), ("DIFFERENCE", 4.0), ("INTERSECT", 4.0)])
def test_boolean_coplanar_faces(name, expected):
    result = booleans.boolean(name, box(), [box(at=(1.0, 0.0, 0.0))])
    close(result, expected)
    assert Topology(result).face_count == 6  # the coplanar seams are merged away


def test_touching_faces_merge_and_disjoint_is_refused():
    close(booleans.boolean("UNION", box(), [box(at=(2.0, 0.0, 0.0))]), 16.0)
    with pytest.raises(booleans.BooleanError, match="gap of 1"):
        booleans.boolean("UNION", box(), [box(at=(3.0, 0.0, 0.0))])
    with pytest.raises(booleans.BooleanError, match="edge or a point"):
        booleans.boolean("UNION", box(), [box(at=(2.0, 2.0, 0.0))])


def test_failure_reasons():
    with pytest.raises(booleans.BooleanError, match="they only touch"):
        booleans.boolean("DIFFERENCE", box(), [box(at=(2.0, 0.0, 0.0))])
    with pytest.raises(booleans.BooleanError, match="1 apart"):
        booleans.boolean("DIFFERENCE", box(), [box(at=(3.0, 0.0, 0.0))])
    with pytest.raises(booleans.BooleanError, match="do not overlap"):
        booleans.boolean("INTERSECT", box(), [box(at=(3.0, 0.0, 0.0))])
    with pytest.raises(booleans.BooleanError, match="only touch"):
        booleans.boolean("INTERSECT", box(), [box(at=(2.0, 0.0, 0.0))])
    with pytest.raises(booleans.BooleanError, match="whole target"):
        booleans.boolean("DIFFERENCE", box(), [box(5, 5, 5)])
    with pytest.raises(InvalidInputError, match="closed solids"):
        booleans.boolean("UNION", box(), [square()])


def test_fuzzy_retry_closes_a_tiny_gap():
    other = box(at=(2.00005, 0.0, 0.0))
    with pytest.raises(booleans.BooleanError) as caught:
        booleans.boolean("UNION", box(), [other])
    assert caught.value.fuzzy == 1e-4
    result = booleans.boolean("UNION", box(), [other], fuzzy=caught.value.fuzzy)
    assert is_valid(result)
    assert volume(result) == pytest.approx(16.0, rel=1e-3)


def test_multiple_bodies():
    tools = [box(at=(1.0, 0.0, 0.0)), box(at=(-1.0, 0.0, 0.0))]
    close(booleans.boolean("UNION", box(), tools), 16.0)
    drills = [primitives.make_cylinder(0.25, 4.0), box(0.5, 0.5, 4.0, (0.6, 0.6, 0.0))]
    close(booleans.boolean("DIFFERENCE", box(), drills), 8 - math.pi * 0.0625 * 2 - 0.5)


def test_difference_that_splits_keeps_both_lumps():
    result = booleans.boolean("DIFFERENCE", box(), [box(0.5, 4.0, 4.0)])
    close(result, 6.0)


# --- extrude --------------------------------------------------------------------
def test_extrude_add_cut_symmetric_both():
    top = face(box(), (0, 0, 1))
    for side, d, d2, mode, expected in [
        ("ONE", 1.0, 0.0, "ADD", 12.0), ("ONE", -0.5, 0.0, "CUT", 6.0),
        ("SYMMETRIC", 0.5, 0.0, "ADD", 10.0), ("BOTH", 1.0, 0.5, "ADD", 12.0),
        ("SYMMETRIC", -0.5, 0.0, "CUT", 6.0),
    ]:
        tools = solids.extrude_tools(box(), [top], d, side, d2)
        close(solids.apply_tools(box(), tools, mode), expected)


def test_extrude_new_profile_sides():
    sheet = square()
    close(solids.new_body(solids.extrude_tools(sheet, [0], 1.0)), 4.0)
    close(solids.new_body(solids.extrude_tools(sheet, [0], 1.0, "SYMMETRIC")), 8.0)
    close(solids.new_body(solids.extrude_tools(sheet, [0], 1.0, "BOTH", 2.0)), 12.0)
    close(solids.new_body(solids.extrude_tools(sheet, [0], -1.0, "BOTH", 2.0)), 12.0)


def frustum(a, b, h):
    return h / 3.0 * (a * a + b * b + a * b)


def test_extrude_draft_both_signs_and_directions():
    for distance in (1.0, -1.0):
        wide = solids.extrude_tools(square(), [0], distance, draft=math.radians(45))
        close(wide[0], frustum(2.0, 4.0, 1.0))
        narrow = solids.extrude_tools(square(), [0], distance * 0.5, draft=math.radians(-45))
        close(narrow[0], frustum(2.0, 1.0, 0.5))
    both = solids.extrude_tools(square(), [0], 1.0, "SYMMETRIC", draft=math.radians(45))
    close(both[0], 2 * frustum(2.0, 4.0, 1.0))


def test_draft_circle_and_too_large_angle():
    disc = primitives.make_cylinder(1.0, 1.0)
    top = face(disc, (0, 0, 1))
    tool = solids.extrude_tools(disc, [top], 1.0, draft=math.atan(0.5))[0]
    close(tool, math.pi / 3 * (1 + 1.5 ** 2 + 1.5))
    with pytest.raises(KernelError):
        solids.extrude_tools(square(), [0], 3.0, draft=math.radians(-45))


def test_extrude_to_object():
    target = box(6.0, 6.0, 1.0, (0.0, 0.0, 4.0))  # 3.5 <= z <= 4.5
    top = face(box(), (0, 0, 1))
    tools = solids.extrude_to_tools(box(), [top], target)
    close(tools[0], 4.0 * 2.5)
    # downward from a sheet is found automatically
    close(solids.extrude_to_tools(square(z=6.0), [0], target)[0], 4.0 * 1.5)
    # onto a flat sheet
    close(solids.extrude_to_tools(square(), [0], square(6.0, z=2.0))[0], 8.0)
    with pytest.raises(InvalidInputError, match="does not cover"):
        solids.extrude_to_tools(box(), [top], box(1.0, 1.0, 1.0, (0.0, 0.0, 4.0)))


def test_extrude_to_slanted_and_curved_target():
    cylinder = apply_affine(primitives.make_cylinder(3.0, 10.0),
                            ((0, 0, 1), (0, 1, 0), (-1, 0, 0)), (0.0, 0.0, 6.0))  # along X
    tool = solids.extrude_to_tools(square(), [0], cylinder)[0]
    assert is_valid(tool) and 4 * 3.0 < volume(tool) < 4 * 3.2


def test_plan_combine_auto():
    body = {"a": box()}
    on_top = solids.extrude_tools(square(1.0, z=1.0), [0], 0.5)
    [(key, shape)] = solids.plan_combine(on_top, body)
    assert key == "a"
    close(shape, 8.5)
    inward = solids.extrude_tools(square(1.0, z=1.0), [0], -0.5)
    [(key, shape)] = solids.plan_combine(inward, body)
    close(shape, 7.5)
    away = solids.extrude_tools(square(1.0, z=3.0), [0], 0.5)
    [(key, shape)] = solids.plan_combine(away, body)
    assert key is None
    close(shape, 0.5)
    [(key, shape)] = solids.plan_combine(inward, body, "NEW")
    assert key is None
    with pytest.raises(InvalidInputError):
        solids.plan_combine(away, body, "CUT")
    two = {"a": box(), "b": box(at=(2.0, 0.0, 0.0))}
    through = solids.extrude_tools(square(1.0, z=1.0, x=1.0), [0], -0.5)
    results = solids.plan_combine(through, two)
    assert sorted(k for k, _ in results) == ["a", "b"]
    assert sum(volume(s) for _, s in results) == pytest.approx(15.5)


# --- push / pull ----------------------------------------------------------------
def test_push_pull_flat_and_curved():
    top = face(box(), (0, 0, 1))
    close(solids.push_pull(box(), [top], 1.0), 12.0)
    close(solids.push_pull(box(), [top], -1.0), 4.0)
    cylinder = primitives.make_cylinder(1.0, 2.0)
    side = next(i for i in range(3) if not ops.is_planar(cylinder, i))
    close(solids.push_pull(cylinder, [side], 0.5), math.pi * 1.5 ** 2 * 2)
    close(solids.push_pull(cylinder, [side], -0.5), math.pi * 0.5 ** 2 * 2)
    with pytest.raises(KernelError):
        solids.push_pull(box(), [top], -3.0)


def test_push_pull_hole_radius():
    drilled = booleans.boolean("DIFFERENCE", box(), [primitives.make_cylinder(0.5, 4.0)])
    hole = next(i for i in range(Topology(drilled).face_count) if not ops.is_planar(drilled, i))
    # Pushing into the material (the hole's normal points at the axis) shrinks it.
    close(solids.push_pull(drilled, [hole], 0.2), 8 - math.pi * 0.09 * 2)


def test_push_pull_cannot_turn_a_radius_inside_out():
    cylinder = primitives.make_cylinder(1.0, 2.0)
    side = next(i for i in range(3) if not ops.is_planar(cylinder, i))
    with pytest.raises(KernelError, match="radius"):
        solids.push_pull(cylinder, [side], -1.5)
    drilled = booleans.boolean("DIFFERENCE", box(), [primitives.make_cylinder(0.5, 4.0)])
    hole = next(i for i in range(Topology(drilled).face_count) if not ops.is_planar(drilled, i))
    # The hole's normal points at its axis: pulling by more than the radius closes it.
    with pytest.raises(KernelError, match="radius"):
        solids.push_pull(drilled, [hole], 0.7)
    close(solids.push_pull(drilled, [hole], -0.2), 8 - math.pi * 0.49 * 2)


# --- revolve --------------------------------------------------------------------
def profile():
    """1 <= x <= 2, -0.5 <= y <= 0.5 in the XY plane."""
    return square(1.0, x=1.5)


def test_revolve_volumes():
    for angle, part in [(2 * math.pi, 1.0), (math.pi / 2, 0.25), (-math.pi, 0.5)]:
        tools = solids.revolve_tools(profile(), [0], (0, 0, 0), (0, 1, 0), angle)
        close(tools[0], 3 * math.pi * part)
    # axis along an edge of the profile gives a solid cylinder
    close(solids.revolve_tools(profile(), [0], (1, 0, 0), (0, 1, 0), 2 * math.pi)[0], math.pi)


def test_revolve_refusals_and_surface():
    with pytest.raises(InvalidInputError, match="crosses"):
        solids.revolve_tools(profile(), [0], (1.5, 0, 0), (0, 1, 0), 1.0)
    with pytest.raises(InvalidInputError, match="plane"):
        solids.revolve_tools(profile(), [0], (0, 0, 0), (0, 0, 1), 1.0)
    with pytest.raises(InvalidInputError, match="zero"):
        solids.revolve_tools(profile(), [0], (0, 0, 0), (0, 1, 0), 0.0)
    line = primitives.make_polyline([(1, 0, 0), (1, 1, 0)])
    sheet = solids.revolve_wires([line], (0, 0, 0), (0, 1, 0), 2 * math.pi)
    from bdm.core.measure import area

    assert area(sheet) == pytest.approx(2 * math.pi)


# --- slice, cut, imprint --------------------------------------------------------
def volumes(pieces):
    assert all(is_valid(p) for p in pieces)
    return sorted(round(volume(p), 4) for p in pieces)


def test_slice():
    assert volumes(solids.slice_solid(box(), [box(at=(1.0, 0.0, 0.0))])) == [4.0, 4.0]
    pieces = solids.slice_solid(box(), [primitives.make_cylinder(0.5, 4.0)])
    assert volumes(pieces) == sorted([round(math.pi / 2, 4), round(8 - math.pi / 2, 4)])
    with pytest.raises(InvalidInputError, match="does not pass"):
        solids.slice_solid(box(), [box(at=(5.0, 0.0, 0.0))])


def test_cut_plane():
    assert volumes(solids.cut_plane(box(), (0.5, 0, 0), (1, 0, 0))) == [2.0, 6.0]
    assert volumes(solids.cut_plane(box(), (0.5, 0, 0), (1, 0, 0), "ABOVE")) == [2.0]
    assert volumes(solids.cut_plane(box(), (0.5, 0, 0), (1, 0, 0), "BELOW")) == [6.0]
    for x in (1.0, 5.0):
        with pytest.raises(InvalidInputError):
            solids.cut_plane(box(), (x, 0, 0), (1, 0, 0))


def test_cut_curves():
    line = primitives.make_polyline([(0.5, -3, 0), (0.5, 3, 0)])
    assert volumes(solids.cut_curves(box(), [line], (0, 0, 1))) == [2.0, 6.0]
    circle = primitives.make_circle(0.5)
    assert volumes(solids.cut_curves(box(), [circle], (0, 0, 1))) == sorted(
        [round(math.pi / 2, 4), round(8 - math.pi / 2, 4)])
    short = primitives.make_polyline([(0.5, -0.5, 0), (0.5, 0.5, 0)])
    with pytest.raises(InvalidInputError, match="all the way"):
        solids.cut_curves(box(), [short], (0, 0, 1))


def test_imprint_line_circle_and_body():
    line = primitives.make_polyline([(0.5, -3, 0), (0.5, 3, 0)])
    result = solids.imprint(box(), [line], (0, 0, 1))
    close(result, 8.0)
    assert Topology(result).face_count == 8  # top and bottom split
    circle = primitives.make_circle(0.5)
    result = solids.imprint(box(), [circle], (0, 0, 1))
    close(result, 8.0)
    assert Topology(result).face_count == 8
    result = solids.imprint(box(), other=box(2, 2, 2, (1.0, 1.0, 1.0)))
    close(result, 8.0)
    assert Topology(result).face_count > 6
    with pytest.raises(InvalidInputError):
        solids.imprint(box(), [primitives.make_circle(5.0)], (0, 0, 1))


def line(a, b):
    return primitives.make_polyline([a, b])


def test_crossing_and_jointly_closing_curves():
    cross = [line((0.5, -3, 0), (0.5, 3, 0)), line((-3, 0.25, 0), (3, 0.25, 0))]
    result = solids.imprint(box(), cross, (0, 0, 1))
    close(result, 8.0)
    assert Topology(result).face_count == 12  # top and bottom in four; sides are edge-on
    assert volumes(solids.cut_curves(box(), cross, (0, 0, 1))) == [0.75, 1.25, 2.25, 3.75]
    # Four separate lines that only together form a loop.
    square_ = [line((-0.5, -0.5, 0), (0.5, -0.5, 0)), line((0.5, -0.5, 0), (0.5, 0.5, 0)),
               line((0.5, 0.5, 0), (-0.5, 0.5, 0)), line((-0.5, 0.5, 0), (-0.5, -0.5, 0))]
    result = solids.imprint(box(), square_[:2], (0, 0, 1), groups=[(square_[2:], (0, 0, 1))])
    assert Topology(result).face_count == 8
    assert volumes(solids.cut_curves(box(), square_, (0, 0, 1))) == [2.0, 6.0]


def test_imprint_body_with_coplanar_faces():
    result = solids.imprint(box(), other=box(at=(1.0, 0.0, 0.0)))
    close(result, 8.0)
    assert Topology(result).face_count == 10  # top, bottom and both sides divided
    with pytest.raises(InvalidInputError):
        solids.imprint(box(), other=box(at=(2.0, 0.0, 0.0)))


def test_imprinted_face_can_be_pushed_and_imprints_survive():
    result = solids.imprint(box(), [primitives.make_circle(0.5)], (0, 0, 1))
    from bdm.core.measure import area

    top = [i for i in range(Topology(result).face_count)
           if ops.face_frame(result, i)[1][2] > 0.999]
    disc = min(top, key=lambda i: area(Topology(result).face(i)))
    raised = solids.push_pull(result, [disc], 1.0)
    close(raised, 8 + math.pi * 0.25)
    # The imprint on the bottom is still there after the combine and clean-up.
    assert Topology(raised).face_count == 9
    sunk = solids.push_pull(result, [disc], -0.5)
    close(sunk, 8 - math.pi * 0.125)
    joined = booleans.boolean("UNION", result, [box(at=(2.0, 0.0, 0.0))])
    close(joined, 16.0)
    assert Topology(joined).face_count > 6


def test_inputs_are_not_modified():
    shape = box()
    tools = solids.extrude_tools(shape, [face(shape, (0, 0, 1))], 1.0)
    solids.apply_tools(shape, tools, "ADD")
    solids.cut_plane(shape, (0, 0, 0), (1, 0, 0))
    solids.imprint(shape, [primitives.make_circle(0.5)], (0, 0, 1))
    close(shape, 8.0)
    assert Topology(shape).face_count == 6
    assert curves.edges_of(shape)
