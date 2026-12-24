# SPDX-License-Identifier: GPL-3.0-or-later
"""Triangulate a shape into a welded mesh that maps back to B-rep ids.

Welding is topological, not distance based: nodes are shared through the edge
and vertex they lie on, so there is no merge tolerance to tune. Normals come
from the exact surface, one per triangle corner.
"""

import math
from dataclasses import dataclass

from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepGProp import BRepGProp_Face
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepTools import BRepTools
from OCP.GCPnts import GCPnts_TangentialDeflection
from OCP.gp import gp_Pnt, gp_Vec
from OCP.TopAbs import TopAbs_Orientation
from OCP.TopExp import TopExp
from OCP.TopLoc import TopLoc_Location

from .errors import InvalidInputError, OperationFailedError
from .ocp import static
from .topology import EDGE, Topology, as_edge, explore

# name: (chord error as a fraction of the bounding box diagonal, angle in radians)
QUALITY = {
    "DRAFT": (0.01, 0.8),
    "NORMAL": (0.002, 0.35),
    "FINE": (0.0005, 0.15),
}


@dataclass(frozen=True)
class MeshData:
    """Treat every field as read only: instances are cached and shared."""

    vertices: tuple        # ((x, y, z), ...)
    triangles: tuple       # ((a, b, c), ...), counter-clockwise seen from outside
    face_ids: tuple        # B-rep face id per triangle
    edge_ids: dict         # {(low, high) mesh vertex pair: B-rep edge id}
    vertex_ids: tuple      # B-rep vertex id per mesh vertex, -1 if none
    corner_normals: tuple  # unit normal per triangle corner, 3 per triangle
    polylines: dict        # {B-rep edge id: (mesh vertex indices)}
    loose_edges: tuple     # ((a, b), ...) edges that bound no face


def default_deflection(shape, factor=QUALITY["NORMAL"][0]):
    box = Bnd_Box()
    static(BRepBndLib, "Add")(shape, box)
    if box.IsVoid():
        raise InvalidInputError("Cannot tessellate an empty shape")
    low, high = box.CornerMin(), box.CornerMax()
    return max(low.Distance(high) * factor, 1e-5)


def tessellate(shape, linear=None, angular=None, quality="NORMAL"):
    """``linear`` is the chord error in model units and overrides ``quality``."""
    factor, default_angle = QUALITY[quality]
    if linear is None:
        linear = default_deflection(shape, factor)
    if angular is None:
        angular = default_angle
    static(BRepTools, "Clean")(shape)
    BRepMesh_IncrementalMesh(shape, linear, False, angular, False)
    topology = Topology(shape)

    index_of = {}
    vertices, triangles, face_ids, vertex_ids, corner_normals = [], [], [], [], []
    edge_ids, polylines, bounded = {}, {}, set()

    def vertex_index(key, point):
        index = index_of.get(key)
        if index is None:
            index = index_of[key] = len(vertices)
            vertices.append((point.X(), point.Y(), point.Z()))
            vertex_ids.append(key[1] if key[0] == "v" else -1)
        return index

    for face_id in range(topology.face_count):
        face = topology.face(face_id)
        location = TopLoc_Location()
        mesh = static(BRep_Tool, "Triangulation")(face, location)
        if mesh is None:
            raise OperationFailedError(f"Could not tessellate face {face_id}")
        transform = location.Transformation()

        keys, segments = _boundary_keys(topology, face, mesh, location, bounded)

        local, normals = {}, {}
        surface = BRepGProp_Face(face)
        for node in range(1, mesh.NbNodes() + 1):
            key = keys.get(node, ("f", face_id, node))
            local[node] = vertex_index(key, mesh.Node(node).Transformed(transform))
            normals[node] = _surface_normal(surface, mesh, node)

        reverse = face.Orientation() == TopAbs_Orientation.TopAbs_REVERSED
        for number in range(1, mesh.NbTriangles() + 1):
            triangle = mesh.Triangle(number)
            nodes = [triangle.Value(i) for i in (1, 2, 3)]
            if reverse:
                nodes[1], nodes[2] = nodes[2], nodes[1]
            a, b, c = (local[n] for n in nodes)
            if a == b or b == c or a == c:
                continue  # collapsed at a pole or apex
            triangles.append((a, b, c))
            face_ids.append(face_id)
            flat = _triangle_normal(vertices[a], vertices[b], vertices[c])
            corner_normals.extend(normals[n] or flat for n in nodes)

        for edge_id, nodes in segments:
            line = tuple(local[n] for n in nodes)
            polylines.setdefault(edge_id, line)
            for a, b in zip(line, line[1:]):
                if a != b:
                    edge_ids[(min(a, b), max(a, b))] = edge_id

    loose = []
    for edge_id in range(topology.edge_count):
        if edge_id in bounded:
            continue
        edge = topology.edge(edge_id)
        if static(BRep_Tool, "Degenerated")(edge):
            continue
        line = _free_edge(topology, edge, edge_id, linear, angular, vertex_index)
        polylines[edge_id] = line
        for a, b in zip(line, line[1:]):
            pair = (min(a, b), max(a, b))
            if a != b and pair not in edge_ids:
                edge_ids[pair] = edge_id
                loose.append(pair)

    if not vertices:
        raise OperationFailedError("Tessellation produced no geometry")
    return MeshData(
        tuple(vertices), tuple(triangles), tuple(face_ids), edge_ids,
        tuple(vertex_ids), tuple(corner_normals), polylines, tuple(loose),
    )


def _unit(x, y, z):
    length = math.sqrt(x * x + y * y + z * z)
    if length < 1e-12:
        return None
    return (x / length, y / length, z / length)


def _surface_normal(surface, mesh, node):
    """Exact outward normal, or None at singularities (poles, apexes)."""
    if not mesh.HasUVNodes():
        return None
    uv = mesh.UVNode(node)
    point, normal = gp_Pnt(), gp_Vec()
    surface.Normal(uv.X(), uv.Y(), point, normal)
    return _unit(normal.X(), normal.Y(), normal.Z())


def _triangle_normal(p, q, r):
    u = [q[i] - p[i] for i in range(3)]
    v = [r[i] - p[i] for i in range(3)]
    cross = (
        u[1] * v[2] - u[2] * v[1],
        u[2] * v[0] - u[0] * v[2],
        u[0] * v[1] - u[1] * v[0],
    )
    return _unit(*cross) or (0.0, 0.0, 0.0)  # zero means "keep automatic"


def _free_edge(topology, edge, edge_id, linear, angular, vertex_index):
    points = GCPnts_TangentialDeflection(BRepAdaptor_Curve(edge), angular, linear)
    count = points.NbPoints()
    first = topology.vertex_id(static(TopExp, "FirstVertex")(edge))
    last = topology.vertex_id(static(TopExp, "LastVertex")(edge))
    line = []
    for position in range(count):
        if position == 0 and first >= 0:
            key = ("v", first)
        elif position == count - 1 and last >= 0:
            key = ("v", last)
        else:
            key = ("e", edge_id, position)
        line.append(vertex_index(key, points.Value(position + 1)))
    return tuple(line)


def _boundary_keys(topology, face, mesh, location, bounded):
    """Give every boundary node of a face a key shared with neighbouring faces."""
    keys, segments = {}, []
    # explore() is deliberately not de-duplicated: a seam edge occurs twice,
    # once per orientation, each with its own polygon.
    for raw in explore(face, EDGE):
        edge = as_edge(raw)
        edge_id = topology.edge_id(edge)
        bounded.add(edge_id)
        polygon = static(BRep_Tool, "PolygonOnTriangulation")(edge, mesh, location)
        if polygon is None:
            continue
        degenerate = static(BRep_Tool, "Degenerated")(edge)
        first = topology.vertex_id(static(TopExp, "FirstVertex")(edge))
        last = topology.vertex_id(static(TopExp, "LastVertex")(edge))
        nodes = [polygon.Node(i) for i in range(1, polygon.NbNodes() + 1)]
        for position, node in enumerate(nodes):
            if degenerate or position == 0:
                keys[node] = ("v", first)
            elif position == len(nodes) - 1:
                keys[node] = ("v", last)
            elif keys.get(node, ("",))[0] != "v":
                keys[node] = ("e", edge_id, position)
        if not degenerate:
            segments.append((edge_id, nodes))
    return keys, segments
