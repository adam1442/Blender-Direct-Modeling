# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelling operations. Each returns a new validated shape or raises."""

import math

from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet

from .document import OperationResult
from .errors import InvalidInputError, KernelError, OperationFailedError
from .measure import require_valid
from .naming import build_history
from .topology import Topology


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
