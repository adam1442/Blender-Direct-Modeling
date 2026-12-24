# SPDX-License-Identifier: GPL-3.0-or-later
import math

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt

from .errors import KernelError
from .measure import require_valid

MIN_SIZE = 1e-5


def make_box(width, depth, height):
    """Axis aligned solid box centred on the origin."""
    sizes = (width, depth, height)
    if not all(math.isfinite(s) and s >= MIN_SIZE for s in sizes):
        raise KernelError(f"Box sizes must be at least {MIN_SIZE}")
    corner = gp_Pnt(-width / 2.0, -depth / 2.0, -height / 2.0)
    shape = BRepPrimAPI_MakeBox(corner, width, depth, height).Shape()
    return require_valid(shape, "Box")
