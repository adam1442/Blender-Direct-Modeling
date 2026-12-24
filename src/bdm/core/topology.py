# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic 0-based ids for the faces, edges and vertices of a shape.

Ids follow TopExp_Explorer order, so they are identical for a shape and its
serialized copy. They are NOT persistent across modelling operations.
"""

from OCP.TopAbs import TopAbs_ShapeEnum
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from .errors import KernelError
from .ocp import IndexedShapeMap, static

FACE = TopAbs_ShapeEnum.TopAbs_FACE
EDGE = TopAbs_ShapeEnum.TopAbs_EDGE
VERTEX = TopAbs_ShapeEnum.TopAbs_VERTEX


def explore(shape, kind):
    """Yield every occurrence of ``kind`` (shared sub-shapes appear repeatedly)."""
    explorer = TopExp_Explorer(shape, kind)
    while explorer.More():
        yield explorer.Current()
        explorer.Next()


def as_face(shape):
    return static(TopoDS, "Face")(shape)


def as_edge(shape):
    return static(TopoDS, "Edge")(shape)


def as_vertex(shape):
    return static(TopoDS, "Vertex")(shape)


class Topology:
    def __init__(self, shape):
        self._faces = self._index(shape, FACE)
        self._edges = self._index(shape, EDGE)
        self._vertices = self._index(shape, VERTEX)

    @staticmethod
    def _index(shape, kind):
        mapping = IndexedShapeMap()
        for sub in explore(shape, kind):
            mapping.Add(sub)
        return mapping

    @property
    def face_count(self):
        return self._faces.Extent()

    @property
    def edge_count(self):
        return self._edges.Extent()

    @property
    def vertex_count(self):
        return self._vertices.Extent()

    def _get(self, mapping, index, label):
        if not 0 <= index < mapping.Extent():
            raise KernelError(f"{label} id {index} does not exist")
        return mapping.FindKey(index + 1)

    def face(self, index):
        return as_face(self._get(self._faces, index, "Face"))

    def edge(self, index):
        return as_edge(self._get(self._edges, index, "Edge"))

    def vertex(self, index):
        return as_vertex(self._get(self._vertices, index, "Vertex"))

    def edge_id(self, edge):
        return self._edges.FindIndex(edge) - 1

    def vertex_id(self, vertex):
        return self._vertices.FindIndex(vertex) - 1
