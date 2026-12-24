import base64
import math
import zlib

import pytest
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire
from OCP.gp import gp_Pnt

from bdm.core import measure, ops, primitives, serialize, transform
from bdm.core.cache import LruCache
from bdm.core.document import Body, BodyKind, ConstructionPlane, Document, classify, derived_id
from bdm.core.errors import InvalidInputError, SerializationError, TopologyError
from bdm.core.tessellate import QUALITY, tessellate
from bdm.core.topology import Topology

PRIMITIVES = {
    "box": (lambda: primitives.make_box(2, 3, 4), 24.0, 52.0),
    "cylinder": (lambda: primitives.make_cylinder(1, 2), 2 * math.pi, 6 * math.pi),
    "sphere": (lambda: primitives.make_sphere(1.5), 4.5 * math.pi, 9 * math.pi),
    "cone": (lambda: primitives.make_cone(1, 0, 2), 2 * math.pi / 3, math.pi * (1 + math.sqrt(5))),
    "frustum": (lambda: primitives.make_cone(2, 1, 3), 7 * math.pi,
                math.pi * (5 + 3 * math.sqrt(10))),
    "torus": (lambda: primitives.make_torus(3, 1), 6 * math.pi**2, 12 * math.pi**2),
}


@pytest.mark.parametrize("name", PRIMITIVES)
def test_volume_area_and_round_trip(name):
    factory, volume, area = PRIMITIVES[name]
    shape = factory()
    restored = serialize.from_string(serialize.to_string(shape))
    for item in (shape, restored):
        assert measure.is_valid(item)
        assert measure.volume(item) == pytest.approx(volume, rel=1e-6)
        assert measure.area(item) == pytest.approx(area, rel=1e-6)
    before, after = Topology(shape), Topology(restored)
    for kind in ("face", "edge", "vertex"):
        assert before.count(kind) == after.count(kind)


@pytest.mark.parametrize("name", PRIMITIVES)
def test_corner_normals_are_unit_and_outward(name):
    data = tessellate(PRIMITIVES[name][0]())
    assert len(data.corner_normals) == 3 * len(data.triangles)
    for index, triangle in enumerate(data.triangles):
        p, q, r = (data.vertices[i] for i in triangle)
        u = [q[i] - p[i] for i in range(3)]
        v = [r[i] - p[i] for i in range(3)]
        flat = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        for normal in data.corner_normals[3 * index:3 * index + 3]:
            assert math.hypot(*normal) == pytest.approx(1.0, abs=1e-6)
            assert sum(a * b for a, b in zip(normal, flat)) > 0


@pytest.mark.parametrize("args", [(1, 1, 1), (-1, 0, 2), (0, 0, 2)])
def test_cone_rejects_bad_radii(args):
    with pytest.raises(InvalidInputError):
        primitives.make_cone(*args)


def test_torus_rejects_self_intersection():
    with pytest.raises(InvalidInputError):
        primitives.make_torus(1, 1)


def test_quality_changes_density():
    sphere = primitives.make_sphere(1)
    counts = [len(tessellate(sphere, quality=q).triangles) for q in QUALITY]
    assert counts[0] < counts[1] < counts[2]


def test_wire_body():
    edge = BRepBuilderAPI_MakeEdge(gp_Pnt(0, 0, 0), gp_Pnt(1, 0, 0)).Edge()
    wire = BRepBuilderAPI_MakeWire(edge).Wire()
    assert classify(wire) is BodyKind.WIRE
    data = tessellate(wire)
    assert data.triangles == ()
    assert len(data.loose_edges) == 1
    assert list(data.polylines) == [0]
    assert sorted(data.vertex_ids) == [0, 1]


def test_sheet_and_solid_kinds():
    box = primitives.make_box(1, 1, 1)
    assert classify(box) is BodyKind.SOLID
    assert classify(Topology(box).face(0)) is BodyKind.SHEET


def test_legacy_ascii_data_still_loads(tmp_path):
    from OCP.BRepTools import BRepTools

    from bdm.core.ocp import static

    path = str(tmp_path / "old.brep")
    static(BRepTools, "Write")(primitives.make_box(1, 2, 3), path)
    with open(path, "rb") as handle:
        text = "bdm1:" + base64.b64encode(zlib.compress(handle.read())).decode()
    assert measure.volume(serialize.from_string(text)) == pytest.approx(6.0)


def test_checksum_rejects_tampering():
    text = serialize.to_string(primitives.make_box(1, 1, 1))
    assert text.startswith("bdm2:")
    prefix, checksum, _ = text.split(":")
    other = base64.b64encode(zlib.compress(b"something else")).decode()
    with pytest.raises(SerializationError):
        serialize.from_string(f"{prefix}:{checksum}:{other}")


def test_document_is_immutable_and_ids_are_stable():
    body = Body.from_shape(primitives.make_box(1, 1, 1), "A")
    empty = Document()
    one = empty.add_body(body)
    assert empty.bodies == () and one.body(body.id) is body
    assert one.remove_body(body.id).bodies == ()
    assert measure.volume(body.shape()) == pytest.approx(1.0)
    with pytest.raises(InvalidInputError):
        one.add_body(body)
    with pytest.raises(TopologyError):
        empty.body(body.id)
    with pytest.raises(AttributeError):
        body.name = "B"
    assert derived_id(body.id, "x") == derived_id(body.id, "x") != body.id


def test_construction_plane_is_orthonormal():
    plane = ConstructionPlane.create("p", (0, 0, 0), (0, 0, 5), (2, 0, 2))
    assert plane.normal == (0, 0, 1)
    assert plane.x_axis == (1, 0, 0)
    assert plane.y_axis == (0, 1, 0)
    with pytest.raises(InvalidInputError):
        ConstructionPlane.create("bad", (0, 0, 0), (0, 0, 1), (0, 0, 1))


def test_fillet_history_keeps_faces():
    box = primitives.make_box(2, 3, 4)
    result = ops.fillet_edges_with_history(box, [0], 0.3)
    faces = []
    for index in range(6):
        successors = result.history.remap([("face", index)])
        assert len(successors) == 1, f"face {index} -> {successors}"
        faces.extend(successors)
    assert len(set(faces)) == 6
    created = result.history.generated.get(("edge", 0), ())
    assert any(kind == "face" and i not in {f for _, f in faces} for kind, i in created)
    assert result.history.remap([("edge", 0)]) == ()


@pytest.mark.parametrize("scale, factor", [
    ((2, 2, 2), 8), ((1, 2, 3), 6), ((-1, 1, 1), 1), ((-2, -2, -2), 8), ((-1, 2, 1), 2),
])
def test_bake_scale(scale, factor):
    shape = primitives.make_cylinder(1, 2)
    result = transform.bake_scale(shape, scale)
    assert measure.is_valid(result)
    assert measure.volume(result) == pytest.approx(2 * math.pi * factor, rel=1e-4)
    assert measure.volume(shape) == pytest.approx(2 * math.pi)


def test_transform_rule():
    assert transform.local_length(4.0, (2, 2, 2)) == 2.0
    for scale in ((1, 2, 1), (-1, 1, 1)):
        with pytest.raises(InvalidInputError):
            transform.local_length(1.0, scale)
    with pytest.raises(InvalidInputError):
        transform.bake_scale(primitives.make_box(1, 1, 1), (0, 1, 1))


def test_lru_cache():
    cache = LruCache(2)
    calls = []

    def build(key):
        return cache.get(key, lambda: calls.append(key) or key)

    for key in "abacb":
        build(key)
    assert calls == ["a", "b", "c", "b"]
    assert len(cache) == 2


def _map(matrix, translation, point):
    return tuple(sum(matrix[r][c] * point[c] for c in range(3)) + translation[r] for r in range(3))


@pytest.mark.parametrize("matrix", [
    ((0, -1, 0), (1, 0, 0), (0, 0, 1)),       # rotation
    ((2, 0, 0), (0, 2, 0), (0, 0, 2)),        # uniform scale
    ((-1, 0, 0), (0, 1, 0), (0, 0, 1)),       # mirror
    ((1, 0, 0), (0, 2, 0), (0, 0, 3)),        # non-uniform scale
    ((-1, 0.5, 0), (0, 1, 0), (0, 0, 1)),     # mirrored shear
])
def test_fit_and_apply_affine(matrix):
    shift = (1.0, -2.0, 3.0)
    shape = primitives.make_box(2, 3, 4)
    before = tessellate(shape).vertices
    after = [_map(matrix, shift, p) for p in before]
    found = transform.fit_affine(before, after)
    assert found is not None
    result = transform.apply_affine(shape, *found)
    (a, b, c), (d, e, f), (g, h, i) = matrix
    det = abs(a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g))
    assert measure.volume(result) == pytest.approx(24 * det, rel=1e-4)
    moved = tessellate(result).vertices
    for axis in range(3):
        for pick in (min, max):
            assert pick(p[axis] for p in moved) == pytest.approx(pick(p[axis] for p in after), abs=1e-5)


def test_fit_affine_rejects_edits_and_flat_points():
    points = tessellate(primitives.make_box(1, 1, 1)).vertices
    edited = [points[0][:2] + (9.0,)] + list(points[1:])
    assert transform.fit_affine(points, edited) is None
    flat = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]
    assert transform.fit_affine(flat, flat) is None


def test_boolean_history_tracks_split_faces():
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Trsf, gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform

    from bdm.core.naming import build_history

    base = primitives.make_box(4, 4, 2)
    move = gp_Trsf()
    move.SetTranslation(gp_Vec(0, 0, 1))
    slot = BRepBuilderAPI_Transform(primitives.make_box(1, 6, 1), move, True).Shape()
    maker = BRepAlgoAPI_Cut(base, slot)
    result = maker.Shape()
    history = build_history(maker, base, result)
    counts = sorted(len(history.remap([("face", i)])) for i in range(6))
    assert counts == [1, 1, 1, 1, 1, 2]  # the top face is split in two
