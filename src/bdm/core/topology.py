# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic 0-based ids for the faces, edges and vertices of a shape.

Ids follow TopExp_Explorer order, so they are identical for a shape and its
serialized copy. They are NOT persistent across modelling operations; use
``naming`` to carry a selection through an operation.
"""

from OCP.TopAbs import TopAbs_ShapeEnum
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from .errors import TopologyError
from .ocp import IndexedShapeMap, static

SOLID = TopAbs_ShapeEnum.TopAbs_SOLID
SHELL = TopAbs_ShapeEnum.TopAbs_SHELL
FACE = TopAbs_ShapeEnum.TopAbs_FACE
EDGE = TopAbs_ShapeEnum.TopAbs_EDGE
VERTEX = TopAbs_ShapeEnum.TopAbs_VERTEX

KINDS = ("face", "edge", "vertex")
_ENUMS = {"face": FACE, "edge": EDGE, "vertex": VERTEX}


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
        self._maps = {kind: self._index(shape, _ENUMS[kind]) for kind in KINDS}

    @staticmethod
    def _index(shape, kind):
        mapping = IndexedShapeMap()
        for sub in explore(shape, kind):
            mapping.Add(sub)
        return mapping

    def count(self, kind):
        return self._maps[kind].Extent()

    @property
    def face_count(self):
        return self.count("face")

    @property
    def edge_count(self):
        return self.count("edge")

    @property
    def vertex_count(self):
        return self.count("vertex")

    def get(self, kind, index):
        mapping = self._maps[kind]
        if not 0 <= index < mapping.Extent():
            raise TopologyError(f"{kind.title()} id {index} does not exist")
        return mapping.FindKey(index + 1)

    def find(self, sub):
        """Return ``(kind, id)`` of a sub-shape, or None if it is not in the shape."""
        for kind in KINDS:
            if sub.ShapeType() == _ENUMS[kind]:
                index = self._maps[kind].FindIndex(sub) - 1
                return (kind, index) if index >= 0 else None
        return None

    def face(self, index):
        return as_face(self.get("face", index))

    def edge(self, index):
        return as_edge(self.get("edge", index))

    def vertex(self, index):
        return as_vertex(self.get("vertex", index))

    def edge_id(self, edge):
        return self._maps["edge"].FindIndex(edge) - 1

    def vertex_id(self, vertex):
        return self._maps["vertex"].FindIndex(vertex) - 1
