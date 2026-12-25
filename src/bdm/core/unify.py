# SPDX-License-Identifier: GPL-3.0-or-later
"""Clean-up shared by the solid operations: merge seams but keep imprints."""

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_SurfaceType
from OCP.GeomLib import GeomLib_IsPlanarSurface
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain

from .measure import require_valid
from .ocp import static
from .topology import EDGE, SOLID, Topology, explore


def solids_count(shape):
    return sum(1 for _ in explore(shape, SOLID))


def plane_of(face):
    """``(unit normal, offset)`` of a flat face (ignoring orientation), else None."""
    check = GeomLib_IsPlanarSurface(static(BRep_Tool, "Surface")(face), 1e-6)
    if not check.IsPlanar():
        return None
    plane = check.Plan()
    n, o = plane.Axis().Direction(), plane.Location()
    normal = (n.X(), n.Y(), n.Z())
    return normal, normal[0] * o.X() + normal[1] * o.Y() + normal[2] * o.Z()


def _curved_key(face):
    surface = BRepAdaptor_Surface(face)
    kind = surface.GetType()
    values = [int(kind)]
    if kind == GeomAbs_SurfaceType.GeomAbs_Cylinder:
        cylinder = surface.Cylinder()
        p, d = cylinder.Location(), cylinder.Axis().Direction()
        values += [p.X(), p.Y(), p.Z(), d.X(), d.Y(), d.Z(), cylinder.Radius()]
    elif kind == GeomAbs_SurfaceType.GeomAbs_Sphere:
        sphere = surface.Sphere()
        p = sphere.Location()
        values += [p.X(), p.Y(), p.Z(), sphere.Radius()]
    else:
        return None
    return tuple(round(v, 6) for v in values)


def same_surface(a, b):
    first, second = plane_of(a), plane_of(b)
    if first and second:
        dot = sum(x * y for x, y in zip(first[0], second[0]))
        return abs(abs(dot) - 1.0) < 1e-9 and abs(first[1] - dot * second[1]) < 1e-6
    if first or second:
        return False
    key = _curved_key(a)
    return key is not None and key == _curved_key(b)


def imprint_edges(shape):
    """Edges that split one surface into two faces (made on purpose by Imprint)."""
    topology = Topology(shape)
    owners = {}
    for index in range(topology.face_count):
        for edge in explore(topology.face(index), EDGE):
            owners.setdefault(topology.edge_id(edge), set()).add(index)
    return [
        topology.edge(edge)
        for edge, faces in owners.items()
        if len(faces) == 2 and same_surface(*(topology.face(f) for f in faces))
    ]


def unify(shape, keep=(), maker=None):
    """Merge coplanar faces and collinear edges, leaving ``keep`` edges alone."""
    tool = ShapeUpgrade_UnifySameDomain(shape, True, True, False)
    for edge in keep:
        tool.KeepShape(edge)
        if maker is not None:
            for piece in maker.Modified(edge):
                tool.KeepShape(piece)
    tool.Build()
    return tool.Shape()


def tidy(shape, label):
    """A compound holding one solid is stored as that solid; always validated."""
    solids = list(explore(shape, SOLID))
    if len(solids) == 1:
        shape = solids[0]
    return require_valid(shape, label)
