# SPDX-License-Identifier: GPL-3.0-or-later
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

from .errors import InvalidGeometryError
from .ocp import static


def volume(shape):
    props = GProp_GProps()
    static(BRepGProp, "VolumeProperties")(shape, props)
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
