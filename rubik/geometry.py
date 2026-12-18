"""CPU-only merged mesh construction: 27 pieces -> 1 mesh per mini-Rubik.

The geometry is generated independently of PyGfx for unit testing and easy
renderer replacement. Each face is two triangles with explicit flat normals.
"""
from __future__ import annotations

import numpy as np
from typing import Callable

from .model import MiniCube, Cubie, Vec, DIRECTIONS

PITCH = 0.324
PIECE_HALF = 0.146
STICKER_HALF = 0.123
STICKER_RISE = 0.002
LARGE_PITCH = 1.035
HIGHLIGHT_WIDTH = 0.99

RGB = {
    "red": (0.87, 0.18, 0.16, 1),
    "orange": (1.0, 0.52, 0.13, 1),
    "white": (0.94, 0.97, 1.0, 1),
    "yellow": (1.0, 0.86, 0.14, 1),
    "green": (0.07, 0.67, 0.29, 1),
    "blue": (0.10, 0.34, 0.88, 1),
}
BODY = (0.015, 0.021, 0.035, 1)

# Face tangent pairs chosen for a front-facing, CCW winding on all six sides.
TANGENTS: dict[Vec, tuple[Vec, Vec]] = {
    (1, 0, 0): ((0, 1, 0), (0, 0, 1)),
    (-1, 0, 0): ((0, 0, 1), (0, 1, 0)),
    (0, 1, 0): ((0, 0, 1), (1, 0, 0)),
    (0, -1, 0): ((1, 0, 0), (0, 0, 1)),
    (0, 0, 1): ((1, 0, 0), (0, 1, 0)),
    (0, 0, -1): ((0, 1, 0), (1, 0, 0)),
}


def make_mesh_data(mini: MiniCube, cubie_filter: Callable[[Cubie], bool] | None = None) -> dict[str, np.ndarray]:
    pos: list[tuple[float, float, float]] = []
    normals: list[Vec] = []
    colors: list[tuple[float, float, float, float]] = []
    tris: list[tuple[int, int, int]] = []

    def quad(center, normal: Vec, half: float, color):
        a, b = TANGENTS[normal]
        base = len(pos)
        for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pos.append(tuple(center[i] + half * (sa * a[i] + sb * b[i]) for i in range(3)))
            normals.append(normal)
            colors.append(color)
        tris.append((base, base + 1, base + 2))
        tris.append((base, base + 2, base + 3))

    for cubie in mini.cubies:
        if cubie_filter is not None and not cubie_filter(cubie):
            continue
        base = tuple(v * PITCH for v in cubie.pos)
        for normal in DIRECTIONS:
            face_center = tuple(base[i] + normal[i] * PIECE_HALF for i in range(3))
            quad(face_center, normal, PIECE_HALF, BODY)
            sticker = cubie.stickers.get(normal)
            if sticker:
                sticker_center = tuple(base[i] + normal[i] * (PIECE_HALF + STICKER_RISE)
                                       for i in range(3))
                quad(sticker_center, normal, STICKER_HALF, RGB[sticker])

    return {
        "positions": np.asarray(pos, dtype=np.float32),
        "normals": np.asarray(normals, dtype=np.float32),
        "colors": np.asarray(colors, dtype=np.float32),
        "indices": np.asarray(tris, dtype=np.uint32),
    }
