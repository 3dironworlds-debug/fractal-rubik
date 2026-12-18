"""Deterministic screen ray picking and face-swipe gestures. No GPU dependency.

The camera raycaster intentionally does not depend on PyGfx pick data. This
makes mouse gestures stable after a quarter-turn and independently testable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Iterable

from .geometry import LARGE_PITCH, PITCH, PIECE_HALF, STICKER_RISE
from .model import AXIS_INDEX, FractalRubik, MiniCube

V3 = tuple[float, float, float]
AXES: tuple[V3, V3, V3] = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
HALF_EXTENT = PITCH + PIECE_HALF + STICKER_RISE + 0.0001


def dot(a: Iterable[float], b: Iterable[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def plus(a: V3, b: V3) -> V3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def minus(a: V3, b: V3) -> V3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(v: V3, s: float) -> V3:
    return (v[0] * s, v[1] * s, v[2] * s)


def cross(a: V3, b: V3) -> V3:
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


def unit(v: V3) -> V3:
    length = math.sqrt(dot(v, v))
    if length < 1e-10:
        raise ValueError("Cannot normalize a zero-length vector")
    return mul(v, 1.0 / length)


@dataclass
class CameraRig:
    """Manual orbit/pan camera shared by renderer and CPU raycaster."""
    yaw: float = math.atan2(5.5, 6.8)
    pitch: float = math.atan2(4.7, math.hypot(5.5, 6.8))
    distance: float = math.sqrt(5.5**2 + 4.7**2 + 6.8**2)
    target: V3 = (0., 0., 0.)
    fov: float = 43.0
    width: float = 1280.0
    height: float = 800.0

    def basis(self) -> tuple[V3, V3, V3]:
        """Return screen-right, screen-up and viewing direction."""
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        right = (cy, 0., -sy)
        forward = (-cp * sy, -sp, -cp * cy)
        up = cross(right, forward)
        return right, up, forward

    def eye(self) -> V3:
        right, up, forward = self.basis()
        return minus(self.target, mul(forward, self.distance))

    def ray(self, x: float, y: float) -> tuple[V3, V3]:
        right, up, forward = self.basis()
        h = max(self.height, 1.0)
        aspect = max(self.width, 1.0) / h
        scale = math.tan(math.radians(self.fov) / 2)
        ndcx = (2 * x / max(self.width, 1.0) - 1) * aspect * scale
        ndcy = (1 - 2 * y / h) * scale
        direction = unit(plus(forward, plus(mul(right, ndcx), mul(up, ndcy))))
        return self.eye(), direction

    def orbit(self, dx: float, dy: float) -> None:
        self.yaw -= dx * 0.008
        self.pitch = max(-1.42, min(1.42, self.pitch + dy * 0.008))

    def pan(self, dx: float, dy: float) -> None:
        right, up, _ = self.basis()
        scale = 2 * self.distance * math.tan(math.radians(self.fov) / 2) / max(self.height, 1)
        self.target = plus(self.target, plus(mul(right, -dx * scale), mul(up, dy * scale)))

    def zoom(self, wheel_dy: float) -> None:
        self.distance = max(2.7, min(30.0, self.distance * math.exp(wheel_dy * 0.0016)))

    def reset(self) -> None:
        default = CameraRig()
        self.yaw, self.pitch, self.distance, self.target = default.yaw, default.pitch, default.distance, default.target


@dataclass(frozen=True)
class Hit:
    mini_id: int
    distance: float
    local_point: V3
    face_local: tuple[int, int, int]
    cubie: tuple[int, int, int]


def _component_in_local(v: V3, mini: MiniCube) -> V3:
    return tuple(dot(v, axis) for axis in mini.orientation)  # type: ignore[return-value]


def _ray_mini(eye: V3, direction: V3, mini: MiniCube) -> Hit | None:
    center: V3 = tuple(c * LARGE_PITCH for c in mini.slot)  # type: ignore[assignment]
    o = _component_in_local(minus(eye, center), mini)
    d = _component_in_local(direction, mini)
    t_enter = -float("inf")
    t_exit = float("inf")
    enter_face = (0, 0, 0)
    exit_face = (0, 0, 0)
    for i in range(3):
        if abs(d[i]) < 1e-10:
            if abs(o[i]) > HALF_EXTENT:
                return None
            continue
        ta = (-HALF_EXTENT - o[i]) / d[i]
        tb = (HALF_EXTENT - o[i]) / d[i]
        if ta < tb:
            n0, n1 = -1, 1
        else:
            ta, tb = tb, ta
            n0, n1 = 1, -1
        if ta > t_enter:
            t_enter = ta
            enter_face = tuple(n0 if j == i else 0 for j in range(3))
        if tb < t_exit:
            t_exit = tb
            exit_face = tuple(n1 if j == i else 0 for j in range(3))
        if t_enter > t_exit:
            return None
    if t_exit <= 0:
        return None
    if t_enter > 0:
        t, face = t_enter, enter_face
    else:
        t, face = t_exit, exit_face
    pt = plus(o, mul(d, t))
    cell = tuple(max(-1, min(1, round(component / PITCH))) for component in pt)
    return Hit(mini.ident, t, pt, face, cell)  # type: ignore[arg-type]


def pick_mini(model: FractalRubik, camera: CameraRig, x: float, y: float) -> Hit | None:
    eye, direction = camera.ray(x, y)
    hits = (_ray_mini(eye, direction, mini) for mini in model.minis)
    return min((hit for hit in hits if hit is not None), key=lambda hit: hit.distance, default=None)


@dataclass(frozen=True)
class TurnIntent:
    mode: str  # BIG or MINI
    ident: int
    axis: str
    layer: int
    direction: int

    def __post_init__(self) -> None:
        if (self.mode not in ("BIG", "MINI") or self.axis not in AXIS_INDEX or
                self.layer not in (-1, 0, 1) or self.direction not in (-1, 1) or
                type(self.ident) is not int or not 0 <= self.ident < 27):
            raise ValueError("Invalid quarter turn")


def _normal_in_world(mini: MiniCube, face_local: tuple[int, int, int]) -> V3:
    result: V3 = (0, 0, 0)
    for j, value in enumerate(face_local):
        result = plus(result, mul(mini.orientation[j], value))
    return result


def swipe_to_turn(model: FractalRubik, camera: CameraRig, hit: Hit,
                  dx: float, dy: float, mode: str, *, threshold: float = 16.0) -> TurnIntent | None:
    """Map a surface swipe to the quarter turn tangent to that face.

    For MINI, axes/layers are expressed in the selected mini's local basis;
    BIG uses the main cube's global axes/layers. Drag direction is derived
    from axis cross face normal and projected into actual camera screen axes.
    """
    if math.hypot(dx, dy) < threshold or mode not in ("BIG", "MINI"):
        return None
    mini = model.minis[hit.mini_id]
    world_face = _normal_in_world(mini, hit.face_local)
    right, up, _ = camera.basis()
    if mode == "BIG":
        normal_axis = max(range(3), key=lambda i: abs(world_face[i]))
        candidates = [(k, AXES[k], mini.slot[k]) for k in range(3) if k != normal_axis]
    else:
        normal_axis = next(i for i, n in enumerate(hit.face_local) if n)
        candidates = [(k, mini.orientation[k], hit.cubie[k])
                      for k in range(3) if k != normal_axis]
    best_score = 0.0
    chosen = None
    for i, axis_world, layer in candidates:
        tangent = cross(axis_world, world_face)
        screen = (dot(tangent, right), -dot(tangent, up))
        size = math.hypot(*screen)
        if size < 1e-7:
            continue
        score = (dx * screen[0] + dy * screen[1]) / size
        if abs(score) > abs(best_score):
            best_score = score
            chosen = (i, layer)
    if chosen is None or abs(best_score) < threshold * .55:
        return None
    i, layer = chosen
    return TurnIntent(mode, mini.ident, "xyz"[i], layer, 1 if best_score > 0 else -1)
