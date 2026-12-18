"""Simulate PyGfx object graph to exercise Stage-02 animation lifecycle.

This tests CPU-to-scene orchestration, not actual native GPU drawing.
"""
from __future__ import annotations

import math
import sys
import types
import unittest
from unittest.mock import patch

from rubik.interaction import TurnIntent
from rubik.view import RubikWindow


class Transform:
    def __init__(self):
        self.position = (0., 0., 0.)
        self.rotation = (0., 0., 0., 1.)


class Node:
    def __init__(self, *args, **kwargs):
        self.local = Transform()
        self.children = []
        self.visible = True
        self.geometry = args[0] if args else None

    def add(self, child):
        assert child not in self.children
        self.children.append(child)

    def remove(self, child):
        self.children.remove(child)

    @staticmethod
    def from_color(*args):
        return Node()

    def show_pos(self, *args):
        pass


class Canvas:
    def __init__(self, *args, **kwargs):
        self.title = kwargs.get('title')
        self.draws = 0
        self.registered_events = []

    def request_draw(self, *args):
        self.draws += 1

    def add_event_handler(self, callback, *events):
        self.registered_events.extend(events)

    def set_title(self, s):
        self.title = s

    def close(self):
        pass


class Renderer:
    def __init__(self, *args):
        self.calls = 0

    def render(self, *args):
        self.calls += 1


class RenderLifecycleTests(unittest.TestCase):
    def setUp(self):
        gfx = types.ModuleType('pygfx')
        for name in ('Scene', 'Group', 'Mesh', 'Geometry', 'Background',
                     'DirectionalLight', 'AmbientLight', 'PerspectiveCamera',
                     'MeshStandardMaterial', 'BoxHelper'):
            setattr(gfx, name, Node)
        gfx.WgpuRenderer = Renderer
        rendercanvas = types.ModuleType('rendercanvas')
        auto = types.ModuleType('rendercanvas.auto')
        auto.RenderCanvas = Canvas
        rendercanvas.auto = auto
        self.mock_modules = patch.dict(sys.modules, {'pygfx': gfx,
                                                    'rendercanvas': rendercanvas,
                                                    'rendercanvas.auto': auto})
        self.mock_modules.start()
        self.addCleanup(self.mock_modules.stop)
        self.app = RubikWindow()

    def test_initial_scene_has_27_merged_minis(self):
        self.assertEqual(len(self.app.nodes), 27)
        self.assertEqual(sum(len(m.cubies) for m in self.app.model.minis), 729)
        for group, mesh in self.app.nodes:
            self.assertIn(mesh, group.children)
        self.assertIn('pointer_move', self.app.canvas.registered_events)
        self.assertIn('key_down', self.app.canvas.registered_events)

    def _advance_animation_to_completion(self):
        self.app.animation.started = 0.
        with patch('rubik.view.time.perf_counter', return_value=10.):
            self.app.render()

    def test_big_turn_animates_no_mutation_until_finish(self):
        before = self.app.model.as_dict()
        turn = TurnIntent('BIG', 26, 'y', 1, 1)
        self.assertTrue(self.app.schedule_turn(turn))
        self.assertEqual(before, self.app.model.as_dict())
        self.assertEqual(len(self.app._animated_ids), 9)
        self.assertFalse(self.app.schedule_turn(turn))
        self.app.apply_animation(math.pi/4)
        self.assertNotEqual(self.app.nodes[26][0].local.position,
                            (1.035, 1.035, 1.035))
        self._advance_animation_to_completion()
        self.assertIsNone(self.app.animation)
        self.assertNotEqual(before, self.app.model.as_dict())
        for group, mesh in self.app.nodes:
            self.assertTrue(mesh.visible)

    def test_small_turn_splits_mesh_and_restores(self):
        selected = 26
        before = self.app.model.as_dict()
        turn = TurnIntent('MINI', selected, 'z', 1, 1)
        self.assertTrue(self.app.schedule_turn(turn))
        group, mesh = self.app.nodes[selected]
        self.assertFalse(mesh.visible)
        self.assertEqual(len(group.children), 4)  # original + helper + 2 transient
        self.assertEqual(before, self.app.model.as_dict())
        self.app.apply_animation(math.pi/3)
        self._advance_animation_to_completion()
        self.assertTrue(mesh.visible)
        self.assertEqual(len(group.children), 2)
        self.assertNotEqual(before, self.app.model.as_dict())
        self.assertIsNone(self.app._mini_fragments)

    def test_raw_canvas_swipe_turn_and_mouse_orbit(self):
        # Look straight along +Z, then swipe front sticker right.
        self.app.rig.yaw = 0.
        self.app.rig.pitch = 0.
        self.app.rig.distance = 10.
        self.app.apply_camera()
        self.app.on_canvas_event({'event_type': 'pointer_down', 'button': 1,
                                  'x': 640, 'y': 400, 'modifiers': ()})
        self.assertEqual(self.app.selected, 22)
        self.app.on_canvas_event({'event_type': 'pointer_move', 'x': 700, 'y': 400})
        self.assertEqual(self.app.animation.turn.axis, 'y')
        self.assertEqual(self.app.animation.turn.mode, 'BIG')
        self.app.on_canvas_event({'event_type': 'pointer_up', 'button': 1, 'x': 700, 'y': 400})
        self._advance_animation_to_completion()
        self.app.on_canvas_event({'event_type': 'pointer_down', 'button': 2,
                                  'x': 600, 'y': 300, 'modifiers': ()})
        self.app.on_canvas_event({'event_type': 'pointer_move', 'x': 650, 'y': 300})
        self.assertNotEqual(self.app.rig.yaw, 0.)
        self.app.on_canvas_event({'event_type': 'pointer_up', 'button': 2, 'x': 650, 'y': 300})

    def test_partial_render_keeps_model_stable_until_final_frame(self):
        before = self.app.model.as_dict()
        self.app.schedule_turn(TurnIntent('BIG', 26, 'z', 1, -1))
        self.app.animation.started = 2.0
        initial_draws = self.app.canvas.draws
        with patch('rubik.view.time.perf_counter', return_value=2.14):
            self.app.render()
        self.assertEqual(self.app.model.as_dict(), before)
        self.assertIsNotNone(self.app.animation)
        self.assertGreater(self.app.canvas.draws, initial_draws)
        self.assertEqual(self.app.renderer.calls, 1)
        with patch('rubik.view.time.perf_counter', return_value=2.30):
            self.app.render()
        self.assertIsNone(self.app.animation)
        self.assertNotEqual(self.app.model.as_dict(), before)

    def test_mouse_mini_swipe_changes_only_selected_subpuzzle(self):
        self.app.rig.yaw = 0.
        self.app.rig.pitch = 0.
        self.app.rig.distance = 10.
        self.app.apply_camera()
        self.app.mode = 'MINI'
        self.app.on_canvas_event({'event_type': 'pointer_down', 'button': 1,
                                  'x': 640, 'y': 400, 'modifiers': ()})
        ident = self.app.selected
        before = [m.as_dict() for m in self.app.model.minis]
        self.app.on_canvas_event({'event_type': 'pointer_move', 'x': 680, 'y': 400})
        self.app.on_canvas_event({'event_type': 'pointer_up', 'button': 1, 'x': 680, 'y': 400})
        self.assertEqual(self.app.animation.turn.mode, 'MINI')
        self._advance_animation_to_completion()
        for i, mini in enumerate(self.app.model.minis):
            if i != ident:
                self.assertEqual(mini.as_dict(), before[i])
            else:
                self.assertNotEqual(mini.as_dict(), before[i])

    def test_save_and_reset_during_turn_are_safe(self):
        self.assertTrue(self.app.schedule_turn(TurnIntent('BIG', 26, 'x', -1, 1)))
        before = self.app.model.as_dict()
        self.app.on_key({'key': 'r'})
        self.assertEqual(before, self.app.model.as_dict())
        self._advance_animation_to_completion()
        self.app.on_key({'key': 'r'})
        from rubik.model import FractalRubik
        self.assertEqual(self.app.model.as_dict(), FractalRubik().as_dict())


if __name__ == '__main__':
    unittest.main()
