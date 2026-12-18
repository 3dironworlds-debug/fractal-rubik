"""Undo/redo journal, reproducible shuffles, and backward-compatible metadata.

Model changes are applied only when a visual animation completes. An undo is
an exact inverse quarter-turn; a redo replays the original quarter-turn.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import random
from typing import Iterable

from .interaction import TurnIntent
from .model import FractalRubik

MAX_HISTORY = 5000


def inverse(turn: TurnIntent) -> TurnIntent:
    return TurnIntent(turn.mode, turn.ident, turn.axis, turn.layer, -turn.direction)


def apply_turn(model: FractalRubik, turn: TurnIntent) -> None:
    if turn.mode == "BIG":
        model.turn_large(turn.axis, turn.layer, turn.direction)
    else:
        model.minis[turn.ident].turn(turn.axis, turn.layer, turn.direction)


def generate_scramble(mode: str, ident: int, count: int, seed: int | None = None,
                      rng: random.Random | None = None) -> list[TurnIntent]:
    """Generate a deterministic sequence with no immediately repeated slice.

    All moves are valid model operations; 'BIG' moves turn a complete layer of
    nine small Rubiks, and 'MINI' moves turn a layer of nine cubies inside one.
    """
    if mode not in ("BIG", "MINI") or not 0 <= ident < 27:
        raise ValueError("Invalid scramble target")
    if type(count) is not int or not 1 <= count <= MAX_HISTORY:
        raise ValueError("Scramble count out of range")
    rand = rng if rng is not None else random.Random(seed)
    result: list[TurnIntent] = []
    previous = None
    for _ in range(count):
        options = [(axis, layer) for axis in "xyz" for layer in (-1, 0, 1)
                   if (axis, layer) != previous]
        axis, layer = rand.choice(options)
        direction = rand.choice((-1, 1))
        result.append(TurnIntent(mode, ident, axis, layer, direction))
        previous = axis, layer
    return result


def whole_puzzle_scramble(ident: int = 0, seed: int | None = None,
                          big_turns: int = 24, mini_turns: int = 7) -> list[TurnIntent]:
    """Instant mixed scramble of big cube and all 27 independent small cubes."""
    randomizer = random.Random(seed)
    result = generate_scramble("BIG", ident, big_turns, rng=randomizer)
    for i in range(27):
        result.extend(generate_scramble("MINI", i, mini_turns, rng=randomizer))
    return result


def _as_dict(turn: TurnIntent) -> dict:
    return {"mode": turn.mode, "ident": turn.ident,
            "axis": turn.axis, "layer": turn.layer, "direction": turn.direction}


def _from_dict(data: dict) -> TurnIntent:
    if not isinstance(data, dict) or set(data) != {"mode", "ident", "axis", "layer", "direction"}:
        raise ValueError("Invalid history entry keys")
    return TurnIntent(data["mode"], data["ident"], data["axis"],
                      data["layer"], data["direction"])


@dataclass
class MoveHistory:
    past: list[TurnIntent] = field(default_factory=list)
    future: list[TurnIntent] = field(default_factory=list)

    def can_undo(self) -> bool:
        return bool(self.past)

    def can_redo(self) -> bool:
        return bool(self.future)

    def undo_intent(self) -> TurnIntent | None:
        return inverse(self.past[-1]) if self.past else None

    def redo_intent(self) -> TurnIntent | None:
        return self.future[-1] if self.future else None

    def commit(self, model: FractalRubik, turn: TurnIntent,
               source: str = "normal") -> None:
        """Commit a completed turn, then advance its history atomically.

        The source is determined when the turn is scheduled. No history is
        changed during partial animation. Undo/redo are validated first.
        """
        if source == "normal":
            if len(self.past) >= MAX_HISTORY:
                # Keep the most recent moves to bound the sidecar save size.
                self.past.pop(0)
            apply_turn(model, turn)
            self.past.append(turn)
            self.future.clear()
        elif source == "undo":
            if not self.past or inverse(self.past[-1]) != turn:
                raise ValueError("Undo no longer matches history")
            apply_turn(model, turn)
            self.future.append(self.past.pop())
        elif source == "redo":
            if not self.future or self.future[-1] != turn:
                raise ValueError("Redo no longer matches history")
            apply_turn(model, turn)
            self.past.append(self.future.pop())
        else:
            raise ValueError("Unknown history source")

    def commit_batch(self, model: FractalRubik, moves: Iterable[TurnIntent]) -> int:
        """Apply instant scramble but retain full per-turn Undo history."""
        count = 0
        for move in moves:
            self.commit(model, move)
            count += 1
        return count

    def as_dict(self) -> dict:
        return {"format": "fractal-rubik-history-v1",
                "past": [_as_dict(m) for m in self.past],
                "future": [_as_dict(m) for m in self.future]}

    @classmethod
    def from_dict(cls, data: dict) -> "MoveHistory":
        if not isinstance(data, dict) or set(data) != {"format", "past", "future"}:
            raise ValueError("Invalid history metadata")
        if data["format"] != "fractal-rubik-history-v1":
            raise ValueError("Unknown history format")
        past, future = data["past"], data["future"]
        if (not isinstance(past, list) or not isinstance(future, list)
            or len(past) > MAX_HISTORY or len(future) > MAX_HISTORY):
            raise ValueError("Invalid history length")
        return cls([_from_dict(m) for m in past], [_from_dict(m) for m in future])
