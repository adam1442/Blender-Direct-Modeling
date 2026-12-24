# SPDX-License-Identifier: GPL-3.0-or-later
"""Solid primitives, centred on the origin with their axis along +Z."""

import math

from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox,
    BRepPrimAPI_MakeCone,
    BRepPrimAPI_MakeCylinder,
    BRepPrimAPI_MakeSphere,
    BRepPrimAPI_MakeTorus,
)
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from .errors import InvalidInputError, KernelError, OperationFailedError
from .measure import require_valid

MIN_SIZE = 1e-5


def _require_sizes(label, *sizes):
    if not all(math.isfinite(s) and s >= MIN_SIZE for s in sizes):
        raise InvalidInputError(f"{label} sizes must be at least {MIN_SIZE}")


def _build(label, factory):
    try:
        shape = factory().Shape()
    except Exception as exc:  # OCCT exceptions surface as generic exceptions
        if isinstance(exc, KernelError):
            raise
        raise OperationFailedError(f"{label} could not be built ({exc})") from exc
    return require_valid(shape, label)


def _axis(height):
    return gp_Ax2(gp_Pnt(0.0, 0.0, -height / 2.0), gp_Dir(0.0, 0.0, 1.0))


def make_box(width, depth, height):
    _require_sizes("Box", width, depth, height)
    corner = gp_Pnt(-width / 2.0, -depth / 2.0, -height / 2.0)
    return _build("Box", lambda: BRepPrimAPI_MakeBox(corner, width, depth, height))


def make_cylinder(radius, height):
    _require_sizes("Cylinder", radius, height)
    return _build("Cylinder", lambda: BRepPrimAPI_MakeCylinder(_axis(height), radius, height))


def make_sphere(radius):
    _require_sizes("Sphere", radius)
    return _build("Sphere", lambda: BRepPrimAPI_MakeSphere(radius))


def make_cone(radius1, radius2, height):
    """``radius1`` is the bottom radius. One of the two radii may be zero."""
    _require_sizes("Cone", height)
    radii = (radius1, radius2)
    if not all(math.isfinite(r) and (r == 0.0 or r >= MIN_SIZE) for r in radii):
        raise InvalidInputError(f"Cone radii must be zero or at least {MIN_SIZE}")
    if abs(radius1 - radius2) < MIN_SIZE:
        raise InvalidInputError("Cone radii must differ (use a cylinder instead)")
    return _build("Cone", lambda: BRepPrimAPI_MakeCone(_axis(height), radius1, radius2, height))


def make_torus(major, minor):
    _require_sizes("Torus", major, minor)
    if minor >= major - MIN_SIZE:
        raise InvalidInputError("Torus tube radius must be smaller than the ring radius")
    return _build("Torus", lambda: BRepPrimAPI_MakeTorus(major, minor))
