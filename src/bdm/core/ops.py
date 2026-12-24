# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelling operations. Each returns a new validated shape or raises."""

import math

from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet

from .errors import KernelError
from .measure import require_valid
from .topology import Topology


def fillet_edges(shape, edge_ids, radius):
    if not math.isfinite(radius) or radius <= 0.0:
        raise KernelError("Fillet radius must be greater than zero")
    ids = sorted(set(edge_ids))
    if not ids:
        raise KernelError("Select at least one edge to fillet")
    topology = Topology(shape)
    edges = [topology.edge(i) for i in ids]
    try:
        maker = BRepFilletAPI_MakeFillet(shape)
        for edge in edges:
            maker.Add(radius, edge)
        maker.Build()
        if not maker.IsDone():
            raise KernelError("Fillet failed: try a smaller radius")
        result = maker.Shape()
    except KernelError:
        raise
    except Exception as exc:  # OCCT exceptions surface as generic exceptions
        raise KernelError(f"Fillet failed: try a smaller radius ({exc})") from exc
    return require_valid(result, "Fillet")
