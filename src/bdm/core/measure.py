# SPDX-License-Identifier: GPL-3.0-or-later
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

from .errors import InvalidGeometryError, InvalidInputError
from .ocp import static


# Fixed-order integration (the default overload) is off by about 1% on the
# rational B-splines produced by non-uniform scaling, so integrate adaptively.
PRECISION = 1e-7


def volume(shape):
    props = GProp_GProps()
    static(BRepGProp, "VolumeProperties")(shape, props, PRECISION, False)
    return props.Mass()


def area(shape):
    props = GProp_GProps()
    static(BRepGProp, "SurfaceProperties")(shape, props)
    return props.Mass()


def edge_length(edge):
    props = GProp_GProps()
    static(BRepGProp, "LinearProperties")(edge, props)
    return props.Mass()


def is_valid(shape):
    return not shape.IsNull() and BRepCheck_Analyzer(shape).IsValid()


def require_valid(shape, what="The operation"):
    if not is_valid(shape):
        raise InvalidGeometryError(f"{what} produced invalid geometry")
    return shape


def bounds(shape):
    """Exact axis-aligned bounding box as ``(low, high)``."""
    box = Bnd_Box()
    static(BRepBndLib, "AddOptimal")(shape, box, False, False)
    if box.IsVoid():
        raise InvalidInputError("The shape is empty")
    low, high = box.CornerMin(), box.CornerMax()
    return (low.X(), low.Y(), low.Z()), (high.X(), high.Y(), high.Z())
