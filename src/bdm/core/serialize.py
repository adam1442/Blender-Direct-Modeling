# SPDX-License-Identifier: GPL-3.0-or-later
"""B-rep <-> ASCII string (BREP format, zlib, base64) for storage in .blend files."""

import base64
import binascii
import os
import tempfile
import zlib

from OCP.BRep import BRep_Builder
from OCP.BRepTools import BRepTools
from OCP.TopoDS import TopoDS_Shape

from .errors import KernelError
from .ocp import static

PREFIX = "bdm1:"


def to_string(shape):
    static(BRepTools, "Clean")(shape)  # drop display triangulation
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "shape.brep")
        if not static(BRepTools, "Write")(shape, path):
            raise KernelError("Could not serialize the shape")
        with open(path, "rb") as handle:
            data = handle.read()
    return PREFIX + base64.b64encode(zlib.compress(data, 6)).decode("ascii")


def from_string(text):
    if not text.startswith(PREFIX):
        raise KernelError("Unknown B-rep data format")
    try:
        data = zlib.decompress(base64.b64decode(text[len(PREFIX):], validate=True))
    except (binascii.Error, zlib.error, ValueError) as exc:
        raise KernelError("Stored B-rep data is corrupted") from exc
    shape = TopoDS_Shape()
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "shape.brep")
        with open(path, "wb") as handle:
            handle.write(data)
        ok = static(BRepTools, "Read")(shape, path, BRep_Builder())
    if not ok or shape.IsNull():
        raise KernelError("Stored B-rep data could not be read")
    return shape
