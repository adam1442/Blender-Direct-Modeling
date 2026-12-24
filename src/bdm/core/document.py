# SPDX-License-Identifier: GPL-3.0-or-later
"""Immutable document model: bodies, construction planes, operation results.

A Body holds its serialized B-rep, not a live TopoDS_Shape, because OCCT
handles are mutable. ``Body.shape()`` returns a fresh copy every time.
"""

import math
import uuid
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any, Optional

from . import serialize
from .errors import InvalidInputError, TopologyError
from .topology import EDGE, FACE, SOLID, explore


class BodyKind(str, Enum):
    SOLID = "solid"
    SHEET = "sheet"
    WIRE = "wire"


def classify(shape):
    """Kind of a shape. Mixed compounds report their highest dimension."""
    for enum, kind in ((SOLID, BodyKind.SOLID), (FACE, BodyKind.SHEET), (EDGE, BodyKind.WIRE)):
        if next(explore(shape, enum), None) is not None:
            return kind
    raise InvalidInputError("The shape has no solid, face or edge")


def new_id():
    return uuid.uuid4().hex


def derived_id(old_id, salt):
    """Stable id for a copy, so that undo and redo reproduce the same value."""
    return uuid.uuid5(uuid.NAMESPACE_OID, f"{old_id}:{salt}").hex


@dataclass(frozen=True)
class Body:
    id: str
    name: str
    kind: BodyKind
    data: str

    @classmethod
    def from_shape(cls, shape, name, body_id=None):
        return cls(body_id or new_id(), name, classify(shape), serialize.to_string(shape))

    def shape(self):
        return serialize.from_string(self.data)


def _unit(vector, label):
    length = math.sqrt(sum(c * c for c in vector))
    if not math.isfinite(length) or length < 1e-9:
        raise InvalidInputError(f"{label} must not be zero")
    return tuple(c / length for c in vector)


@dataclass(frozen=True)
class ConstructionPlane:
    id: str
    name: str
    origin: tuple
    normal: tuple
    x_axis: tuple

    @classmethod
    def create(cls, name, origin, normal, x_axis, plane_id=None):
        n = _unit(normal, "The plane normal")
        dot = sum(a * b for a, b in zip(x_axis, n))
        x = _unit(tuple(a - dot * b for a, b in zip(x_axis, n)), "The plane X axis")
        return cls(plane_id or new_id(), name, tuple(origin), n, x)

    @property
    def y_axis(self):
        n, x = self.normal, self.x_axis
        return (
            n[1] * x[2] - n[2] * x[1],
            n[2] * x[0] - n[0] * x[2],
            n[0] * x[1] - n[1] * x[0],
        )


WORLD_PLANES = (
    ConstructionPlane.create("XY", (0, 0, 0), (0, 0, 1), (1, 0, 0), "world-xy"),
    ConstructionPlane.create("XZ", (0, 0, 0), (0, -1, 0), (1, 0, 0), "world-xz"),
    ConstructionPlane.create("YZ", (0, 0, 0), (1, 0, 0), (0, 1, 0), "world-yz"),
)


@dataclass(frozen=True)
class OperationResult:
    shape: Any
    history: Optional[Any] = None  # naming.History


@dataclass(frozen=True)
class Document:
    """Every change returns a new Document; the old one stays valid."""

    bodies: tuple = ()
    planes: tuple = WORLD_PLANES

    def body(self, body_id):
        for body in self.bodies:
            if body.id == body_id:
                return body
        raise TopologyError(f"Body {body_id} does not exist")

    def add_body(self, body):
        if any(existing.id == body.id for existing in self.bodies):
            raise InvalidInputError(f"Duplicate body id {body.id}")
        return replace(self, bodies=self.bodies + (body,))

    def replace_body(self, body):
        self.body(body.id)
        return replace(self, bodies=tuple(body if b.id == body.id else b for b in self.bodies))

    def remove_body(self, body_id):
        self.body(body_id)
        return replace(self, bodies=tuple(b for b in self.bodies if b.id != body_id))

    def add_plane(self, plane):
        return replace(self, planes=self.planes + (plane,))
