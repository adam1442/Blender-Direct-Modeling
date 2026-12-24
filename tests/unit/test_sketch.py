"""Sketch curves, curve editing and region detection (kernel only)."""

import math

import pytest
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

from bdm.core import curves, planes, regions, sketch
from bdm.core.document import WORLD_PLANES
from bdm.core.errors import InvalidInputError, KernelError, OperationFailedError
from bdm.core.ocp import static

XY = WORLD_PLANES[0]


def edges(*wires):
    return [e for wire in wires for e in curves.edges_of(wire)]


def area(face):
    props = GProp_GProps()
    static(BRepGProp, "SurfaceProperties")(face, props)
    return props.Mass()


def region_areas(*wires, plane=XY):
    return sorted(area(f) for f in regions.find_regions(edges(*wires), plane))


def segments(found):
    """Sorted, direction-free 2D end points."""
    return sorted(sorted(tuple(round(c, 4) + 0.0 for c in p[:2]) for p in curves.ends(e))
                  for e in found)


def line(a, b):
    return sketch.line(XY, a, b)


def rect(a=(0, 0), b=(4, 3)):
    return sketch.rectangle_corner(XY, a, b)


def near(values):
    return pytest.approx(values, abs=1e-3)


# --- region detection ---------------------------------------------------------
@pytest.mark.parametrize("wires, expected", [
    ([rect()], [12]),
    ([rect(), sketch.circle(XY, (2, 1.5), 1)], [math.pi, 12 - math.pi]),           # hole
    ([rect(), rect((2, 1), (6, 5))], [4, 8, 12]),                                  # overlap
    ([rect(), line((4, 3), (6, 6)), line((1, 1), (2, 2))], [12]),                  # dangling
    ([rect(), sketch.circle(XY, (2, 1.5), 1), line((0, 1.5), (1, 1.5))],
     [math.pi, 12 - math.pi]),                                                     # bridge
    ([rect(), line((2, -1), (2, 5))], [6, 6]),                                     # split
    ([rect(), rect((4, 0), (6, 3))], [6, 12]),                                     # shared side
    ([sketch.polyline(XY, [(0, 0), (1, 0), (1, 1)])], []),                         # open
    ([line((-1, 0), (2, 0)), line((1, -1), (1, 2)), line((2, 1), (-1, 1)),
      line((0, 2), (0, -1))], [1]),                                                # crossing
    ([sketch.circle(XY, (0, 0), 1), sketch.circle(XY, (2, 0), 1)], [math.pi] * 2),  # tangent
    ([sketch.circle(XY, (0, 0), 1), line((-2, 0), (2, 0))], [math.pi / 2] * 2),    # seam
    ([sketch.ellipse(XY, (0, 0), (1, 0), 2)], [2 * math.pi]),                      # one edge
    ([sketch.slot(XY, (0, 0), (2, 0), 0.5)], [2 + math.pi / 4]),
])
def test_regions(wires, expected):
    assert region_areas(*wires) == near(sorted(expected))


def test_three_nested_loops():
    found = region_areas(*(sketch.circle(XY, (0, 0), r) for r in (1, 2, 3)))
    assert found == near([math.pi, 3 * math.pi, 5 * math.pi])


def test_regions_only_use_curves_in_the_plane():
    xz = WORLD_PLANES[1]
    upright = sketch.rectangle_corner(xz, (0, 0), (2, 2))
    assert region_areas(upright) == []
    assert region_areas(upright, plane=xz) == near([4])


def test_region_faces_follow_the_plane_normal():
    from bdm.core.ops import face_frame

    face = regions.find_regions(edges(rect()), XY)[0]
    assert face_frame(face, 0)[1] == near((0, 0, 1))


# --- trim and extend ----------------------------------------------------------
def cutters(*x_positions):
    return edges(*(line((x, -1), (x, 1)) for x in x_positions))


def test_trim_middle_end_and_whole():
    target = edges(line((0, 0), (4, 0)))
    assert segments(curves.trim(target, (2, 0, 0), cutters(1, 3))) == \
        [[(0, 0), (1, 0)], [(3, 0), (4, 0)]]
    assert segments(curves.trim(target, (0.5, 0, 0), cutters(1, 3))) == [[(1, 0), (4, 0)]]
    assert curves.trim(target, (2, 0, 0)) == []


def test_trim_cutter_touching_an_endpoint_does_not_cut():
    target = edges(line((0, 0), (4, 0)))
    assert curves.trim(target, (2, 0, 0), cutters(0, 4)) == []


def test_trim_circle_on_and_off_the_seam():
    circle = edges(sketch.circle(XY, (0, 0), 1))
    upper = curves.trim(circle, (0, 1, 0), edges(line((-2, 0), (2, 0))))
    assert curves.point_at(upper[0], sum(curves._range(upper[0])) / 2)[1] == near(-1)
    across_seam = curves.trim(circle, (1, 0, 0), edges(line((0, -2), (0, 2))))
    assert segments(across_seam) == [[(0, -1), (0, 1)]]
    assert curves.point_at(across_seam[0], sum(curves._range(across_seam[0])) / 2)[0] == near(-1)


def test_trim_circle_with_a_single_touching_point_removes_it():
    circle = edges(sketch.circle(XY, (0, 0), 1))
    assert curves.trim(circle, (0, -1, 0), edges(line((-2, 1), (2, 1)))) == []


def test_trim_does_not_change_the_cutters_or_the_input():
    target, other = edges(line((0, 0), (4, 0))), cutters(2)
    curves.trim(target, (1, 0, 0), other)
    assert segments(target) == [[(0, 0), (4, 0)]]
    assert segments(other) == [[(2, -1), (2, 1)]]


def test_trim_against_itself():
    loop = edges(sketch.polyline(XY, [(0, 0), (4, 0), (2, 2), (2, -2)]))
    assert segments(curves.trim(loop, (2, -1, 0))) == \
        [[(0, 0), (4, 0)], [(2, 0), (2, 2)], [(2, 2), (4, 0)]]


def test_extend_line_stops_at_the_first_curve():
    target = edges(line((0, 0), (1, 0)))
    assert segments(curves.extend(target, (1, 0, 0), cutters(3, 5))) == [[(0, 0), (3, 0)]]
    assert segments(curves.extend(target, (0, 0, 0), cutters(-2))) == [[(-2, 0), (1, 0)]]


def test_extend_arc_at_both_ends():
    arc = edges(sketch.arc_center(XY, (0, 0), (1, 0), math.pi / 2))
    assert segments(curves.extend(arc, (0, 1, 0), edges(line((-2, 0), (2, 0))))) == \
        [[(-1, 0), (1, 0)]]
    assert segments(curves.extend(arc, (1, 0, 0), edges(line((0, 0), (0, -2))))) == \
        [[(0, -1), (0, 1)]]


def test_extend_errors():
    with pytest.raises(InvalidInputError):
        curves.extend(edges(line((0, 0), (1, 0))), (1, 0, 0))
    with pytest.raises(InvalidInputError):
        curves.extend(edges(rect()), (0, 0, 0))


# --- offset -------------------------------------------------------------------
@pytest.mark.parametrize("wire, distance, expected", [
    (rect(), 0.5, 20 - (4 - math.pi) * 0),
    (rect(), -0.5, 6),
    (sketch.circle(XY, (0, 0), 1), 0.5, math.pi * 2.25),
    (sketch.circle(XY, (0, 0), 1), -0.4, math.pi * 0.36),
])
def test_offset_closed_positive_is_outward(wire, distance, expected):
    assert region_areas(*curves.offset(wire, distance, XY.normal)) == near([expected])


def test_offset_does_not_depend_on_the_winding():
    clockwise = sketch.polyline(XY, [(0, 0), (0, 3), (4, 3), (4, 0)], True)
    assert region_areas(*curves.offset(clockwise, -0.5, XY.normal)) == near([6])


@pytest.mark.parametrize("wire", [
    rect(), sketch.circle(XY, (0, 0), 1), sketch.ellipse(XY, (0, 0), (3, 0), 1),
    sketch.slot(XY, (0, 0), (2, 0), 0.5), sketch.polygon(XY, (0, 0), (1, 0), 3),
])
def test_offset_collapsing_inwards_is_refused_not_a_crash(wire):
    for distance in (-3.0, -100.0):
        with pytest.raises(OperationFailedError):
            curves.offset(wire, distance, XY.normal)


def test_offset_open_curves():
    straight = curves.offset(line((0, 0), (1, 0)), 0.5, XY.normal)  # right of travel
    assert segments(edges(*straight)) == [[(0, -0.5), (1, -0.5)]]
    bent = sketch.polyline(XY, [(0, 0), (2, 0), (2, 2)])
    left = curves.offset(bent, -0.5, XY.normal)
    assert segments(edges(*left)) == [[(0, 0.5), (1.5, 0.5)], [(1.5, 0.5), (1.5, 2)]]
    assert curves.offset_side(bent, (1, -1, 0), XY.normal) == 1
    assert curves.offset_side(rect(), (2, 1, 0), XY.normal) == -1


def test_offset_zero_is_refused():
    with pytest.raises(InvalidInputError):
        curves.offset(rect(), 0.0, XY.normal)


# --- corners, join, explode ---------------------------------------------------
def test_fillet_and_chamfer_all_corners():
    rounded = curves.modify_corners(edges(rect()), [], 0.5, XY.normal)
    assert region_areas(*rounded) == near([12 - (4 - math.pi) * 0.25])
    cut = curves.modify_corners(edges(rect()), [], 0.5, XY.normal, chamfer=True)
    assert region_areas(*cut) == near([12 - 4 * 0.125])


def test_chamfer_one_corner():
    cut = curves.modify_corners(edges(rect()), [(0, 0, 0)], 1.0, XY.normal, chamfer=True)
    assert region_areas(*cut) == near([11.5])


@pytest.mark.parametrize("chamfer", [False, True])
def test_oversized_corner_is_refused(chamfer):
    with pytest.raises(KernelError):
        curves.modify_corners(edges(rect()), [], 5.0, XY.normal, chamfer)


def test_join_and_explode():
    parts = edges(line((0, 0), (1, 0)), line((1, 1), (1, 0)), line((5, 5), (6, 5)))
    assert sorted(len(curves.edges_of(w)) for w in curves.join(parts)) == [1, 2]
    assert len(curves.explode(edges(rect()))) == 4


def test_join_splits_at_branches():
    star = edges(*(line((0, 0), p) for p in ((1, 0), (0, 1), (-1, 0))))
    assert len(curves.join(star)) == 3


# --- builders and planes ------------------------------------------------------
def test_modes_of_rectangle_circle_and_polygon():
    assert region_areas(sketch.rectangle_center(XY, (0, 0), (2, 1))) == near([8])
    assert region_areas(sketch.rectangle_3point(XY, (0, 0), (1, 1), (0, 2))) == near([2])
    assert region_areas(sketch.circle_2point(XY, (0, 0), (2, 0))) == near([math.pi])
    assert region_areas(sketch.circle_3point(XY, (1, 0), (0, 1), (-1, 0))) == near([math.pi])
    assert region_areas(sketch.polygon(XY, (0, 0), (1, 0), 4)) == near([2])
    assert region_areas(sketch.polygon(XY, (0, 0), (1, 0), 4, True)) == near([4])


def test_arcs_end_where_asked():
    assert segments(edges(sketch.arc_3point(XY, (1, 0), (-1, 0), (0, 1)))) == [[(-1, 0), (1, 0)]]
    tangent = edges(sketch.arc_tangent(XY, (0, 0), (1, 0), (1, 1)))
    assert segments(tangent) == [[(0, 0), (1, 1)]]
    assert abs(curves.tangent_at(tangent[0], curves._range(tangent[0])[0])[0]) == near(1)


@pytest.mark.parametrize("build", [
    lambda: line((0, 0), (0, 0)),
    lambda: sketch.circle_3point(XY, (0, 0), (1, 0), (2, 0)),
    lambda: sketch.arc_tangent(XY, (0, 0), (1, 0), (3, 0)),
    lambda: sketch.polygon(XY, (0, 0), (1, 0), 2),
    lambda: rect((0, 0), (0, 3)),
])
def test_degenerate_input_is_refused(build):
    with pytest.raises(InvalidInputError):
        build()


@pytest.mark.parametrize("through", [True, False])
@pytest.mark.parametrize("closed", [True, False])
def test_spline_points_can_be_read_and_moved(through, closed):
    builder = sketch.spline_through if through else sketch.spline_control
    given = [(0, 0), (1, 1), (2, 0), (1, -1)]
    edge = edges(builder(XY, given, closed))[0]
    points, is_closed = curves.spline_points(edge, through)
    assert is_closed == closed
    assert [p[:2] for p in points] == [near(p) for p in given]
    moved = [points[0], (1.0, 2.0, 0.0), *points[2:]]
    again, _ = curves.spline_points(curves.move_spline_points(edge, moved, through), through)
    assert again[1] == near((1, 2, 0))


@pytest.mark.parametrize("count, closed", [(2, False), (3, False), (3, True), (6, False)])
def test_every_through_point_can_be_read_back(count, closed):
    given = [(0, 0), (1, 1.5), (3, 0), (4, 2), (6, 1), (7, 3)][:count]
    edge = edges(sketch.spline_through(XY, given, closed))[0]
    points, _ = curves.spline_points(edge, True)
    assert [p[:2] for p in points] == [near(p) for p in given]


def test_planes_round_trip_and_key():
    plane = planes.from_points((1, 2, 3), (1, 3, 3), (1, 2, 4))
    assert plane.normal == near((1, 0, 0))
    assert planes.loads(planes.dumps(plane)) == plane
    assert planes.to_local(plane, planes.to_world(plane, 2, 5)) == near((2, 5))
    assert planes.key(planes.from_normal((0, 0, 0), (0, 0, -1))) == planes.key(XY)
    assert planes.loads("junk") == XY
    with pytest.raises(InvalidInputError):
        planes.from_points((0, 0, 0), (1, 0, 0), (2, 0, 0))
