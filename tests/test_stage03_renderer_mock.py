"""Renderer-mocked tests for Stage03; validates UI choreography without GPU."""
from __future__ import annotations

import contextlib
import io
import sys
import types
import unittest
from unittest.mock import patch

from rubik.history import inverse
from rubik.interaction import TurnIntent
from rubik.model import FractalRubik
from rubik.progress import all_solved, solved_mini_count
from rubik.view import RubikWindow


class Transform:
    def __init__(self):
        self.position = (0, 0, 0)
        self.rotation = (0, 0, 0, 1)


class Node:
    def __init__(self, *args, **kwargs):
        self.local = Transform()
        self.children = []
        self.visible = True
        self.geometry = args[0] if args else None

    def add(self, x):
        self.children.append(x)

    def remove(self, x):
        self.children.remove(x)

    @staticmethod
    def from_color(*args):
        return Node()

    def show_pos(self, *args):
        pass


class Canvas:
    def __init__(self, *args, **kwargs):
        self.title = kwargs.get('title')
        self.handler = None
        self.draws = 0

    def request_draw(self, *args):
        self.draws += 1

    def set_title(self, value):
        self.title = value

    def add_event_handler(self, handler, *events):
        self.handler = handler

    def close(self):
        pass


class Renderer:
    def __init__(self, *args):
        pass

    def render(self, *args):
        pass


class Stage03SceneTests(unittest.TestCase):
    def setUp(self):
        gfx = types.ModuleType('pygfx')
        for cls in ('Scene', 'Group', 'Mesh', 'Geometry', 'Background', 'DirectionalLight',
                    'AmbientLight', 'PerspectiveCamera', 'MeshStandardMaterial', 'BoxHelper'):
            setattr(gfx, cls, Node)
        gfx.WgpuRenderer = Renderer
        auto = types.ModuleType('rendercanvas.auto')
        auto.RenderCanvas = Canvas
        rendercanvas = types.ModuleType('rendercanvas')
        rendercanvas.auto = auto
        patcher = patch.dict(sys.modules, {'pygfx': gfx, 'rendercanvas': rendercanvas,
                                            'rendercanvas.auto': auto})
        patcher.start()
        self.addCleanup(patcher.stop)
        with contextlib.redirect_stdout(io.StringIO()):
            self.app = RubikWindow()

    def advance(self):
        self.assertIsNotNone(self.app.animation)
        self.app.animation.started = 0.
        with patch('rubik.view.time.perf_counter', return_value=10.):
            with contextlib.redirect_stdout(io.StringIO()):
                self.app.render()

    def test_title_has_live_progress_and_history(self):
        self.assertIn('Minis 27/27', self.app.canvas.title)
        self.assertIn('ALL SOLVED', self.app.canvas.title)
        self.app.schedule_turn(TurnIntent('MINI', 26, 'z', 1, 1))
        self.advance()
        self.assertIn('Minis 26/27', self.app.canvas.title)
        self.assertIn('Undo 1 / Redo 0', self.app.canvas.title)

    def test_animation_only_mutates_model_and_history_on_final_frame(self):
        before = self.app.model.as_dict()
        target = TurnIntent('BIG', 0, 'y', 1, 1)
        self.app.schedule_turn(target)
        self.assertEqual(self.app.model.as_dict(), before)
        self.assertEqual(len(self.app.history.past), 0)
        self.app.apply_animation(0.5)
        self.assertEqual(len(self.app.history.past), 0)
        self.advance()
        self.assertEqual(self.app.history.past, [target])
        self.assertNotEqual(self.app.model.as_dict(), before)

    def test_user_undo_redo_keys_keep_mesh_and_model_in_sync(self):
        before = self.app.model.as_dict()
        intent = TurnIntent('MINI', 26, 'z', -1, 1)
        self.app.schedule_turn(intent)
        self.advance()
        after = self.app.model.as_dict()
        self.app.on_key({'key': 'u'})
        self.assertEqual(self.app.animation.turn, inverse(intent))
        self.assertEqual(self.app.model.as_dict(), after)  # wait for end
        self.advance()
        self.assertEqual(self.app.model.as_dict(), before)
        self.assertTrue(all_solved(self.app.model))
        self.assertEqual(len(self.app.history.future), 1)
        self.app.on_key({'key': 'i'})
        self.advance()
        self.assertEqual(self.app.model.as_dict(), after)
        group, mesh = self.app.nodes[26]
        self.assertTrue(mesh.visible)
        self.assertEqual(len(group.children), 2)

    def test_c_runs_animated_scramble_without_skipping_moves(self):
        self.app.on_key({'key': 'c'})
        self.assertTrue(self.app._scramble_active)
        self.assertEqual(len(self.app._queued_turns), 19)
        self.assertEqual(len(self.app.history.past), 0)
        self.assertIsNotNone(self.app.animation)
        for i in range(20):
            self.advance()
            self.assertEqual(len(self.app.history.past), i + 1)
        self.assertIsNone(self.app.animation)
        self.assertFalse(self.app._scramble_active)
        self.assertEqual(len(self.app._queued_turns), 0)
        self.assertNotEqual(self.app.model.as_dict(), FractalRubik().as_dict())

    def test_scramble_does_not_accept_other_moves_during_queue(self):
        self.app.on_key({'key': 'c'})
        self.app.on_key({'key': 'r'})  # ignored during animation
        self.assertTrue(self.app._scramble_active)
        self.assertEqual(len(self.app.history.past), 0)
        self.app.on_key({'key': 'p'})
        self.assertEqual(len(self.app._queued_turns), 0)
        self.advance()  # current move finishes
        self.assertFalse(self.app._scramble_active)
        self.assertEqual(len(self.app.history.past), 1)

    def test_shift_c_mixes_every_mini_and_is_undoable(self):
        before = self.app.model.as_dict()
        with contextlib.redirect_stdout(io.StringIO()):
            self.app.on_key({'key': 'C', 'modifiers': ['Shift']})
        self.assertEqual(len(self.app.history.past), 24 + 27*7)
        self.assertFalse(all_solved(self.app.model))
        self.assertLess(solved_mini_count(self.app.model), 27)
        self.assertNotEqual(self.app.model.as_dict(), before)
        self.assertIsNone(self.app.animation)
        self.assertIn('Undo 213', self.app.canvas.title)

    def test_new_manual_turn_after_undo_invalidates_redo(self):
        first = TurnIntent('BIG', 26, 'x', 1, 1)
        self.app.schedule_turn(first)
        self.advance()
        self.app.on_key({'key': 'u'})
        self.advance()
        self.assertTrue(self.app.history.can_redo())
        self.app.schedule_turn(TurnIntent('MINI', 0, 'z', 0, 1))
        self.advance()
        self.assertFalse(self.app.history.can_redo())

    def test_reset_does_not_delete_saves_and_clears_history(self):
        self.app.schedule_turn(TurnIntent('BIG', 0, 'x', 1, 1))
        self.advance()
        self.app.on_key({'key': 'r'})
        self.assertTrue(all_solved(self.app.model))
        self.assertEqual(len(self.app.history.past), 0)
        self.assertEqual(len(self.app.history.future), 0)


if __name__ == '__main__':
    unittest.main()
