"""Frame-independent 90-degree rotations, independent of the renderer."""
from __future__ import annotations

from dataclasses import dataclass
import math

from .interaction import TurnIntent


def smoothstep(t: float) -> float:
    """Quintic ease-in/out: zero velocity and acceleration at endpoints."""
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6 - 15) + 10)


@dataclass
class TimedTurn:
    turn: TurnIntent
    started: float
    seconds: float = 0.28

    def __post_init__(self) -> None:
        if not 0.08 <= self.seconds <= 2.0:
            raise ValueError("Animation duration out of range")

    def sample(self, now: float) -> tuple[float, bool]:
        """Return a signed angle in radians and completion state."""
        t = (now - self.started) / self.seconds
        return self.turn.direction * (math.pi / 2) * smoothstep(t), t >= 1.0
