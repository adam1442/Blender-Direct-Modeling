# SPDX-License-Identifier: GPL-3.0-or-later
"""B-rep <-> string, for storage in .blend files.

Schema 2 (written): ``bdm2:<sha256 prefix>:<base64(zlib(binary BREP))>``
Schema 1 (read only): ``bdm1:<base64(zlib(ASCII BREP))>``

The checksum is verified before the bytes reach OpenCASCADE, so damaged data
raises a Python error instead of being parsed by the kernel.
"""

import base64
import binascii
import hashlib
import os
import tempfile
import zlib

from OCP.BinTools import BinTools
from OCP.BRep import BRep_Builder
from OCP.BRepTools import BRepTools
from OCP.TopoDS import TopoDS_Shape

from .errors import SerializationError
from .ocp import static

SCHEMA_VERSION = 2
_PREFIX_V1 = "bdm1:"
_PREFIX_V2 = "bdm2:"


def _digest(data):
    return hashlib.sha256(data).hexdigest()[:16]


def to_string(shape):
    if shape is None or shape.IsNull():
        raise SerializationError("Cannot store an empty shape")
    static(BRepTools, "Clean")(shape)  # drop display triangulation
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "shape.bin")
        if not static(BinTools, "Write")(shape, path):
            raise SerializationError("Could not serialize the shape")
        with open(path, "rb") as handle:
            data = handle.read()
    payload = base64.b64encode(zlib.compress(data, 6)).decode("ascii")
    return f"{_PREFIX_V2}{_digest(data)}:{payload}"


def _unpack(payload):
    try:
        return zlib.decompress(base64.b64decode(payload, validate=True))
    except (binascii.Error, zlib.error, ValueError) as exc:
        raise SerializationError("Stored B-rep data is corrupted") from exc


def from_string(text):
    if text.startswith(_PREFIX_V2):
        checksum, _, payload = text[len(_PREFIX_V2):].partition(":")
        data = _unpack(payload)
        if _digest(data) != checksum:
            raise SerializationError("Stored B-rep data is corrupted (checksum)")
        binary = True
    elif text.startswith(_PREFIX_V1):
        data = _unpack(text[len(_PREFIX_V1):])
        binary = False
    else:
        raise SerializationError("Unknown B-rep data format")

    shape = TopoDS_Shape()
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "shape.brep")
        with open(path, "wb") as handle:
            handle.write(data)
        try:
            if binary:
                ok = static(BinTools, "Read")(shape, path)
            else:
                ok = static(BRepTools, "Read")(shape, path, BRep_Builder())
        except Exception as exc:
            raise SerializationError("Stored B-rep data could not be read") from exc
    if not ok or shape.IsNull():
        raise SerializationError("Stored B-rep data could not be read")
    return shape
