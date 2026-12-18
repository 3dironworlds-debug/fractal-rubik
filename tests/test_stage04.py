"""P04 game rules, legal scrambles, manual time source, and safe persistence."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rubik.model import FractalRubik
from rubik.gameplay import (GameSession, all_visually_solved, big_visually_solved,
                            create_mixed_game, format_clock, global_face_colors,
                            local_face_colors, mini_visual_solved_count,
                            save_best, load_best)
from rubik.history import generate_scramble, apply_turn, inverse
from rubik.hud import button_layout, hit_test
from rubik.storage import save_game, save_session, load_session
from rubik.history import MoveHistory


class VisualVictory(unittest.TestCase):
    def test_solved_puzzle_has_all_81_stickers_per_outer_face(self):
        m = FractalRubik()
        self.assertTrue(all_visually_solved(m))
        self.assertEqual(mini_visual_solved_count(m), 27)
        for face in ((1, 0, 0), (-1, 0, 0), (0, 1, 0),
                     (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            self.assertEqual(len(global_face_colors(m, face)), 81)
            self.assertEqual(len(set(global_face_colors(m, face))), 1)

    def test_global_rotation_remains_a_visual_win(self):
        m = FractalRubik()
        for layer in (-1, 0, 1):
            m.turn_large('y', layer, 1)
        self.assertTrue(all_visually_solved(m))
        from rubik.progress import large_is_solved
        self.assertFalse(large_is_solved(m))

    def test_single_outer_mini_twist_breaks_victory(self):
        m = FractalRubik()
        m.minis[26].turn('x', 1, 1)
        self.assertFalse(all_visually_solved(m))
        self.assertEqual(mini_visual_solved_count(m), 26)

    def test_big_turn_breaks_global_uniformity_without_breaking_minis(self):
        m = FractalRubik()
        m.turn_large('x', -1, 1)
        self.assertFalse(big_visually_solved(m))
        self.assertEqual(mini_visual_solved_count(m), 27)

    def test_scramble_legally_mixed_and_reversible(self):
        m = FractalRubik()
        moves = generate_scramble('MINI', 25, 12, seed=443)
        before = m.as_dict()
        for turn in moves:
            apply_turn(m, turn)
        self.assertFalse(all_visually_solved(m))
        for turn in reversed(moves):
            apply_turn(m, inverse(turn))
        self.assertEqual(m.as_dict(), before)

    def test_scramble_all_28_puzzles_is_repeatable_and_unfinished(self):
        a = create_mixed_game(seed=713)
        b = create_mixed_game(seed=713)
        self.assertEqual(a.as_dict(), b.as_dict())
        self.assertLess(mini_visual_solved_count(a), 27)
        self.assertFalse(big_visually_solved(a))


class TimerAndRecordTests(unittest.TestCase):
    def test_timer_pause_resume_and_finish(self):
        s = GameSession()
        s.start('timed', now=100)
        self.assertEqual(s.elapsed(115), 15)
        self.assertTrue(s.pause(now=115))
        self.assertEqual(s.elapsed(999), 15)
        self.assertFalse(s.finish(now=999))
        self.assertTrue(s.resume(now=1200))
        s.moves = 3
        self.assertTrue(s.finish(now=1215))
        self.assertEqual(s.elapsed(6000), 30)
        self.assertTrue(s.can_record)
        self.assertFalse(s.finish(6000))

    def test_untimed_has_no_clock(self):
        s = GameSession()
        s.start('free', now=10)
        self.assertEqual(s.elapsed(100), 0)
        s.moves += 1
        self.assertTrue(s.finish(now=100))
        self.assertFalse(s.can_record)

    def test_assisted_disables_ranked_record(self):
        s = GameSession()
        s.start('timed', now=1)
        s.moves = 1
        s.assisted = True
        self.assertTrue(s.finish(now=5))
        self.assertFalse(s.can_record)

    def test_saved_active_timed_run_is_paused_and_verified(self):
        s = GameSession()
        s.start('timed', now=5)
        s.moves = 2
        data = s.as_dict(now=10)
        self.assertEqual(data['phase'], 'paused')
        restored = GameSession.from_dict(data)
        self.assertEqual(restored.elapsed(now=1000), 5)
        self.assertTrue(restored.resume(1500))

    def test_format_clock(self):
        self.assertEqual(format_clock(62.357), '01:02.35')
        self.assertEqual(format_clock(0), '00:00.00')

    def test_records_preserve_best_only(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'records.json'
            self.assertTrue(save_best(100, 540, p))
            self.assertFalse(save_best(120, 500, p))
            self.assertTrue(save_best(99, 700, p))
            self.assertEqual(load_best(p)['best_seconds'], 99)
            self.assertEqual(load_best(p)['best_moves'], 700)

    def test_reject_corrupted_clock(self):
        base = GameSession().as_dict(now=0)
        for n in (float('nan'), float('inf'), -1, '100'):
            with self.subTest(n=n):
                altered = dict(base, elapsed_seconds=n)
                with self.assertRaises(ValueError):
                    GameSession.from_dict(altered)


class SaveAndUiTests(unittest.TestCase):
    def test_session_sidecar_keeps_old_save_format_and_history(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'game_state.json'
            m = create_mixed_game(seed=13)
            h = MoveHistory()
            s = GameSession()
            s.start('timed', now=2)
            s.moves = 4
            save_game(m, h, p)
            save_session(m, s, p)
            self.assertEqual(json.loads(p.read_text())['format'], FractalRubik.FORMAT)
            from rubik.storage import load_game
            loaded, _, warning = load_game(p)
            self.assertIsNone(warning)
            restored, swarning = load_session(loaded, p)
            self.assertIsNone(swarning)
            self.assertEqual(restored.phase, 'paused')
            self.assertTrue(restored.assisted)  # Never ranked after load

    def test_legacy_saves_load_without_session(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'game_state.json'
            save_game(FractalRubik(), MoveHistory(), p)
            s, warning = load_session(FractalRubik(), p)
            self.assertEqual(s.mode, 'free')
            self.assertEqual(s.phase, 'paused')
            self.assertIsNotNone(warning)

    def test_wrong_sidecar_model_does_not_trust_time(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'game_state.json'
            s = GameSession(); s.start('timed', now=0)
            save_session(FractalRubik(), s, p)
            other = create_mixed_game(seed=11)
            loaded, warning = load_session(other, p)
            self.assertEqual(loaded.mode, 'free')
            self.assertIsNotNone(warning)

    def test_hud_buttons_are_clickable_and_dont_overlap(self):
        buttons = button_layout(1280, 800)
        self.assertGreaterEqual(len(buttons), 20)
        for b in buttons:
            self.assertEqual(hit_test(buttons, b.x+b.width/2, b.y+b.height/2), b.action)
        self.assertIsNone(hit_test(buttons, 800, 400))
        self.assertIsNone(hit_test(buttons, 130, 25))

    def test_small_height_hides_unreachable_buttons(self):
        self.assertTrue(all(b.y+b.height+12 <= 500 for b in button_layout(800, 500)))


if __name__ == '__main__':
    unittest.main()
