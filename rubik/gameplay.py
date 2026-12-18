"""Professional game-session rules, visual victory detection, and robust timing.

No renderer dependency. The final objective is six uniform *global* faces
AND all 27 minis having six uniform local faces. A rotated solved cube wins.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import math
import os
import time
from typing import Callable

from .model import FractalRubik, MiniCube, DIRECTIONS, AXIS_INDEX
from .history import whole_puzzle_scramble, apply_turn


def local_face_colors(mini: MiniCube, normal) -> list[str]:
    idx = next(i for i, d in enumerate(normal) if d)
    return [c.stickers[normal] for c in mini.cubies if c.pos[idx] == normal[idx]]


def mini_visually_solved(mini: MiniCube) -> bool:
    return all(len(set(local_face_colors(mini, normal))) == 1 for normal in DIRECTIONS)


def mini_visual_solved_count(model: FractalRubik) -> int:
    return sum(mini_visually_solved(mini) for mini in model.minis)


def global_face_colors(model: FractalRubik, direction) -> list[str]:
    """Return 81 outward stickers on the large Rubik's given world-normal."""
    idx = next(i for i, d in enumerate(direction) if d)
    result = []
    for mini in model.minis:
        if mini.slot[idx] != direction[idx]:
            continue
        # orientation tuple contains local x, y, z directions in world space.
        normal = tuple(sum(mini.orientation[i][j] * direction[j] for j in range(3))
                       for i in range(3))
        result.extend(local_face_colors(mini, normal))
    return result


def big_visually_solved(model: FractalRubik) -> bool:
    colors = []
    for direction in DIRECTIONS:
        values = global_face_colors(model, direction)
        if len(values) != 81 or len(set(values)) != 1:
            return False
        colors.append(values[0])
    return len(set(colors)) == 6


def all_visually_solved(model: FractalRubik) -> bool:
    return mini_visual_solved_count(model) == 27 and big_visually_solved(model)


def create_mixed_game(seed: int | None = None, *, big_turns: int = 24,
                      mini_turns: int = 7) -> FractalRubik:
    """A reachable legal scramble. No arbitrary recoloring or impossible states."""
    model = FractalRubik()
    for intent in whole_puzzle_scramble(seed=seed, big_turns=big_turns,
                                        mini_turns=mini_turns):
        apply_turn(model, intent)
    if all_visually_solved(model):
        raise RuntimeError("Generated scramble unexpectedly solved")
    return model


def format_clock(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hundredths = int(seconds * 100)
    minutes, hundredths = divmod(hundredths, 6000)
    whole, fraction = divmod(hundredths, 100)
    return f"{minutes:02d}:{whole:02d}.{fraction:02d}"


@dataclass
class GameSession:
    mode: str = "menu"       # menu | timed | free
    phase: str = "menu"      # menu | playing | paused | won
    elapsed_before: float = 0.0
    since: float | None = None
    moves: int = 0
    assisted: bool = False

    def start(self, mode: str, now: float | None = None) -> None:
        if mode not in ("timed", "free"):
            raise ValueError("mode must be timed or free")
        t = time.perf_counter() if now is None else now
        self.mode = mode
        self.phase = "playing"
        self.elapsed_before = 0.0
        self.since = t if mode == "timed" else None
        self.moves = 0
        self.assisted = False

    def elapsed(self, now: float | None = None) -> float:
        t = time.perf_counter() if now is None else now
        return self.elapsed_before + (max(0., t - self.since) if self.since is not None else 0.)

    def pause(self, now: float | None = None) -> bool:
        if self.phase != "playing":
            return False
        self.elapsed_before = self.elapsed(now)
        self.since = None
        self.phase = "paused"
        return True

    def resume(self, now: float | None = None) -> bool:
        if self.phase != "paused":
            return False
        self.phase = "playing"
        self.since = (time.perf_counter() if now is None else now) if self.mode == "timed" else None
        return True

    def finish(self, now: float | None = None) -> bool:
        if self.phase != "playing" or self.moves <= 0:
            return False
        self.elapsed_before = self.elapsed(now)
        self.since = None
        self.phase = "won"
        return True

    @property
    def can_record(self) -> bool:
        return self.phase == "won" and self.mode == "timed" and not self.assisted and self.moves > 0

    def as_dict(self, now: float | None = None) -> dict:
        # Always save paused to avoid counting downtime as game time.
        return {"format": "fractal-rubik-gameplay-v1", "mode": self.mode,
                "phase": "paused" if self.phase == "playing" else self.phase,
                "elapsed_seconds": self.elapsed(now), "moves": self.moves,
                "assisted": self.assisted}

    @classmethod
    def from_dict(cls, data: dict) -> "GameSession":
        if not isinstance(data, dict) or data.get("format") != "fractal-rubik-gameplay-v1":
            raise ValueError("Invalid gameplay session")
        mode, phase = data.get("mode"), data.get("phase")
        elapsed, moves = data.get("elapsed_seconds"), data.get("moves")
        if mode not in ("menu", "timed", "free") or phase not in ("menu", "paused", "won"):
            raise ValueError("Invalid session mode/phase")
        if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or not 0 <= elapsed <= 315360000:
            raise ValueError("Invalid elapsed time")
        if type(moves) is not int or not 0 <= moves <= 100000000:
            raise ValueError("Invalid moves")
        if type(data.get("assisted")) is not bool:
            raise ValueError("Invalid assisted flag")
        return cls(mode=mode, phase=phase, elapsed_before=float(elapsed), moves=moves,
                   assisted=data["assisted"])


DEFAULT_BEST = Path(__file__).resolve().parents[1] / 'saves' / 'best_times.json'


def load_best(path: Path = DEFAULT_BEST) -> dict:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('format') != 'fractal-rubik-records-v1':
            raise ValueError('Unknown record format')
        best = data.get('best_seconds')
        if best is None:
            return {'best_seconds': None, 'best_moves': None}
        if type(best) not in (int, float) or not math.isfinite(best) or best <= 0:
            raise ValueError('Invalid record')
        return {'best_seconds': float(best), 'best_moves': int(data.get('best_moves', 0))}
    except (OSError, ValueError, TypeError, AttributeError):
        return {'best_seconds': None, 'best_moves': None}


def save_best(seconds: float, moves: int, path: Path = DEFAULT_BEST) -> bool:
    if not math.isfinite(seconds) or seconds <= 0 or not isinstance(moves, int) or moves <= 0:
        return False
    path = Path(path)
    current = load_best(path)['best_seconds']
    if current is not None and seconds >= current:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    try:
        tmp.write_text(json.dumps({'format': 'fractal-rubik-records-v1',
                                   'best_seconds': seconds, 'best_moves': moves},
                                  ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return True
