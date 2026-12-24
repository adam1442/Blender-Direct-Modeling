import math
from collections import Counter

import pytest
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeCone,
    BRepPrimAPI_MakeCylinder,
    BRepPrimAPI_MakeSphere,
    BRepPrimAPI_MakeTorus,
)

from bdm.core import measure, ops, primitives, serialize
from bdm.core.errors import KernelError
from bdm.core.tessellate import tessellate
from bdm.core.topology import Topology


def assert_watertight(data):
    uses = Counter()
    for a, b, c in data.triangles:
        for pair in ((a, b), (b, c), (c, a)):
            uses[tuple(sorted(pair))] += 1
    assert set(uses.values()) == {2}


def mesh_volume(data):
    total = 0.0
    for a, b, c in data.triangles:
        p, q, r = (data.vertices[i] for i in (a, b, c))
        total += (
            p[0] * (q[1] * r[2] - q[2] * r[1])
            - p[1] * (q[0] * r[2] - q[2] * r[0])
            + p[2] * (q[0] * r[1] - q[1] * r[0])
        )
    return total / 6.0


def filleted_box():
    box = primitives.make_box(2, 3, 4)
    length = measure.edge_length(Topology(box).edge(0))
    return box, ops.fillet_edges(box, [0], 0.5), length


def test_box():
    box = primitives.make_box(2, 3, 4)
    assert measure.is_valid(box)
    assert measure.volume(box) == pytest.approx(24.0)


@pytest.mark.parametrize("size", [0, -1, math.nan, math.inf])
def test_box_rejects_bad_sizes(size):
    with pytest.raises(KernelError):
        primitives.make_box(size, 1, 1)


def test_fillet_volume():
    _, result, length = filleted_box()
    removed = (1.0 - math.pi / 4.0) * 0.5**2 * length
    assert measure.is_valid(result)
    assert measure.volume(result) == pytest.approx(24.0 - removed, rel=1e-6)
    assert Topology(result).face_count == 7


def test_failed_fillet_leaves_original():
    box = primitives.make_box(2, 3, 4)
    before = serialize.to_string(box)
    with pytest.raises(KernelError):
        ops.fillet_edges(box, [0], 100.0)
    assert measure.volume(box) == pytest.approx(24.0)
    assert measure.volume(serialize.from_string(before)) == pytest.approx(24.0)


@pytest.mark.parametrize("ids, radius", [([], 0.5), ([99], 0.5), ([0], 0.0)])
def test_fillet_rejects_bad_input(ids, radius):
    with pytest.raises(KernelError):
        ops.fillet_edges(primitives.make_box(1, 1, 1), ids, radius)


def test_serialize_round_trip_keeps_ids():
    _, result, _ = filleted_box()
    restored = serialize.from_string(serialize.to_string(result))
    assert measure.volume(restored) == pytest.approx(measure.volume(result))
    first, second = tessellate(result), tessellate(restored)
    assert first.face_ids == second.face_ids
    assert first.edge_ids == second.edge_ids


@pytest.mark.parametrize("text", ["nope", "bdm1:!!!!", "bdm1:AAAA"])
def test_corrupted_data(text):
    with pytest.raises(KernelError):
        serialize.from_string(text)


def test_box_mesh_maps_to_brep():
    data = tessellate(primitives.make_box(2, 3, 4))
    assert len(data.vertices) == 8
    assert len(data.triangles) == 12
    assert set(data.face_ids) == set(range(6))
    assert set(data.edge_ids.values()) == set(range(12))
    assert sorted(data.vertex_ids) == list(range(8))
    assert_watertight(data)
    assert mesh_volume(data) == pytest.approx(24.0)


@pytest.mark.parametrize(
    "shape",
    [
        lambda: filleted_box()[1],
        lambda: BRepPrimAPI_MakeCylinder(1.0, 2.0).Shape(),
        lambda: BRepPrimAPI_MakeSphere(1.5).Shape(),
        lambda: BRepPrimAPI_MakeCone(1.0, 0.0, 2.0).Shape(),
        lambda: BRepPrimAPI_MakeTorus(3.0, 1.0).Shape(),
    ],
    ids=["fillet", "cylinder", "sphere", "cone", "torus"],
)
def test_curved_shapes_are_watertight_and_outward(shape):
    solid = shape()
    data = tessellate(solid)
    assert_watertight(data)
    assert mesh_volume(data) == pytest.approx(measure.volume(solid), rel=0.04)
    assert len(data.face_ids) == len(data.triangles)
