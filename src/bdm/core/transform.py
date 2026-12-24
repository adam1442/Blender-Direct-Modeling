# SPDX-License-Identifier: GPL-3.0-or-later
"""The object transform rule.

B-rep coordinates are object-local; ``world = matrix_world @ local``.
Location, rotation and uniform scale stay on the Blender object. A kernel
operation converts world lengths with ``local_length``. Non-uniform scale must
first be baked into the B-rep with ``bake_scale`` and the object scale reset.
If Blender moves the mesh itself (Object > Apply), the bridge recovers that
affine map with ``fit_affine`` and applies it to the B-rep too.
"""

from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform, BRepBuilderAPI_Transform
from OCP.gp import gp_Ax2, gp_Dir, gp_GTrsf, gp_Pnt, gp_Trsf

from .errors import InvalidInputError, OperationFailedError
from .measure import require_valid

TOLERANCE = 1e-6


def is_uniform(scale):
    largest = max(abs(s) for s in scale)
    return all(abs(s - scale[0]) <= TOLERANCE * max(largest, 1.0) for s in scale)


def local_length(world_length, scale):
    if not is_uniform(scale) or abs(scale[0]) < TOLERANCE:
        raise InvalidInputError("Object scale is not uniform. Run 'Apply Scale' first")
    return world_length / abs(scale[0])


def bake_scale(shape, scale):
    """Return a new shape with ``scale`` (sx, sy, sz) applied to the geometry."""
    if any(abs(s) < TOLERANCE for s in scale):
        raise InvalidInputError("Cannot apply a zero scale")
    matrix = tuple(
        tuple(scale[r] if r == c else 0.0 for c in range(3)) for r in range(3)
    )
    return apply_affine(shape, matrix, (0.0, 0.0, 0.0), "Apply Scale")


def _determinant(m):
    return (
        m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
        - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
        + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
    )


def _is_similarity(matrix):
    """True if ``matrix`` is rotation/reflection times one scale factor."""
    columns = [[matrix[r][c] for r in range(3)] for c in range(3)]
    gram = [[sum(a * b for a, b in zip(u, v)) for v in columns] for u in columns]
    size = max(gram[i][i] for i in range(3))
    return all(
        abs(gram[i][j] - (gram[0][0] if i == j else 0.0)) <= 1e-5 * size
        for i in range(3)
        for j in range(3)
    )


def apply_affine(shape, matrix, translation, what="The transform"):
    """Return a new shape mapped by ``p -> matrix @ p + translation``.

    Rotation, translation, reflection and uniform scale keep analytic surfaces.
    Shear and non-uniform scale turn them into B-splines, which is unavoidable.
    """
    determinant = _determinant(matrix)
    if abs(determinant) < TOLERANCE**3:
        raise InvalidInputError(f"{what}: the transform is flat (zero scale)")
    try:
        if _is_similarity(matrix):
            trsf = gp_Trsf()
            trsf.SetValues(*[
                value
                for row in range(3)
                for value in (*matrix[row], translation[row])
            ])
            result = BRepBuilderAPI_Transform(shape, trsf, True).Shape()
        else:
            source = shape
            if determinant < 0:
                # Reflect rigidly first so that solids stay outward.
                mirror = gp_Trsf()
                mirror.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)))
                source = BRepBuilderAPI_Transform(shape, mirror, True).Shape()
                matrix = tuple((-row[0], row[1], row[2]) for row in matrix)
            general = gp_GTrsf()
            for row in range(3):
                for column in range(3):
                    general.SetValue(row + 1, column + 1, matrix[row][column])
                general.SetValue(row + 1, 4, translation[row])
            result = BRepBuilderAPI_GTransform(source, general, True).Shape()
    except Exception as exc:
        raise OperationFailedError(f"{what} failed ({exc})") from exc
    return require_valid(result, what)


def fit_affine(source, target):
    """Find ``(matrix, translation)`` mapping point list ``source`` onto ``target``.

    Returns None if no affine map fits to single precision, or if the points are
    flat so that the map is not unique.
    """
    count = len(source)
    if count != len(target) or count < 4:
        return None
    mean_s = [sum(p[i] for p in source) / count for i in range(3)]
    mean_t = [sum(p[i] for p in target) / count for i in range(3)]
    system = [[0.0] * 6 for _ in range(3)]  # [S^T S | S^T T]
    for p, q in zip(source, target):
        s = [p[i] - mean_s[i] for i in range(3)]
        t = [q[i] - mean_t[i] for i in range(3)]
        for row in range(3):
            for column in range(3):
                system[row][column] += s[row] * s[column]
                system[row][3 + column] += s[row] * t[column]
    scale = max(system[i][i] for i in range(3))
    for column in range(3):  # Gauss-Jordan with partial pivoting
        pivot = max(range(column, 3), key=lambda r: abs(system[r][column]))
        if abs(system[pivot][column]) <= 1e-10 * scale:
            return None
        system[column], system[pivot] = system[pivot], system[column]
        system[column] = [v / system[column][column] for v in system[column]]
        for row in range(3):
            if row != column:
                factor = system[row][column]
                system[row] = [a - factor * b for a, b in zip(system[row], system[column])]

    def snap(value):
        nearest = round(value)
        return float(nearest) if abs(value - nearest) < 1e-6 else value

    matrix = tuple(tuple(snap(system[c][3 + r]) for c in range(3)) for r in range(3))
    translation = tuple(
        snap(mean_t[r] - sum(matrix[r][c] * mean_s[c] for c in range(3)))
        for r in range(3)
    )
    extent = max(abs(q[i] - mean_t[i]) for q in target for i in range(3))
    magnitude = max(abs(v) for q in target for v in q)
    tolerance = 2e-5 * extent + 1e-6 * magnitude
    for p, q in zip(source, target):
        for r in range(3):
            mapped = sum(matrix[r][c] * p[c] for c in range(3)) + translation[r]
            if abs(mapped - q[r]) > tolerance:
                return None
    return matrix, translation
