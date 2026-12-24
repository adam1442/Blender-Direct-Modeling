# SPDX-License-Identifier: GPL-3.0-or-later
"""Closed-region detection: coplanar curves -> planar faces, holes included."""

from OCP.BRepAlgoAPI import BRepAlgoAPI_BuilderAlgo
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy, BRepBuilderAPI_MakeFace
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp_Face
from OCP.Bnd import Bnd_Box
from OCP.gp import gp_Ax3, gp_Dir, gp_Pln, gp_Pnt, gp_Vec

from . import planes
from .curves import compound, edges_of, sample
from .errors import OperationFailedError
from .ocp import IndexedShapeMap, ShapeList, static
from .topology import EDGE, FACE, VERTEX, as_edge, as_face, explore

PLANE_TOLERANCE = 1e-5


def in_plane(edge, plane):
    return all(abs(planes.height(plane, p)) <= PLANE_TOLERANCE for p in sample(edge, 16))


def _fuse(shapes):
    if len(shapes) == 1:  # the general fuse needs two arguments
        return compound(shapes)
    arguments = ShapeList()
    for shape in shapes:
        arguments.Append(shape)
    builder = BRepAlgoAPI_BuilderAlgo()
    builder.SetArguments(arguments)
    builder.Build()
    if not builder.IsDone():
        raise OperationFailedError("Region detection could not intersect the curves")
    return builder.Shape()


def _prune(edges):
    """Drop dangling edges until every vertex joins at least two edge ends."""
    while edges:
        vertices, use, ends = IndexedShapeMap(), {}, []
        for edge in edges:
            mine = [vertices.Add(v) for v in explore(edge, VERTEX)]
            ends.append(mine)
            for index in mine:
                use[index] = use.get(index, 0) + 1
        kept = [e for e, mine in zip(edges, ends) if all(use[i] > 1 for i in mine)]
        if len(kept) == len(edges):
            break
        edges = kept
    return edges


def _oriented(face, normal):
    point, vector = gp_Pnt(), gp_Vec()
    surface = BRepGProp_Face(face)
    u0, u1, v0, v1 = surface.Bounds()
    surface.Normal((u0 + u1) / 2, (v0 + v1) / 2, point, vector)
    if vector.Dot(gp_Vec(*normal)) < 0:
        return as_face(face.Reversed())
    return face


def find_regions(edges, plane):
    """Faces enclosed by the ``edges`` that lie in ``plane``.

    Nested loops give a face with a hole plus the face inside the hole.
    Dangling ends and bridges between loops are ignored.
    """
    flat = [as_edge(BRepBuilderAPI_Copy(e).Shape()) for e in edges if in_plane(e, plane)]
    if not flat:
        return []
    try:
        pieces = edges_of(_fuse(flat))
        box = Bnd_Box()
        static(BRepBndLib, "Add")(compound(pieces), box)
        reach = 10.0 + 4.0 * max(abs(c) for point in (box.CornerMin(), box.CornerMax())
                                 for c in planes.sub((point.X(), point.Y(), point.Z()),
                                                     plane.origin))
        surface = gp_Pln(gp_Ax3(gp_Pnt(*plane.origin), gp_Dir(*plane.normal),
                                gp_Dir(*plane.x_axis)))
        for _ in range(8):
            pieces = _prune(pieces)
            if not pieces:
                return []
            sheet = BRepBuilderAPI_MakeFace(surface, -reach, reach, -reach, reach).Face()
            frame = IndexedShapeMap()
            for edge in explore(sheet, EDGE):
                frame.Add(edge)
            copies = [as_edge(BRepBuilderAPI_Copy(e).Shape()) for e in pieces]
            result = _fuse([sheet, *copies])
            faces, bridges, all_edges = [], IndexedShapeMap(), IndexedShapeMap()
            for face in explore(result, FACE):
                seen, outside = IndexedShapeMap(), False
                for edge in explore(face, EDGE):
                    if frame.Contains(edge):
                        outside = True
                    orientation = str(edge.Orientation())
                    if seen.Contains(edge) or "INTERNAL" in orientation:
                        bridges.Add(edge)
                    seen.Add(edge)
                if not outside:
                    faces.append(as_face(face))
            if not bridges.Extent():
                break
            every = []
            for face in explore(result, FACE):
                for edge in explore(face, EDGE):
                    if not all_edges.Contains(edge):
                        all_edges.Add(edge)
                        if not bridges.Contains(edge) and not frame.Contains(edge):
                            every.append(as_edge(edge))
            pieces = every
        faces = [_oriented(f, plane.normal) for f in faces]
    except OperationFailedError:
        raise
    except Exception as exc:
        raise OperationFailedError(f"Region detection failed ({exc})") from exc
    return [f for f in faces if BRepCheck_Analyzer(f).IsValid()]
