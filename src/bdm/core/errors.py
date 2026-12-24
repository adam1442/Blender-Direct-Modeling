# SPDX-License-Identifier: GPL-3.0-or-later
"""Typed kernel errors. Every message is safe to show to the user."""


class KernelError(Exception):
    """Base class: a geometry operation failed."""


class InvalidInputError(KernelError):
    """The parameters or the selection cannot be used."""


class OperationFailedError(KernelError):
    """OpenCASCADE could not build a result."""


class InvalidGeometryError(KernelError):
    """A result was built but BRepCheck_Analyzer rejects it."""


class SerializationError(KernelError):
    """Stored B-rep data is missing, unknown or corrupted."""


class TopologyError(KernelError):
    """A face, edge, vertex or body id does not exist."""
