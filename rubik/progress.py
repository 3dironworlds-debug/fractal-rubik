"""Exact solved-state checks for the two-level Rubik game.

A mini is solved when all of its stickers are on their initial local faces.
The large puzzle is *exactly* solved when each numbered mini occupies its
initial slot with its initial orientation. This deliberately distinguishes an
arbitrarily reoriented large cube from the canonical starting arrangement.
"""
from __future__ import annotations

from .model import COLORS, IDENTITY, Cubie, FractalRubik, MiniCube


def expected_stickers(position: tuple[int, int, int]) -> dict:
    return {normal: color for normal, color in COLORS.items()
            if any(p == n and n != 0 for p, n in zip(position, normal))}


def mini_is_solved(mini: MiniCube) -> bool:
    return all(c.stickers == expected_stickers(c.pos) for c in mini.cubies)


def large_is_solved(model: FractalRubik) -> bool:
    return all(
        m.slot == (m.ident % 3 - 1, (m.ident // 3) % 3 - 1, m.ident // 9 - 1)
        and m.orientation == IDENTITY
        for m in model.minis
    )


def solved_mini_count(model: FractalRubik) -> int:
    return sum(mini_is_solved(m) for m in model.minis)


def all_solved(model: FractalRubik) -> bool:
    return large_is_solved(model) and solved_mini_count(model) == 27
