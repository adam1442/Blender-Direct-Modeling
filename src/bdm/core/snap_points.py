# SPDX-License-Identifier: GPL-3.0-or-later
"""Exact snap targets of a shape, in the coordinates of the shape (no bpy)."""

from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepGProp import BRepGProp
from OCP.GCPnts import GCPnts_AbscissaPoint
from OCP.GeomAbs import GeomAbs_CurveType, GeomAbs_SurfaceType
from OCP.gp import gp_Pnt
from OCP.GProp import GProp_GProps

from .ocp import static
from .topology import Topology

TOLERANCE = 1e-6
MAX_PAIRS = 4000  # bounds the cost of intersection search on large models


def _xyz(point):
    return (point.X(), point.Y(), point.Z())


def _key(point):
    return tuple(round(c, 6) for c in point)


def _edges(topology):
    for index in range(topology.edge_count):
        edge = topology.edge(index)
        if not static(BRep_Tool, "Degenerated")(edge):
            yield edge


def points(shape):
    """``[(kind, (x, y, z))]`` with kind "endpoint", "midpoint" or "center"."""
    topology = Topology(shape)
    found = {}

    def add(kind, point):
        found.setdefault((kind, _key(point)), (kind, point))

    for index in range(topology.vertex_count):
        add("endpoint", _xyz(static(BRep_Tool, "Pnt")(topology.vertex(index))))
    for edge in _edges(topology):
        curve = BRepAdaptor_Curve(edge)
        kind = curve.GetType()
        if kind == GeomAbs_CurveType.GeomAbs_Circle:
            add("center", _xyz(curve.Circle().Location()))
        elif kind == GeomAbs_CurveType.GeomAbs_Ellipse:
            add("center", _xyz(curve.Ellipse().Location()))
        first, last = curve.FirstParameter(), curve.LastParameter()
        length = static(GCPnts_AbscissaPoint, "Length")(curve, first, last)
        middle = GCPnts_AbscissaPoint(curve, length / 2.0, first)
        if middle.IsDone():
            add("midpoint", _xyz(curve.Value(middle.Parameter())))
    for index in range(topology.face_count):
        face = topology.face(index)
        surface = BRepAdaptor_Surface(face)
        kind = surface.GetType()
        if kind == GeomAbs_SurfaceType.GeomAbs_Sphere:
            add("center", _xyz(surface.Sphere().Location()))
        elif kind == GeomAbs_SurfaceType.GeomAbs_Torus:
            add("center", _xyz(surface.Torus().Location()))
        else:
            properties = GProp_GProps()
            static(BRepGProp, "SurfaceProperties")(face, properties)
            # Only planar centroids lie on the model; others would float inside.
            if kind == GeomAbs_SurfaceType.GeomAbs_Plane:
                add("center", _xyz(properties.CentreOfMass()))
    return list(found.values())


def _boxed_edges(shape):
    result = []
    for edge in _edges(Topology(shape)):
        box = Bnd_Box()
        static(BRepBndLib, "Add")(edge, box)
        box.Enlarge(TOLERANCE)
        result.append((edge, box))
    return result


def intersections(shape, other=None):
    """Points where edges of ``shape`` cross or touch edges of ``other``.

    Without ``other`` the edges of one shape are compared with each other, and
    shared vertices (already endpoints) are left out.
    """
    first = _boxed_edges(shape)
    second = _boxed_edges(other) if other is not None else first
    vertices = set()
    if other is None:
        vertices = {_key(p) for kind, p in points(shape) if kind == "endpoint"}
    found, pairs = {}, 0
    for i, (a, box_a) in enumerate(first):
        for b, box_b in (second if other is not None else second[i + 1:]):
            if box_a.IsOut(box_b):
                continue
            pairs += 1
            if pairs > MAX_PAIRS:
                return list(found.values())
            distance = BRepExtrema_DistShapeShape(a, b)
            if not distance.IsDone() or distance.Value() > TOLERANCE:
                continue
            for n in range(1, distance.NbSolution() + 1):
                point = _xyz(distance.PointOnShape1(n))
                if _key(point) not in vertices:
                    found[_key(point)] = point
    return list(found.values())


def closest_point(shape, kind, index, point):
    """Exact closest point of edge or face ``index`` to ``point``; None on failure."""
    sub = Topology(shape).get(kind, index)
    vertex = BRepBuilderAPI_MakeVertex(gp_Pnt(*point)).Vertex()
    distance = BRepExtrema_DistShapeShape(vertex, sub)
    if not distance.IsDone() or distance.NbSolution() < 1:
        return None
    return _xyz(distance.PointOnShape2(1))
