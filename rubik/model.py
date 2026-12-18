"""Deterministic, rendering-independent two-level Rubik's cube model.

All 27 large-scale pieces are themselves full 3x3x3 twisty cubes.  Angles
are exact quarter-turns on integer coordinates, avoiding floating-point drift.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import random
from typing import Dict, List, Tuple

Vec = Tuple[int, int, int]
DIRECTIONS: tuple[Vec, ...] = (
    (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)
)
COLORS = {
    (1, 0, 0): "red",
    (-1, 0, 0): "orange",
    (0, 1, 0): "white",
    (0, -1, 0): "yellow",
    (0, 0, 1): "green",
    (0, 0, -1): "blue",
}
AXIS_INDEX = {"x": 0, "y": 1, "z": 2}
IDENTITY: tuple[Vec, Vec, Vec] = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def rotate_vec(v: Vec, axis: str, direction: int) -> Vec:
    """Rotate by direction * +90 degrees around the positive coordinate axis."""
    if axis not in AXIS_INDEX or direction not in (-1, 1):
        raise ValueError("axis must be x/y/z and direction must be -1/+1")
    x, y, z = v
    if axis == "x":
        return (x, -direction * z, direction * y)
    if axis == "y":
        return (direction * z, y, -direction * x)
    return (-direction * y, direction * x, z)


def _validate_vec(value: object, *, signed_unit: bool = False) -> Vec:
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        raise ValueError("Invalid coordinate")
    if any(type(v) is not int or v not in (-1, 0, 1) for v in value):
        raise ValueError("Coordinate components must be -1, 0, or 1")
    result: Vec = tuple(value)  # type: ignore[assignment]
    if signed_unit and result not in DIRECTIONS:
        raise ValueError("Not an axis direction")
    return result


@dataclass
class Cubie:
    pos: Vec
    stickers: Dict[Vec, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "pos": list(self.pos),
            "stickers": [{"normal": list(k), "color": v} for k, v in sorted(self.stickers.items())],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Cubie":
        pos = _validate_vec(data["pos"])
        stickers = {}
        for item in data["stickers"]:
            normal = _validate_vec(item["normal"], signed_unit=True)
            color = item["color"]
            if color not in COLORS.values() or normal in stickers:
                raise ValueError("Invalid sticker")
            if sum(p * n for p, n in zip(pos, normal)) != 1:
                raise ValueError("Sticker on non-exterior cubie face")
            stickers[normal] = color
        if len(stickers) != sum(c != 0 for c in pos):
            raise ValueError("Unexpected sticker count")
        return cls(pos, stickers)


@dataclass
class MiniCube:
    ident: int
    slot: Vec
    orientation: tuple[Vec, Vec, Vec] = IDENTITY
    cubies: List[Cubie] = field(default_factory=list)

    @classmethod
    def solved(cls, ident: int, slot: Vec) -> "MiniCube":
        cubies = [
            Cubie(
                (x, y, z),
                {normal: color for normal, color in COLORS.items()
                 if (normal[0] and x == normal[0])
                 or (normal[1] and y == normal[1])
                 or (normal[2] and z == normal[2])},
            )
            for z in (-1, 0, 1) for y in (-1, 0, 1) for x in (-1, 0, 1)
        ]
        return cls(ident, slot, IDENTITY, cubies)

    def turn(self, axis: str, layer: int, direction: int) -> None:
        if axis not in AXIS_INDEX or layer not in (-1, 0, 1):
            raise ValueError("Invalid axis or layer")
        rotate_vec((0, 0, 0), axis, direction)  # validates direction
        idx = AXIS_INDEX[axis]
        for cubie in self.cubies:
            if cubie.pos[idx] == layer:
                cubie.pos = rotate_vec(cubie.pos, axis, direction)
                cubie.stickers = {rotate_vec(n, axis, direction): c
                                  for n, c in cubie.stickers.items()}

    def as_dict(self) -> dict:
        return {
            "id": self.ident, "slot": list(self.slot),
            "orientation": [list(a) for a in self.orientation],
            "cubies": [c.as_dict() for c in self.cubies],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MiniCube":
        ident = data["id"]
        if type(ident) is not int or not 0 <= ident < 27:
            raise ValueError("Invalid mini cube id")
        slot = _validate_vec(data["slot"])
        axes = tuple(_validate_vec(x, signed_unit=True) for x in data["orientation"])
        if len(axes) != 3 or len(set(axes)) != 3:
            raise ValueError("Invalid orientation")
        # Only proper (right-handed) rotations are permitted, no mirror transforms.
        x, y, z = axes
        cross = (x[1]*y[2]-x[2]*y[1], x[2]*y[0]-x[0]*y[2], x[0]*y[1]-x[1]*y[0])
        if cross != z:
            raise ValueError("Mirrored orientation")
        cubies = [Cubie.from_dict(c) for c in data["cubies"]]
        if len(cubies) != 27 or len({c.pos for c in cubies}) != 27:
            raise ValueError("Invalid cubelet arrangement")
        from collections import Counter
        if Counter(color for c in cubies for color in c.stickers.values()) != Counter({color: 9 for color in COLORS.values()}):
            raise ValueError("Invalid sticker count")
        return cls(ident, slot, axes, cubies)


class FractalRubik:
    FORMAT = "fractal-rubik-stage1-v1"

    def __init__(self):
        self.minis: list[MiniCube] = [
            MiniCube.solved(i, (x, y, z))
            for i, (z, y, x) in enumerate(
                (z, y, x) for z in (-1, 0, 1)
                for y in (-1, 0, 1) for x in (-1, 0, 1)
            )
        ]

    def turn_large(self, axis: str, layer: int, direction: int) -> None:
        if axis not in AXIS_INDEX or layer not in (-1, 0, 1):
            raise ValueError("Invalid axis or layer")
        rotate_vec((0, 0, 0), axis, direction)
        idx = AXIS_INDEX[axis]
        for mini in self.minis:
            if mini.slot[idx] == layer:
                mini.slot = rotate_vec(mini.slot, axis, direction)
                mini.orientation = tuple(rotate_vec(b, axis, direction) for b in mini.orientation)  # type: ignore[assignment]

    def scramble(self, seed: int | None = None, count: int = 70) -> None:
        rng = random.Random(seed)
        for _ in range(count):
            axis = rng.choice("xyz")
            layer = rng.choice((-1, 0, 1))
            direction = rng.choice((-1, 1))
            if rng.random() < 0.35:
                self.turn_large(axis, layer, direction)
            else:
                rng.choice(self.minis).turn(axis, layer, direction)

    def as_dict(self) -> dict:
        return {"format": self.FORMAT, "minis": [m.as_dict() for m in self.minis]}

    @classmethod
    def from_dict(cls, data: dict) -> "FractalRubik":
        if data.get("format") != cls.FORMAT:
            raise ValueError("Unsupported save format")
        result = cls()
        result.minis = [MiniCube.from_dict(m) for m in data["minis"]]
        if (len(result.minis) != 27 or {m.ident for m in result.minis} != set(range(27))
            or len({m.slot for m in result.minis}) != 27):
            raise ValueError("Invalid large cube arrangement")
        result.minis.sort(key=lambda m: m.ident)
        return result
