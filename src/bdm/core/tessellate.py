# SPDX-License-Identifier: GPL-3.0-or-later
"""Triangulate a shape into a welded mesh that maps back to B-rep ids.

Welding is topological, not distance based: nodes are shared through the edge
and vertex they lie on, so there is no merge tolerance to tune.
"""

from dataclasses import dataclass

from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepTools import BRepTools
from OCP.TopAbs import TopAbs_Orientation
from OCP.TopExp import TopExp
from OCP.TopLoc import TopLoc_Location

from .errors import KernelError
from .ocp import static
from .topology import EDGE, Topology, as_edge, explore


@dataclass(frozen=True)
class MeshData:
    vertices: list    # [(x, y, z)]
    triangles: list   # [(a, b, c)]
    face_ids: list    # B-rep face id per triangle
    edge_ids: dict    # {(low, high) mesh vertex pair: B-rep edge id}
    vertex_ids: list  # B-rep vertex id per mesh vertex, -1 if none


def default_deflection(shape):
    box = Bnd_Box()
    static(BRepBndLib, "Add")(shape, box)
    if box.IsVoid():
        raise KernelError("Cannot tessellate an empty shape")
    low, high = box.CornerMin(), box.CornerMax()
    return max(low.Distance(high) * 0.002, 1e-5)


def tessellate(shape, linear=None, angular=0.35):
    """``linear`` is the chord error in model units; use larger values to preview."""
    if linear is None:
        linear = default_deflection(shape)
    static(BRepTools, "Clean")(shape)
    BRepMesh_IncrementalMesh(shape, linear, False, angular, False)
    topology = Topology(shape)

    index_of = {}
    vertices, triangles, face_ids, vertex_ids = [], [], [], []
    edge_ids = {}

    for face_id in range(topology.face_count):
        face = topology.face(face_id)
        location = TopLoc_Location()
        mesh = static(BRep_Tool, "Triangulation")(face, location)
        if mesh is None:
            raise KernelError(f"Could not tessellate face {face_id}")
        transform = location.Transformation()

        keys, segments = _boundary_keys(topology, face, mesh, location)

        local = {}
        for node in range(1, mesh.NbNodes() + 1):
            key = keys.get(node, ("f", face_id, node))
            index = index_of.get(key)
            if index is None:
                point = mesh.Node(node).Transformed(transform)
                index = index_of[key] = len(vertices)
                vertices.append((point.X(), point.Y(), point.Z()))
                vertex_ids.append(key[1] if key[0] == "v" else -1)
            local[node] = index

        reverse = face.Orientation() == TopAbs_Orientation.TopAbs_REVERSED
        for number in range(1, mesh.NbTriangles() + 1):
            triangle = mesh.Triangle(number)
            a, b, c = (local[triangle.Value(i)] for i in (1, 2, 3))
            if a == b or b == c or a == c:
                continue  # collapsed at a pole or apex
            triangles.append((a, c, b) if reverse else (a, b, c))
            face_ids.append(face_id)

        for edge_id, nodes in segments:
            for first, second in zip(nodes, nodes[1:]):
                a, b = local[first], local[second]
                if a != b:
                    edge_ids[(min(a, b), max(a, b))] = edge_id

    return MeshData(vertices, triangles, face_ids, edge_ids, vertex_ids)


def _boundary_keys(topology, face, mesh, location):
    """Give every boundary node of a face a key shared with neighbouring faces."""
    keys, segments = {}, []
    # explore() is deliberately not de-duplicated: a seam edge occurs twice,
    # once per orientation, each with its own polygon.
    for raw in explore(face, EDGE):
        edge = as_edge(raw)
        polygon = static(BRep_Tool, "PolygonOnTriangulation")(edge, mesh, location)
        if polygon is None:
            continue
        edge_id = topology.edge_id(edge)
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
