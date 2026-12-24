# SPDX-License-Identifier: GPL-3.0-or-later
"""What a double-click selects: tangent chains, edge loops and smooth face regions."""

import math

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepGProp import BRepGProp_Face
from OCP.gp import gp_Pnt, gp_Vec
from OCP.TopAbs import TopAbs_ShapeEnum
from OCP.TopExp import TopExp

from .ocp import static
from .topology import EDGE, Topology, as_edge, explore

WIRE = TopAbs_ShapeEnum.TopAbs_WIRE
COSINE = math.cos(math.radians(1.0))


def _unit(vector):
    length = vector.Magnitude()
    if length < 1e-12:
        return None
    return (vector.X() / length, vector.Y() / length, vector.Z() / length)


def _parallel(a, b, signed=False):
    if a is None or b is None:
        return False
    dot = sum(x * y for x, y in zip(a, b))
    return (dot if signed else abs(dot)) > COSINE


def _ends(topology, index):
    """``{vertex id: unit tangent}`` at the ends of an edge."""
    edge = topology.edge(index)
    if static(BRep_Tool, "Degenerated")(edge):
        return {}
    curve = BRepAdaptor_Curve(edge)
    result = {}
    for vertex in (static(TopExp, "FirstVertex")(edge), static(TopExp, "LastVertex")(edge)):
        parameter = static(BRep_Tool, "Parameter")(vertex, edge)
        point, tangent = gp_Pnt(), gp_Vec()
        curve.D1(parameter, point, tangent)
        result[topology.vertex_id(vertex)] = _unit(tangent)
    return result


def tangent_edges(shape, edge_id):
    """Sorted ids of the edges reachable from ``edge_id`` without a sharp turn."""
    topology = Topology(shape)
    topology.edge(edge_id)  # validate
    ends = [_ends(topology, i) for i in range(topology.edge_count)]
    at_vertex = {}
    for index, item in enumerate(ends):
        for vertex in item:
            at_vertex.setdefault(vertex, []).append(index)
    seen, stack = {edge_id}, [edge_id]
    while stack:
        current = stack.pop()
        for vertex, tangent in ends[current].items():
            for other in at_vertex[vertex]:
                if other not in seen and _parallel(tangent, ends[other][vertex]):
                    seen.add(other)
                    stack.append(other)
    return sorted(seen)


def _face_edges(topology, face_id):
    return {topology.edge_id(as_edge(e)) for e in explore(topology.face(face_id), EDGE)}


def edge_loop(shape, edge_id):
    """Edges of the first face boundary (or wire) that contains ``edge_id``."""
    topology = Topology(shape)
    topology.edge(edge_id)
    for owner in [topology.face(i) for i in range(topology.face_count)] + [shape]:
        for wire in explore(owner, WIRE):
            ids = {topology.edge_id(as_edge(e)) for e in explore(wire, EDGE)}
            if edge_id in ids:
                return sorted(ids)
    return [edge_id]


def chain_or_loop(shape, edge_id):
    chain = tangent_edges(shape, edge_id)
    return chain if len(chain) > 1 else edge_loop(shape, edge_id)


def _normal_on_edge(topology, face_id, edge_id):
    face, edge = topology.face(face_id), topology.edge(edge_id)
    first, last = static(BRep_Tool, "Range")(edge)
    curve = static(BRep_Tool, "CurveOnSurface")(edge, face, first, last)
    if isinstance(curve, tuple):
        curve = curve[0]
    if curve is None:
        return None
    uv = curve.Value((first + last) / 2.0)
    point, normal = gp_Pnt(), gp_Vec()
    BRepGProp_Face(face).Normal(uv.X(), uv.Y(), point, normal)
    return _unit(normal)


def tangent_faces(shape, face_id):
    """Sorted ids of the faces joined to ``face_id`` through smooth edges."""
    topology = Topology(shape)
    topology.face(face_id)
    edges = [_face_edges(topology, i) for i in range(topology.face_count)]
    owners = {}
    for face, ids in enumerate(edges):
        for edge in ids:
            owners.setdefault(edge, []).append(face)
    seen, stack = {face_id}, [face_id]
    while stack:
        current = stack.pop()
        for edge in edges[current]:
            if static(BRep_Tool, "Degenerated")(topology.edge(edge)):
                continue
            for other in owners[edge]:
                if other in seen:
                    continue
                if _parallel(_normal_on_edge(topology, current, edge),
                             _normal_on_edge(topology, other, edge), signed=True):
                    seen.add(other)
                    stack.append(other)
    return sorted(seen)
