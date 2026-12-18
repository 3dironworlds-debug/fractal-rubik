"""Stage 04 PyGfx/WebGPU viewer: on-canvas UI, timed/free challenge, visual win.

One mesh per mini-Rubik during idle. A MINI twist temporarily replaces that
mesh with exactly TWO meshes (9 cubies moving, 18 stationary), then restores
one merged mesh after the logical quarter turn has committed.
"""
from __future__ import annotations

import math
import time

from .animation import TimedTurn
from .geometry import HIGHLIGHT_WIDTH, LARGE_PITCH, make_mesh_data
from .interaction import (
    CameraRig, TurnIntent, cross, dot, minus, mul, pick_mini, plus, swipe_to_turn,
)
from .model import AXIS_INDEX, FractalRubik
from .history import MoveHistory, generate_scramble, whole_puzzle_scramble
from .progress import all_solved, large_is_solved, solved_mini_count
from .storage import save_game, load_game, save_session, load_session
from .gameplay import (GameSession, create_mixed_game, all_visually_solved,
                       big_visually_solved, mini_visual_solved_count,
                       format_clock, save_best, load_best)
from .hud import GameHud
from collections import deque

HELP = """
=============================================================================
 FRACTAL RUBIK | STAGE 04 | GRAPHICAL CONTROL + WIN + TIMER | PYGFX / WEBGPU
=============================================================================
 Choose a game mode by CLICKING a button: FREE = untimed, TIMED = stopwatch.
 The puzzle starts LEGALLY SCRAMBLED. Solve all 27 minis and six BIG faces.
 LEFT swipe colored sticker : animate a legal BIG/MINI layer quarter-turn
 RIGHT drag : orbit camera   MIDDLE drag : pan   WHEEL : zoom
 LEFT click a mini: select it; double click: switch BIG / MINI mode
 Click BIG / MINI, X/Y/Z, -1/0/+1, and rotate -90/+90 to turn with buttons.
 Click SHUFFLE to mix active or whole puzzle (FREE mode only).
 Click UNDO/REDO (FREE mode only), SAVE/LOAD, PAUSE/RESUME, NEW GAME.
 TIMED MODE: no undo, no extra shuffle, best time stored in saves/best_times.json.
 STOP QUEUE interrupts future turns but finishes the in-progress animation.
 Saves from P01/P02/P03 remain compatible; P04 session file is separate.
 Keyboard shortcuts from P03 remain optional; NO keyboard is needed to play.
=============================================================================
"""


def _orientation_quaternion(basis):
    """Convert 3 orthogonal columns (local axes in world coords) to xyzw quat."""
    m00, m10, m20 = basis[0]
    m01, m11, m21 = basis[1]
    m02, m12, m22 = basis[2]
    trace = m00 + m11 + m22
    if trace > 0:
        s = math.sqrt(trace + 1.0) * 2
        return ((m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, s * 0.25)
    if m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        return (s * .25, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s)
    if m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        return ((m01 + m10) / s, .25 * s, (m12 + m21) / s, (m02 - m20) / s)
    s = math.sqrt(1.0 + m22 - m00 - m11) * 2
    return ((m02 + m20) / s, (m12 + m21) / s, .25 * s, (m10 - m01) / s)


def _axis_quaternion(axis: str, angle: float):
    h = angle / 2
    xyz = [0., 0., 0.]
    xyz[AXIS_INDEX[axis]] = math.sin(h)
    return (*xyz, math.cos(h))


def _quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw*bx + ax*bw + ay*bz - az*by,
        aw*by - ax*bz + ay*bw + az*bx,
        aw*bz + ax*by - ay*bx + az*bw,
        aw*bw - ax*bx - ay*by - az*bz,
    )


def _rotate_position(pos, axis: str, angle: float):
    axis_vector = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))[AXIS_INDEX[axis]]
    c, s = math.cos(angle), math.sin(angle)
    return plus(plus(mul(pos, c), mul(cross(axis_vector, pos), s)),
                mul(axis_vector, dot(axis_vector, pos) * (1-c)))


class RubikWindow:
    def __init__(self):
        # Graphics imports are delayed: logic and gesture tests can run headless.
        import pygfx as gfx
        from rendercanvas.auto import RenderCanvas

        self.gfx = gfx
        self.rig = CameraRig()
        self.canvas = RenderCanvas(size=(1280, 800), max_fps=60,
                                   title="FRACTAL RUBIK | 0.4.3 | PyGfx + WebGPU")
        self.renderer = gfx.WgpuRenderer(self.canvas)
        self.scene = gfx.Scene()
        self.scene.add(gfx.Background.from_color("#080f1c", "#18263c"))
        self.scene.add(gfx.AmbientLight())
        key = gfx.DirectionalLight()
        key.local.position = (4, 7, 9)
        self.scene.add(key)
        fill = gfx.DirectionalLight()
        fill.local.position = (-6, 3, -5)
        self.scene.add(fill)

        self.camera = gfx.PerspectiveCamera(self.rig.fov,
                                            self.rig.width / self.rig.height,
                                            depth_range=(0.1, 100))
        self.apply_camera()
        self.material = gfx.MeshStandardMaterial(
            color_mode="vertex", roughness=0.38, metalness=0.04,
            side="front", pick_write=True,
        )
        self.model = FractalRubik()
        self.history = MoveHistory()
        self.session = GameSession()
        self.best = load_best()
        self._menu_preview = False
        self.hud = None
        self._queued_turns = deque()
        self._scramble_active = False
        self._pending_source = "normal"
        self.nodes = []
        for mini in self.model.minis:
            group = gfx.Group()
            mesh = gfx.Mesh(gfx.Geometry(**make_mesh_data(mini)), self.material)
            group.add(mesh)
            self.scene.add(group)
            self.nodes.append((group, mesh))

        self.highlight = gfx.BoxHelper(size=HIGHLIGHT_WIDTH, thickness=3,
                                       color="#ffd16f")
        self.selected = 26
        self.mode = "BIG"
        self.axis = "x"
        self.layer = 1
        self.turn_seconds = .28
        self.animation: TimedTurn | None = None
        self._animated_ids: list[int] = []
        self._mini_fragments = None
        self._drag = None
        self.nodes[self.selected][0].add(self.highlight)
        self.sync_all(rebuild=False)
        # Compatibility with CPU-only P03 mock renderers; production PyGfx 0.17
        # always has ScreenCoordsCamera, Text and plane_geometry.
        if hasattr(gfx, "ScreenCoordsCamera"):
            self.hud = GameHud(gfx, self)
        self._ui_pressed = None
        self.canvas.add_event_handler(
            self.on_canvas_event, "pointer_down", "pointer_move", "pointer_up",
            "double_click", "wheel", "key_down", "resize",
        )
        print(HELP)
        self.print_status()

    def apply_camera(self):
        self.camera.aspect = self.rig.width / max(self.rig.height, 1)
        self.camera.local.position = self.rig.eye()
        self.camera.show_pos(self.rig.target)
        self.canvas.request_draw()

    def update_title(self):
        solved_count = mini_visual_solved_count(self.model)
        big_solved = big_visually_solved(self.model)
        state = "ALL SOLVED" if big_solved and solved_count == 27 else ("BIG OK" if big_solved else "BIG MIXED")
        remaining = f" | SCRAMBLING {len(self._queued_turns)} left" if self._scramble_active else ""
        self.canvas.set_title(
            f"FRACTAL RUBIK | 0.4.3 | {self.mode} | Mini {self.selected+1:02d} "
            f"| {state} | Minis {solved_count}/27 | "
            f"Undo {len(self.history.past)} / Redo {len(self.history.future)} | "
            f"{self.axis.upper()}{self.layer:+d} | {round(self.turn_seconds*1000)}ms"
            f"{remaining} | {self.session.mode}:{self.session.phase} "
            f"| {self.display_time()} | PyGfx / WebGPU"
        )

    def print_status(self):
        mini = self.model.minis[self.selected]
        print(f"MODE={self.mode} | selected #{self.selected + 1:02d} "
              f"at {mini.slot} | axis={self.axis.upper()} layer={self.layer:+d} | "
              f"Undo={len(self.history.past)} Redo={len(self.history.future)} | "
              f"BIG solved={large_is_solved(self.model)} | "
              f"small Rubiks solved={solved_mini_count(self.model)}/27 | "
              f"all solved={all_solved(self.model)}")
        self.update_title()
        if self.hud is not None:
            self.hud.apply_state()

    def set_selection(self, ident: int):
        if ident != self.selected:
            self.nodes[self.selected][0].remove(self.highlight)
            self.selected = ident
            self.nodes[self.selected][0].add(self.highlight)
        self.print_status()
        self.canvas.request_draw()

    def sync_all(self, rebuild: bool):
        for i, mini in enumerate(self.model.minis):
            group, mesh = self.nodes[i]
            group.local.position = tuple(v * LARGE_PITCH for v in mini.slot)
            group.local.rotation = _orientation_quaternion(mini.orientation)
            if rebuild:
                mesh.geometry = self.gfx.Geometry(**make_mesh_data(mini))
        self.canvas.request_draw()

    def schedule_turn(self, intent: TurnIntent, *, source: str = "normal", from_queue: bool = False):
        """Animate one turn, then commit its model and history together."""
        if self.animation is not None or (self._scramble_active and not from_queue):
            return False
        if self._menu_preview or self.session.phase in ("paused", "won"):
            return False
        if self.session.mode == "timed" and source in ("undo", "redo"):
            return False
        if source not in ("normal", "undo", "redo"):
            raise ValueError("Unknown turn source")
        self._pending_source = source
        self.animation = TimedTurn(intent, time.perf_counter(), self.turn_seconds)
        if intent.mode == "BIG":
            idx = AXIS_INDEX[intent.axis]
            self._animated_ids = [m.ident for m in self.model.minis
                                  if m.slot[idx] == intent.layer]
        else:
            mini = self.model.minis[intent.ident]
            idx = AXIS_INDEX[intent.axis]
            selected = lambda c: c.pos[idx] == intent.layer
            stationary = lambda c: c.pos[idx] != intent.layer
            group, original = self.nodes[intent.ident]
            still = self.gfx.Mesh(self.gfx.Geometry(**make_mesh_data(mini, stationary)),
                                  self.material)
            rotating = self.gfx.Mesh(self.gfx.Geometry(**make_mesh_data(mini, selected)),
                                     self.material)
            pivot = self.gfx.Group()
            pivot.add(rotating)
            group.add(still)
            group.add(pivot)
            original.visible = False
            self._mini_fragments = (intent.ident, still, pivot)
        self.canvas.request_draw()
        print(f"Animated {intent.mode} {intent.axis.upper()} "
              f"layer={intent.layer:+d}, dir={intent.direction:+d}")
        return True

    def apply_animation(self, angle: float):
        intent = self.animation.turn
        if intent.mode == "BIG":
            q_delta = _axis_quaternion(intent.axis, angle)
            for ident in self._animated_ids:
                mini = self.model.minis[ident]
                group, _ = self.nodes[ident]
                start = tuple(v * LARGE_PITCH for v in mini.slot)
                group.local.position = _rotate_position(start, intent.axis, angle)
                group.local.rotation = _quat_mul(q_delta, _orientation_quaternion(mini.orientation))
        else:
            _, _, pivot = self._mini_fragments
            pivot.local.rotation = _axis_quaternion(intent.axis, angle)

    def finish_animation(self, commit: bool = True):
        if self.animation is None:
            return
        intent = self.animation.turn
        if intent.mode == "MINI":
            ident, still, pivot = self._mini_fragments
            group, mesh = self.nodes[ident]
            group.remove(still)
            group.remove(pivot)
            mesh.visible = True
            self._mini_fragments = None
            if commit:
                self.history.commit(self.model, intent, self._pending_source)
                mesh.geometry = self.gfx.Geometry(**make_mesh_data(self.model.minis[ident]))
        else:
            if commit:
                self.history.commit(self.model, intent, self._pending_source)
            self._animated_ids = []
        self.animation = None
        self.sync_all(rebuild=False)
        if commit and all_solved(self.model):
            print("*** ALL 28 RUBIK PUZZLES SOLVED IN CANONICAL STATE! ***")
        if commit and self.session.phase == 'playing' and not self._scramble_active:
            self.session.moves += 1
            if all_visually_solved(self.model) and self.session.finish():
                print('*** VICTORY: all 28 Rubiks have uniform faces! ***')
                if self.session.can_record:
                    if save_best(self.session.elapsed_before, self.session.moves):
                        self.best = load_best()
                        print('*** NEW BEST TIME ***')
                if self.hud is not None:
                    self.hud.announce('تبریک! روبیک‌ها حل شدند!')
        if self._scramble_active:
            if self._queued_turns:
                self._start_next_scramble()
            else:
                self._scramble_active = False
                print("Animated scramble complete. U = Undo, I = Redo.")
        self.update_title()
        if self.hud is not None:
            self.hud.apply_state()


    def _start_next_scramble(self):
        if self._scramble_active and self._queued_turns and self.animation is None:
            intent = self._queued_turns.popleft()
            self.schedule_turn(intent, from_queue=True)

    def start_animated_scramble(self):
        if self.animation is not None or self._scramble_active or self._menu_preview or self.session.phase in ('paused', 'won') or self.session.mode == 'timed':
            print("Scramble is available only during free play.")
            return
        turns = generate_scramble(self.mode, self.selected, 20)
        self._queued_turns = deque(turns)
        self._scramble_active = True
        print(f"Queued {len(turns)} animated {self.mode} turns; press P to stop remaining moves.")
        self._start_next_scramble()
        self.update_title()

    def scramble_everything(self):
        if self.animation is not None or self._scramble_active or self._menu_preview or self.session.phase in ('paused', 'won') or self.session.mode == 'timed':
            print("Full scramble is available only in free mode.")
            return
        moves = whole_puzzle_scramble(self.selected)
        count = self.history.commit_batch(self.model, moves)
        self.sync_all(rebuild=True)
        print(f"Full instant scramble: {count} valid turns across BIG and 27 MINIs. Undo is available.")
        self.print_status()

    def request_history_turn(self, source: str):
        if self.animation is not None or self._scramble_active or self._menu_preview or self.session.phase in ('paused', 'won') or self.session.mode == 'timed':
            print("Undo/Redo is disabled now (including ranked timer play).")
            return
        move = self.history.undo_intent() if source == "undo" else self.history.redo_intent()
        if move is None:
            print("Nothing to " + source + ".")
        elif self.schedule_turn(move, source=source):
            self.print_status()

    def on_canvas_event(self, event: dict):
        typ = event["event_type"]
        if typ == "resize":
            self.rig.width = max(1., float(event["width"]))
            self.rig.height = max(1., float(event["height"]))
            self.apply_camera()
            if self.hud is not None:
                self.hud.width, self.hud.height = self.rig.width, self.rig.height
                self.hud.rebuild()
        elif typ == "key_down":
            self.on_key(event)
        elif typ == "pointer_down":
            self.pointer_down(event)
        elif typ == "pointer_move":
            self.pointer_move(event)
        elif typ == "pointer_up":
            self.pointer_up(event)
        elif typ == "double_click":
            if (self.animation is None and event.get("button", 1) == 1
                    and not self._menu_preview and self.session.phase == 'playing'
                    and (self.hud is None or self.hud.pick(event['x'], event['y']) is None)):
                hit = pick_mini(self.model, self.rig, event["x"], event["y"])
                if hit is not None:
                    self.set_selection(hit.mini_id)
                    self.mode = "MINI" if self.mode == "BIG" else "BIG"
                    self.print_status()
        elif typ == "wheel":
            self.rig.zoom(float(event.get("dy", 0.)))
            self.apply_camera()

    def pointer_down(self, event: dict):
        button = event.get("button", 1)
        x, y = float(event["x"]), float(event["y"])
        modifiers = {str(m).lower() for m in event.get("modifiers", ())}
        self._ui_pressed = None
        if button == 1 and self.hud is not None:
            action = self.hud.pick(x, y)
            if action is not None:
                self._ui_pressed = action
                self._drag = None
                return
        kind = None
        hit = None
        if button == 2 or (button == 1 and "alt" in modifiers):
            kind = "orbit"
        elif button == 3 or (button == 1 and "shift" in modifiers):
            kind = "pan"
        elif button == 1:
            if self._menu_preview or self.session.phase in ('paused', 'won'):
                return
            if self.animation is None:
                hit = pick_mini(self.model, self.rig, x, y)
            if hit is None:
                kind = "orbit"
            else:
                self.set_selection(hit.mini_id)
                kind = "turn"
        if kind is not None:
            self._drag = {"button": button, "kind": kind, "start": (x, y),
                          "last": (x, y), "hit": hit}

    def pointer_move(self, event: dict):
        state = self._drag
        if state is None:
            return
        x, y = float(event["x"]), float(event["y"])
        last_x, last_y = state["last"]
        dx, dy = x-last_x, y-last_y
        state["last"] = (x, y)
        if state["kind"] == "orbit":
            self.rig.orbit(dx, dy)
            self.apply_camera()
        elif state["kind"] == "pan":
            self.rig.pan(dx, dy)
            self.apply_camera()
        elif state["kind"] == "turn" and self.animation is None:
            sx, sy = state["start"]
            intent = swipe_to_turn(self.model, self.rig, state["hit"],
                                   x-sx, y-sy, self.mode)
            if intent is not None and self.schedule_turn(intent):
                self.axis = intent.axis
                self.layer = intent.layer
                self.print_status()
                state["kind"] = "consumed"

    def pointer_up(self, event: dict):
        if self._ui_pressed is not None:
            action = self._ui_pressed
            self._ui_pressed = None
            if (event.get('button') == 1 and self.hud is not None
                    and self.hud.pick(float(event['x']), float(event['y'])) == action):
                self.handle_ui(action)
            return
        if self._drag is not None and event.get("button") == self._drag["button"]:
            self._drag = None

    def on_key(self, event: dict):
        key = str(event.get("key", "")).lower()
        modifiers = {str(m).lower() for m in event.get("modifiers", ())}
        if key in ("escape", "esc"):
            self.canvas.close()
            return
        if key == "f2" and self.hud is not None:
            self.handle_ui("language")
            return
        if key == "h":
            print(HELP)
            return
        if key == "v":
            self.print_status()
            return
        if key == "f":
            self.rig.reset()
            self.apply_camera()
            return
        if key in ("+", "=", "add", "numpadadd"):
            self.turn_seconds = max(.10, round(self.turn_seconds-.04, 2))
        elif key in ("-", "subtract", "numpadsubtract"):
            self.turn_seconds = min(.90, round(self.turn_seconds+.04, 2))
        elif key == "p" and self._scramble_active:
            self._queued_turns.clear()
            print("Remaining scramble moves cancelled; current turn will finish.")
            if self.animation is None:
                self._scramble_active = False
        elif key == "c" and "shift" in modifiers:
            self.scramble_everything()
        elif key == "c":
            self.start_animated_scramble()
        elif key == "u":
            self.request_history_turn("undo")
        elif key == "i":
            self.request_history_turn("redo")
        elif self.animation is not None or self._scramble_active:
            print("Turn in progress; finish it or press P to cancel queued scramble moves.")
            return
        elif key == "tab":
            self.mode = "MINI" if self.mode == "BIG" else "BIG"
        elif key in ("1", "2", "3"):
            self.layer = {"1": -1, "2": 0, "3": 1}[key]
        elif key in ("x", "y", "z"):
            self.axis = key
        elif key in ("q", "e"):
            direction = -1 if key == "q" else 1
            self.schedule_turn(TurnIntent(self.mode, self.selected,
                                          self.axis, self.layer, direction))
        elif key == "r" and self.session.mode != 'menu':
            self.start_new_game(self.session.mode)
            return
        elif key == "r":
            self.model = FractalRubik()
            self.history = MoveHistory()
            print("All 28 Rubiks reset; Undo/Redo history cleared. Saves preserved.")
            self.sync_all(rebuild=True)
        elif key == "l" and self.animation is None and not self._scramble_active:
            try:
                model, history, warning = load_game()
                self.model, self.history = model, history
                self.session, swarning = load_session(model)
                self._menu_preview = False
                if swarning:
                    print(swarning)
                print("Loaded saves/game_state.json (P01/P02/P03 compatible).")
                if warning:
                    print(warning)
                self.sync_all(rebuild=True)
            except Exception as exc:
                print(f"Load failed: {exc}")
                return
        elif key == "s" and self.animation is None and not self._scramble_active:
            try:
                save_game(self.model, self.history)
                save_session(self.model, self.session)
                print("Saved model to saves/game_state.json and history to saves/game_history.json")
            except Exception as exc:
                print(f"Save failed: {exc}")
        else:
            return
        self.print_status()
        self.canvas.request_draw()

    def visual_solved_count(self):
        return mini_visual_solved_count(self.model)

    def is_big_visual_solved(self):
        return big_visually_solved(self.model)

    def display_time(self):
        return format_clock(self.session.elapsed()) if self.session.mode == 'timed' else '—'

    def display_record(self):
        value = self.best.get('best_seconds')
        return format_clock(value) if value is not None else '—'

    def prepare_preview(self):
        """First launch displays a genuinely mixed puzzle behind the mode menu."""
        self.model = create_mixed_game()
        self.history = MoveHistory()
        self.session = GameSession()
        self._menu_preview = True
        self.sync_all(rebuild=True)
        if self.hud is not None:
            self.hud.announce('نوع بازی را انتخاب کنید')
        self.print_status()

    def start_new_game(self, mode):
        if self.animation is not None:
            return False
        if mode not in ('timed', 'free'):
            return False
        self.model = create_mixed_game()
        self.history = MoveHistory()     # No unscramble-by-undo cheat.
        self._queued_turns.clear()
        self._scramble_active = False
        self._menu_preview = False
        self.session.start(mode)
        self.mode = 'BIG'
        self.sync_all(rebuild=True)
        if self.hud is not None:
            self.hud.announce('بازی جدید شروع شد؛ رنگ‌ها را یکدست کنید!')
        self.print_status()
        return True

    def handle_ui(self, action: str) -> bool:
        """Single command dispatcher for every clickable in-game control."""
        if action == 'language' and self.hud is not None:
            try:
                self.hud.switch_language()
            except OSError as exc:
                print(f'Language preference could not be saved: {exc}')
                return False
            return True
        if action in ('start_timed', 'start_free'):
            return self.start_new_game('timed' if action == 'start_timed' else 'free')
        if action == 'restart':
            return self.start_new_game(self.session.mode) if self.session.mode != 'menu' else False
        if action == 'status':
            if self.hud is not None:
                self.hud.announce(f'کوچک‌های حل‌شده: {self.visual_solved_count()}/27')
            self.print_status()
            return True
        if action == 'help':
            if self.hud is not None:
                self.hud.help_open = not self.hud.help_open
                self.hud.announce('راهنما: ماوس چپ چرخش، راست دوربین، وسط جابه‌جایی')
            return True
        if action == 'camera':
            self.rig.reset(); self.apply_camera()
            return True
        if action == 'load' and self.animation is None and not self._scramble_active:
            try:
                model, history, warning = load_game()
                session, swarning = load_session(model)
                self.model, self.history, self.session = model, history, session
                self._menu_preview = False
                self.sync_all(rebuild=True)
                if self.hud is not None:
                    self.hud.announce('ذخیره بارگذاری شد؛ برای ادامه، مکث را بردارید')
                if warning or swarning:
                    print(warning or '', swarning or '')
                self.print_status()
                return True
            except Exception as exc:
                if self.hud is not None:
                    self.hud.announce('بارگذاری ناموفق بود؛ گزارش کنسول را بررسی کنید')
                print(f'Load failed: {exc}')
                return False
        if action == 'save' and self.animation is None and not self._scramble_active:
            try:
                save_game(self.model, self.history)
                save_session(self.model, self.session)
                if self.hud is not None:
                    self.hud.announce('بازی در پوشه saves ذخیره شد')
                return True
            except Exception as exc:
                if self.hud is not None:
                    self.hud.announce('ذخیره ناموفق بود؛ گزارش کنسول را بررسی کنید')
                print(f'Save failed: {exc}')
                return False
        if action == 'stop_queue':
            self.on_key({'key': 'p'}); return True
        if action == 'pause':
            if self.animation is not None or self._scramble_active:
                return False
            if self.session.phase == 'playing':
                done = self.session.pause()
            elif self.session.phase == 'paused':
                done = self.session.resume()
            else:
                done = False
            if done:
                self.print_status()
            return done
        if action in ('speed_faster','speed_slower'):
            self.turn_seconds = max(.10, self.turn_seconds-.04) if action == 'speed_faster' else min(.90, self.turn_seconds+.04)
            self.print_status(); return True
        if self.animation is not None or self._scramble_active or self._menu_preview or self.session.phase != 'playing':
            return False
        if action in ('big','mini'):
            self.mode = 'BIG' if action == 'big' else 'MINI'
        elif action.startswith('axis_') and action[-1] in 'xyz':
            self.axis = action[-1]
        elif action.startswith('layer_') and action[6:] in ('-1','0','1'):
            self.layer = int(action[6:])
        elif action in ('turn_neg','turn_pos'):
            return self.schedule_turn(TurnIntent(self.mode, self.selected, self.axis,
                                                  self.layer, -1 if action == 'turn_neg' else 1))
        elif action in ('undo','redo'):
            if self.session.mode == 'timed':
                if self.hud is not None:
                    self.hud.announce('در مسابقهٔ زمان‌دار بازگشت غیرفعال است')
                return False
            self.request_history_turn('undo' if action == 'undo' else 'redo')
        elif action == 'scramble_active':
            if self.session.mode != 'free':
                return False
            self.start_animated_scramble()
        elif action == 'scramble_all':
            if self.session.mode != 'free':
                return False
            self.scramble_everything()
            self.history = MoveHistory()  # Prevent cheat by undoing a fresh shuffle.
        else:
            return False
        self.print_status()
        return True

    def render(self):
        if self.animation is not None:
            angle, done = self.animation.sample(time.perf_counter())
            if done:
                self.finish_animation(commit=True)
            else:
                self.apply_animation(angle)
        if self.hud is not None:
            self.hud.apply_state()
            self.renderer.render(self.scene, self.camera, flush=False)
            self.renderer.render(self.hud.scene, self.hud.camera)
        else:
            self.renderer.render(self.scene, self.camera)
        if self.animation is not None or (self.session.mode == 'timed' and self.session.phase == 'playing'):
            self.canvas.request_draw()  # request next animation frame

    def run(self):
        self.prepare_preview()
        from rendercanvas.auto import loop
        self.canvas.request_draw(self.render)
        loop.run()


def start():
    RubikWindow().run()
