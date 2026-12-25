# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelling operations. Each returns a new validated shape or raises."""

import math

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepAlgoAPI import (
    BRepAlgoAPI_Cut,
    BRepAlgoAPI_Defeaturing,
    BRepAlgoAPI_Fuse,
)
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
from OCP.BRepGProp import BRepGProp_Face
from OCP.BRepOffset import BRepOffset_MakeOffset, BRepOffset_Mode
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.BRepTools import BRepTools
from OCP.GeomAbs import GeomAbs_JoinType, GeomAbs_SurfaceType
from OCP.GeomLib import GeomLib_IsPlanarSurface
from OCP.gp import gp_Pnt, gp_Vec
from OCP.ShapeFix import ShapeFix_Solid
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.TopoDS import TopoDS

from .document import OperationResult
from .errors import InvalidInputError, KernelError, OperationFailedError
from .measure import require_valid, volume
from .naming import build_history
from .ocp import ShapeList, static
from .topology import EDGE, SHELL, SOLID, Topology, as_edge, explore


def fillet_edges_with_history(shape, edge_ids, radius):
    if not math.isfinite(radius) or radius <= 0.0:
        raise InvalidInputError("Fillet radius must be greater than zero")
    ids = sorted(set(edge_ids))
    if not ids:
        raise InvalidInputError("Select at least one edge to fillet")
    topology = Topology(shape)
    edges = [topology.edge(i) for i in ids]
    try:
        maker = BRepFilletAPI_MakeFillet(shape)
        for edge in edges:
            maker.Add(radius, edge)
        maker.Build()
        if not maker.IsDone():
            raise OperationFailedError("Fillet failed: try a smaller radius")
        result = require_valid(maker.Shape(), "Fillet")
        history = build_history(maker, shape, result)
    except KernelError:
        raise
    except Exception as exc:  # OCCT exceptions surface as generic exceptions
        raise OperationFailedError(f"Fillet failed: try a smaller radius ({exc})") from exc
    return OperationResult(result, history)


def fillet_edges(shape, edge_ids, radius):
    return fillet_edges_with_history(shape, edge_ids, radius).shape


# --- Phase 2 operations -------------------------------------------------

def _finite(value, label):
    if not math.isfinite(value):
        raise InvalidInputError(f"{label} must be a number")


def _ids(face_ids, what):
    ids = sorted(set(face_ids))
    if not ids:
        raise InvalidInputError(f"Select at least one face to {what}")
    return ids


def _guard(label, factory):
    """Run a kernel call and translate OCCT exceptions into typed errors."""
    try:
        return factory()
    except KernelError:
        raise
    except Exception as exc:
        raise OperationFailedError(f"{label} failed ({type(exc).__name__})") from exc


def _shape_list(shapes):
    result = ShapeList()
    for shape in shapes:
        result.Append(shape)
    return result


def _solids(shape):
    return sum(1 for _ in explore(shape, SOLID))


def _boolean(maker, arguments, tools, label):
    maker.SetArguments(_shape_list(arguments))
    maker.SetTools(_shape_list(tools))
    maker.Build()
    if not maker.IsDone():
        raise OperationFailedError(f"{label} failed")
    return maker.Shape()


def _unify(shape):
    """Merge coplanar faces and collinear edges left over by a boolean."""
    unify = ShapeUpgrade_UnifySameDomain(shape, True, True, False)
    unify.Build()
    return unify.Shape()


def _tidy(shape, label):
    # A compound holding exactly one solid is stored as that solid.
    solids = list(explore(shape, SOLID))
    if len(solids) == 1:
        shape = solids[0]
    return require_valid(shape, label)


def face_frame(shape, face_id):
    """(centre point, outward unit normal) in the middle of a face's UV range."""
    face = Topology(shape).face(face_id)
    u0, u1, v0, v1 = static(BRepTools, "UVBounds")(face)
    point, normal = gp_Pnt(), gp_Vec()
    BRepGProp_Face(face).Normal((u0 + u1) / 2.0, (v0 + v1) / 2.0, point, normal)
    length = normal.Magnitude()
    if length < 1e-12:
        raise InvalidInputError("The face has no defined normal here")
    return (
        (point.X(), point.Y(), point.Z()),
        (normal.X() / length, normal.Y() / length, normal.Z() / length),
    )


def extrude_faces(shape, face_ids, distance):
    """Extrude planar faces along their normals: positive adds, negative cuts."""
    _finite(distance, "Distance")
    ids = _ids(face_ids, "extrude")
    if abs(distance) < 1e-6:
        raise InvalidInputError("Extrude distance must not be zero")
    topology = Topology(shape)

    def build():
        prisms = []
        for index in ids:
            face = topology.face(index)
            # Geometric test: scaled bodies store flat faces as B-splines.
            if not GeomLib_IsPlanarSurface(static(BRep_Tool, "Surface")(face), 1e-6).IsPlanar():
                raise InvalidInputError("Extrude needs flat faces. Use Offset for curved faces")
            _, n = face_frame(shape, index)
            vector = gp_Vec(n[0] * distance, n[1] * distance, n[2] * distance)
            prisms.append(BRepPrimAPI_MakePrism(face, vector).Shape())
        maker = BRepAlgoAPI_Fuse() if distance > 0 else BRepAlgoAPI_Cut()
        return _unify(_boolean(maker, [shape], prisms, "Extrude"))

    result = _guard("Extrude", build)
    if _solids(result) == 0:
        raise OperationFailedError("Extrude would remove the whole body")
    return _tidy(result, "Extrude")


def is_planar(shape, face_id):
    face = Topology(shape).face(face_id)
    return GeomLib_IsPlanarSurface(static(BRep_Tool, "Surface")(face), 1e-6).IsPlanar()


def extrude_profile(shape, face_ids, distance):
    """New solid(s) swept from sketch region faces along their normals."""
    _finite(distance, "Distance")
    ids = _ids(face_ids, "extrude")
    if abs(distance) < 1e-6:
        raise InvalidInputError("Extrude distance must not be zero")
    topology = Topology(shape)

    def build():
        prisms = []
        for index in ids:
            face = topology.face(index)
            _, n = face_frame(shape, index)
            vector = gp_Vec(n[0] * distance, n[1] * distance, n[2] * distance)
            prisms.append(BRepPrimAPI_MakePrism(face, vector).Shape())
        if len(prisms) == 1:
            return prisms[0]
        return _unify(_boolean(BRepAlgoAPI_Fuse(), prisms[:1], prisms[1:], "Extrude"))

    result = _guard("Extrude", build)
    if _solids(result) == 0:
        raise OperationFailedError("The profile could not be extruded")
    return _tidy(result, "Extrude")


def _check_radii(shape, face_ids, distance):
    """Refuse offsets that would take a radius through zero: the kernel would
    silently build the mirrored surface instead."""
    topology = Topology(shape)
    for index in face_ids or range(topology.face_count):
        surface = BRepAdaptor_Surface(topology.face(index))
        kind = surface.GetType()
        if kind == GeomAbs_SurfaceType.GeomAbs_Cylinder:
            cylinder = surface.Cylinder()
            radius, origin = cylinder.Radius(), cylinder.Location()
            axis = cylinder.Axis().Direction()
            axis = (axis.X(), axis.Y(), axis.Z())
        elif kind == GeomAbs_SurfaceType.GeomAbs_Sphere:
            sphere = surface.Sphere()
            radius, origin, axis = sphere.Radius(), sphere.Location(), (0.0, 0.0, 0.0)
        else:
            continue
        point, normal = face_frame(shape, index)
        offset = (point[0] - origin.X(), point[1] - origin.Y(), point[2] - origin.Z())
        along = sum(a * b for a, b in zip(offset, axis))
        radial = [a - along * b for a, b in zip(offset, axis)]
        outward = 1.0 if sum(a * b for a, b in zip(radial, normal)) > 0 else -1.0
        if radius + outward * distance <= 1e-6:
            raise OperationFailedError(
                f"The distance is larger than the radius ({radius:.4g}): use a smaller distance")


def offset_faces(shape, face_ids, distance):
    """Move faces along their normals, extending the neighbouring faces.

    With no face ids the whole solid is offset (grown or shrunk).
    """
    _finite(distance, "Distance")
    if abs(distance) < 1e-6:
        raise InvalidInputError("Offset distance must not be zero")
    topology = Topology(shape)
    faces = [topology.face(i) for i in sorted(set(face_ids))]
    _check_radii(shape, sorted(set(face_ids)), distance)

    def build():
        maker = BRepOffset_MakeOffset()
        maker.Initialize(
            shape, 0.0 if faces else distance, 1e-6,
            BRepOffset_Mode.BRepOffset_Skin, False, False,
            GeomAbs_JoinType.GeomAbs_Intersection,
        )
        for face in faces:
            maker.SetOffsetOnFace(face, distance)
        maker.MakeOffsetShape()
        if not maker.IsDone():
            raise OperationFailedError("Offset failed: try a smaller distance")
        result = maker.Shape()
        # The kernel may return a bare shell; close it into an outward solid.
        if _solids(result) == 0 and _solids(shape) > 0:
            shells = list(explore(result, SHELL))
            if len(shells) != 1:
                raise OperationFailedError("Offset did not produce a closed body: try a smaller distance")
            solid = ShapeFix_Solid().SolidFromShell(static(TopoDS, "Shell")(shells[0]))
            result = solid
        return result

    result = _tidy(_guard("Offset", build), "Offset")
    if _solids(shape) and volume(result) <= 0.0:
        raise OperationFailedError("Offset turned the body inside out: use a smaller distance")
    return result


def chamfer_edges(shape, edge_ids, distance):
    if not math.isfinite(distance) or distance <= 0.0:
        raise InvalidInputError("Chamfer distance must be greater than zero")
    ids = sorted(set(edge_ids))
    if not ids:
        raise InvalidInputError("Select at least one edge to chamfer")
    topology = Topology(shape)

    def build():
        maker = BRepFilletAPI_MakeChamfer(shape)
        for index in ids:
            maker.Add(distance, topology.edge(index))
        maker.Build()
        if not maker.IsDone():
            raise OperationFailedError("Chamfer failed: try a smaller distance")
        return maker.Shape()

    return _tidy(_guard("Chamfer", build), "Chamfer")


def delete_faces(shape, face_ids):
    """Remove faces and heal the hole by extending the neighbours."""
    ids = _ids(face_ids, "delete")
    topology = Topology(shape)
    faces = [topology.face(i) for i in ids]

    def build():
        maker = BRepAlgoAPI_Defeaturing()
        maker.SetShape(shape)
        for face in faces:
            maker.AddFaceToRemove(face)
        maker.Build()
        if not maker.IsDone():
            raise OperationFailedError(
                "Delete Face could not heal the gap (the neighbouring faces cannot close it)"
            )
        return maker.Shape()

    result = _tidy(_guard("Delete Face", build), "Delete Face")
    if Topology(result).face_count >= topology.face_count:
        raise OperationFailedError("Delete Face could not remove these faces")
    return result


def face_edges(shape, face_ids):
    """Ids of all edges bounding the given faces."""
    topology = Topology(shape)
    found = {
        topology.edge_id(as_edge(edge))
        for index in face_ids
        for edge in explore(topology.face(index), EDGE)
        # Degenerated edges (sphere poles) cannot be filleted.
        if not static(BRep_Tool, "Degenerated")(as_edge(edge))
    }
    return sorted(found)


# Booleans live in booleans.py; re-exported for callers of ``ops``.
from .booleans import BOOLEANS, boolean  # noqa: E402,F401
