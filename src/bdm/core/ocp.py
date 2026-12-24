# SPDX-License-Identifier: GPL-3.0-or-later
"""The single place that absorbs OCP naming differences.

OCP 8 (OpenCASCADE 8) moved collection classes to ``OCP.collections`` and
removed the ``_s`` suffix from the ``TopoDS`` downcasts. Other static methods
are looked up with either spelling so a wheel change cannot break call sites.
"""

try:
    from OCP.collections import (
        IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as IndexedShapeMap,
    )
except ImportError:  # OCP 7.x
    from OCP.TopTools import TopTools_IndexedMapOfShape as IndexedShapeMap


try:
    from OCP.collections import List_TopoDS_Shape as ShapeList
except ImportError:  # OCP 7.x
    from OCP.TopTools import TopTools_ListOfShape as ShapeList


def static(owner, name):
    """Return static method ``name`` of ``owner`` with or without ``_s``."""
    func = getattr(owner, name + "_s", None)
    return func if func is not None else getattr(owner, name)


__all__ = ["IndexedShapeMap", "ShapeList", "static"]
