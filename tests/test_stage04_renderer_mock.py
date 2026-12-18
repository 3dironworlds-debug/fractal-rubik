"""P04 renderer choreography and HUD hit-testing, without a physical GPU."""
import contextlib
import io
import sys
import types
import unittest
from unittest.mock import patch

from rubik.gameplay import all_visually_solved
from rubik.view import RubikWindow
from rubik.interaction import TurnIntent
from tests.test_stage03_renderer_mock import Transform, Canvas


class Node:
    def __init__(self, *args, **kwargs):
        self.local = Transform()
        self.local.scale = (1, 1, 1)
        self.children = []
        self.visible = True
        self.geometry = args[0] if args else None
        self.material = args[1] if len(args) > 1 else kwargs.get('material')

    def add(self, child):
        self.children.append(child)
        return self

    def remove(self, child):
        self.children.remove(child)

    @staticmethod
    def from_color(*args):
        return Node()

    def show_pos(self, *args):
        pass


class TextNode(Node):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.text = kwargs.get('text', '')
        self.direction = kwargs.get('direction')

    def set_text(self, value):
        self.text = value


class Material:
    def __init__(self, **kwargs):
        self.color = kwargs.get('color', '#fff')
        self.side = kwargs.get('side', 'both')
        self.alpha_mode = kwargs.get('alpha_mode')
        self.depth_test = kwargs.get('depth_test')
        self.depth_write = kwargs.get('depth_write')
        self.render_queue = kwargs.get('render_queue')
        if self.side not in ('front', 'back', 'both'):
            raise ValueError(f'Invalid PyGfx VisibleSide: {self.side!r}')


class Renderer:
    def __init__(self, *args):
        self.calls = []

    def render(self, *args, **kwargs):
        self.calls.append((args, kwargs))


class P04GuiMockTests(unittest.TestCase):
    def setUp(self):
        gfx = types.ModuleType('pygfx')
        for name in ('Scene', 'Group', 'Mesh', 'Geometry', 'Background',
                     'DirectionalLight', 'AmbientLight', 'PerspectiveCamera',
                     'BoxHelper', 'ScreenCoordsCamera'):
            setattr(gfx, name, Node)
        gfx.Text = TextNode
        gfx.plane_geometry = lambda *a: object()
        for name in ('TextMaterial', 'MeshBasicMaterial', 'MeshStandardMaterial'):
            setattr(gfx, name, Material)
        gfx.WgpuRenderer = Renderer
        auto = types.ModuleType('rendercanvas.auto')
        auto.RenderCanvas = Canvas
        auto.loop = types.SimpleNamespace(run=lambda: None)
        pkg = types.ModuleType('rendercanvas')
        pkg.auto = auto
        modules = {'pygfx': gfx, 'rendercanvas': pkg, 'rendercanvas.auto': auto}
        patcher = patch.dict(sys.modules, modules)
        patcher.start()
        self.addCleanup(patcher.stop)
        with contextlib.redirect_stdout(io.StringIO()):
            self.app = RubikWindow()

    def advance(self):
        self.assertIsNotNone(self.app.animation)
        self.app.animation.started = 0.
        with patch('rubik.view.time.perf_counter', return_value=10):
            with contextlib.redirect_stdout(io.StringIO()):
                self.app.render()

    def click(self, action):
        b = next(b for b in self.app.hud.buttons if b.action == action)
        x, y = b.x+b.width/2, b.y+b.height/2
        self.app.pointer_down({'button':1,'x':x,'y':y})
        self.app.pointer_up({'button':1,'x':x,'y':y})

    def test_hud_is_constructed_and_rendered_second(self):
        self.assertIsNotNone(self.app.hud)
        self.app.render()
        self.assertEqual(len(self.app.renderer.calls), 2)
        self.assertIs(self.app.renderer.calls[1][0][0], self.app.hud.scene)
        self.assertEqual(self.app.renderer.calls[0][1], {'flush':False})

    def test_hud_panels_use_pygfx_supported_side(self):
        # Regression: P04 used side='double', which crashes in PyGfx 0.17.
        self.assertEqual(self.app.hud.button_objects['start_free'].material.side, 'both')
        self.assertTrue(all(item.material.side == 'both'
                            for item in self.app.hud.button_objects.values()))

    def test_p042_hud_text_is_not_occluded_by_panels(self):
        # Regression from Windows screenshot: all button labels, including
        # FRACTAL RUBIK header, were blank because panel meshes hid labels.
        hud = self.app.hud
        TextNode = type(hud.stats['banner'])
        text_nodes = [n for n in hud.nodes if isinstance(n, TextNode)]
        mesh_nodes = [n for n in hud.nodes if n not in text_nodes]
        self.assertGreater(len(mesh_nodes), 20)
        self.assertGreater(len(text_nodes), 20)
        self.assertEqual({n.material.render_queue for n in hud.nodes}, {4000})
        self.assertTrue(all(n.material.depth_test is False for n in hud.nodes))
        self.assertTrue(all(n.material.depth_write is False for n in hud.nodes))
        # Shared render queue and explicit label ordering force visible text.
        regular_meshes = [n for n in mesh_nodes if n.render_order == -10]
        regular_text = [n for n in text_nodes if n.render_order == -5]
        self.assertGreater(len(regular_meshes), 20)
        self.assertGreater(len(regular_text), 20)
        self.assertLess(max(n.render_order for n in regular_meshes),
                        min(n.render_order for n in regular_text))
        self.assertEqual({n.local.position[2] for n in hud.nodes}, {0.0})
        self.assertIn('بازی آزاد', [n.text for n in regular_text])
        self.assertIn('بازی زمان‌دار', [n.text for n in regular_text])
        self.assertIn('روبیک تو در تو', [n.text for n in regular_text])

    def test_p042_persian_text_uses_rtl_and_banner_is_short(self):
        hud = self.app.hud
        TextNode = type(hud.stats['banner'])
        texts = [n for n in hud.nodes if isinstance(n, TextNode)]
        self.assertTrue(all(n.direction == 'rtl' for n in texts
                            if any('\u0600' <= c <= '\u08ff' for c in n.text)))
        self.assertTrue(all(n.direction == 'ltr' for n in texts
                            if n.text and not any('\u0600' <= c <= '\u08ff' for c in n.text)))
        hud.apply_state()
        self.assertLess(len(hud.stats['banner'].text), 48)
        self.assertIn('حالت بازی', hud.stats['banner'].text)

    def test_p042_victory_modal_is_above_regular_hud(self):
        hud=self.app.hud
        TextNode = type(hud.stats['banner'])
        modal = [n for n in hud.win_nodes if not isinstance(n, TextNode)]
        labels = [n for n in hud.win_nodes if isinstance(n, TextNode)]
        self.assertTrue(modal and labels)
        self.assertLess(max(n.render_order for n in modal),
                        min(n.render_order for n in labels))
        self.assertTrue(all(n.material.render_queue == hud.HUD_QUEUE for n in hud.win_nodes))

    def test_preview_is_mixed_before_mode_choice(self):
        self.app.prepare_preview()
        self.assertFalse(all_visually_solved(self.app.model))
        self.assertEqual(self.app.session.phase,'menu')
        self.assertFalse(self.app.schedule_turn(TurnIntent('BIG',0,'x',1,1)))

    def test_click_start_free_has_mixed_model_and_moves_count(self):
        self.app.prepare_preview()
        self.click('start_free')
        self.assertEqual(self.app.session.mode, 'free')
        self.assertEqual(self.app.session.phase, 'playing')
        self.assertFalse(all_visually_solved(self.app.model))
        self.click('turn_pos')
        self.assertIsNotNone(self.app.animation)
        self.advance()
        self.assertEqual(self.app.session.moves, 1)
        self.assertEqual(len(self.app.history.past), 1)

    def test_timed_mode_disables_undo_and_records_time(self):
        self.click('start_timed')
        self.assertEqual(self.app.session.mode, 'timed')
        self.click('turn_neg')
        self.advance()
        self.assertEqual(self.app.session.moves, 1)
        self.click('undo')
        self.assertIsNone(self.app.animation)
        self.assertEqual(len(self.app.history.past), 1)

    def test_left_gui_click_does_not_rotate_camera_or_puzzle(self):
        self.click('start_free')
        self.click('axis_z')
        self.assertEqual(self.app.axis, 'z')
        self.assertIsNone(self.app._drag)
        self.assertIsNone(self.app.animation)

    def test_finishing_last_move_triggers_victory_overlay(self):
        from rubik.history import apply_turn
        self.app.session.start('free', now=0)
        turn = TurnIntent('MINI', 26, 'z', 1, 1)
        apply_turn(self.app.model, turn)
        self.app.sync_all(rebuild=True)
        self.assertFalse(all_visually_solved(self.app.model))
        self.assertTrue(self.app.schedule_turn(TurnIntent('MINI', 26, 'z', 1, -1)))
        self.advance()
        self.assertEqual(self.app.session.phase, 'won')
        self.assertTrue(all(n.visible for n in self.app.hud.win_nodes))

    def test_new_game_button_restarts_with_fresh_legal_scramble(self):
        self.click('start_free')
        before = self.app.model.as_dict()
        self.click('turn_pos'); self.advance()
        self.assertEqual(self.app.session.moves, 1)
        self.click('restart')
        self.assertEqual(self.app.session.moves, 0)
        self.assertFalse(all_visually_solved(self.app.model))
        self.assertNotEqual(self.app.model.as_dict(), before)

    def test_timed_victory_attempts_to_store_best_time(self):
        from rubik.history import apply_turn
        self.app.session.start('timed', now=0)
        self.app.model = __import__('rubik.model', fromlist=['FractalRubik']).FractalRubik()
        turn = TurnIntent('MINI', 26, 'y', 1, 1)
        apply_turn(self.app.model, turn)
        self.app.sync_all(rebuild=True)
        with patch('rubik.view.save_best', return_value=True) as best_writer, \
             patch('rubik.view.load_best', return_value={'best_seconds': 1, 'best_moves': 1}):
            self.assertTrue(self.app.schedule_turn(TurnIntent('MINI', 26, 'y', 1, -1)))
            self.advance()
            self.assertEqual(self.app.session.phase, 'won')
            self.assertTrue(best_writer.called)

    def test_pause_freezes_commands_until_resumed(self):
        self.click('start_timed')
        self.click('pause')
        self.assertEqual(self.app.session.phase, 'paused')
        self.click('turn_pos')
        self.assertIsNone(self.app.animation)
        self.click('pause')
        self.assertEqual(self.app.session.phase, 'playing')
        self.click('turn_pos')
        self.assertIsNotNone(self.app.animation)

    def test_resize_does_not_keep_stale_button_locations(self):
        self.app.on_canvas_event({'event_type':'resize','width':1100,'height':700})
        self.assertEqual(self.app.hud.width, 1100)
        self.assertTrue(self.app.hud.buttons)

    def test_win_ui_screen_shows_only_when_won(self):
        self.assertTrue(self.app.hud.win_nodes)
        self.assertTrue(all(not n.visible for n in self.app.hud.win_nodes))
        self.app.session.start('free', now=0)
        self.app.session.moves = 10
        self.app.session.finish(12)
        self.app.hud.apply_state()
        self.assertTrue(all(n.visible for n in self.app.hud.win_nodes))


if __name__ == '__main__':
    unittest.main()

class PublicationRegressionTests(P04GuiMockTests):
    # Only new tests are counted here; inherited tests are intentionally disabled below.
    def test_english_hud(self):
        hud = self.app.hud
        hud.lang = 'en'
        hud.rebuild()
        texts = [n.text for n in hud.nodes if hasattr(n, 'text')]
        self.assertIn('Free play', texts)
        self.assertIn('Game status', texts)
        self.assertFalse(any(any('\u0600' <= c <= '\u08ff' for c in t) for t in texts))

    def test_small_resize_after_victory_panel(self):
        hud = self.app.hud
        hud.width, hud.height = 800, 500
        hud.rebuild()
        self.assertIsNone(hud.win_time)

for _name in dir(P04GuiMockTests):
    if _name.startswith('test_'):
        setattr(PublicationRegressionTests, _name, None)
