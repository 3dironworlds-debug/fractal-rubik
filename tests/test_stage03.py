"""Stage03: solved state, real scrambles, undo/redo and save compatibility."""
from __future__ import annotations

import json
from pathlib import Path
import random
import tempfile
import unittest

from rubik.history import MoveHistory, apply_turn, generate_scramble, inverse, whole_puzzle_scramble
from rubik.interaction import TurnIntent
from rubik.model import FractalRubik
from rubik.progress import all_solved, large_is_solved, mini_is_solved, solved_mini_count
from rubik.storage import load, load_game, save, save_game


class SolvedStateTests(unittest.TestCase):
    def test_initial_model_exactly_solved(self):
        model = FractalRubik()
        self.assertTrue(all_solved(model))
        self.assertTrue(large_is_solved(model))
        self.assertEqual(solved_mini_count(model), 27)

    def test_mini_slice_unsolved_then_four_turns_restore(self):
        model = FractalRubik()
        for count in range(4):
            model.minis[7].turn('z', 1, 1)
            self.assertEqual(mini_is_solved(model.minis[7]), count == 3)
        self.assertTrue(all_solved(model))

    def test_large_middle_slice_unsolved_then_four_turns_restore(self):
        model = FractalRubik()
        for count in range(4):
            model.turn_large('x', 0, 1)
            self.assertEqual(large_is_solved(model), count == 3)
        self.assertTrue(all_solved(model))

    def test_large_and_mini_solved_are_independent(self):
        model = FractalRubik()
        model.minis[0].turn('x', -1, 1)
        self.assertTrue(large_is_solved(model))
        self.assertEqual(solved_mini_count(model), 26)
        self.assertFalse(all_solved(model))
        model.turn_large('z', 1, -1)
        self.assertFalse(large_is_solved(model))
        self.assertEqual(solved_mini_count(model), 26)


class HistoryTests(unittest.TestCase):
    def test_manual_undo_redo_exact_state(self):
        model = FractalRubik()
        history = MoveHistory()
        initial = model.as_dict()
        big = TurnIntent('BIG', 3, 'x', 1, 1)
        mini = TurnIntent('MINI', 3, 'y', -1, -1)
        history.commit(model, big)
        history.commit(model, mini)
        mixed = model.as_dict()
        self.assertFalse(all_solved(model))
        self.assertEqual(len(history.past), 2)
        self.assertEqual(history.undo_intent(), inverse(mini))
        history.commit(model, history.undo_intent(), 'undo')
        self.assertEqual(len(history.future), 1)
        history.commit(model, history.undo_intent(), 'undo')
        self.assertEqual(model.as_dict(), initial)
        self.assertTrue(all_solved(model))
        self.assertEqual(len(history.past), 0)
        self.assertEqual(len(history.future), 2)
        history.commit(model, history.redo_intent(), 'redo')
        history.commit(model, history.redo_intent(), 'redo')
        self.assertEqual(model.as_dict(), mixed)
        self.assertEqual(len(history.future), 0)

    def test_new_move_discards_redo(self):
        model = FractalRubik()
        history = MoveHistory()
        history.commit(model, TurnIntent('BIG', 0, 'z', 1, 1))
        history.commit(model, history.undo_intent(), 'undo')
        self.assertTrue(history.can_redo())
        history.commit(model, TurnIntent('MINI', 17, 'y', 0, 1))
        self.assertFalse(history.can_redo())

    def test_wrong_undo_or_source_rejected_without_mutation(self):
        model = FractalRubik()
        history = MoveHistory()
        before = model.as_dict()
        with self.assertRaises(ValueError):
            history.commit(model, TurnIntent('BIG', 0, 'x', 0, 1), 'undo')
        with self.assertRaises(ValueError):
            history.commit(model, TurnIntent('BIG', 0, 'x', 0, 1), 'other')
        self.assertEqual(model.as_dict(), before)

    def test_deterministic_shuffle_has_no_adjacent_identical_slice(self):
        moves = generate_scramble('MINI', 9, 100, seed=31415)
        self.assertEqual(moves, generate_scramble('MINI', 9, 100, seed=31415))
        self.assertTrue(all(m.mode == 'MINI' and m.ident == 9 for m in moves))
        self.assertTrue(all((a.axis, a.layer) != (b.axis, b.layer)
                            for a, b in zip(moves, moves[1:])))

    def test_batch_shuffles_and_reverse_restore_everything(self):
        model = FractalRubik()
        hist = MoveHistory()
        before = model.as_dict()
        moves = whole_puzzle_scramble(26, seed=123)
        self.assertEqual(len(moves), 24 + 27 * 7)
        self.assertEqual({t.ident for t in moves if t.mode == 'MINI'}, set(range(27)))
        hist.commit_batch(model, moves)
        self.assertFalse(all_solved(model))
        self.assertNotEqual(before, model.as_dict())
        self.assertLess(solved_mini_count(model), 27)
        for _ in range(len(moves)):
            hist.commit(model, hist.undo_intent(), 'undo')
        self.assertEqual(model.as_dict(), before)
        self.assertTrue(all_solved(model))
        for _ in range(len(moves)):
            hist.commit(model, hist.redo_intent(), 'redo')
        self.assertFalse(all_solved(model))

    def test_invalid_scrambles_rejected(self):
        for args in [('WRONG', 0, 20), ('BIG', -1, 20), ('BIG', 27, 20), ('MINI', 1, 0)]:
            with self.assertRaises(ValueError):
                generate_scramble(*args)

    def test_history_roundtrip_validation(self):
        history = MoveHistory([TurnIntent('BIG', 2, 'x', 1, 1)],
                              [TurnIntent('MINI', 25, 'y', -1, -1)])
        encoded = json.loads(json.dumps(history.as_dict()))
        self.assertEqual(history, MoveHistory.from_dict(encoded))
        encoded['past'][0]['direction'] = 0
        with self.assertRaises(ValueError):
            MoveHistory.from_dict(encoded)

    def test_undo_after_very_long_history_is_bounded(self):
        model = FractalRubik()
        hist = MoveHistory()
        for _ in range(5003):
            hist.commit(model, TurnIntent('BIG', 0, 'y', 0, 1))
        self.assertEqual(len(hist.past), 5000)
        self.assertTrue(hist.can_undo())


class StorageCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.save_path = Path(self.dir.name) / 'saves' / 'game_state.json'

    def test_old_save_loads_without_history(self):
        model = FractalRubik()
        model.minis[10].turn('x', 1, 1)
        save(model, self.save_path)
        loaded, hist, warning = load_game(self.save_path)
        self.assertEqual(model.as_dict(), loaded.as_dict())
        self.assertFalse(hist.can_undo())
        self.assertIn('Legacy', warning)

    def test_p03_save_preserves_p02_model_schema_and_history(self):
        model = FractalRubik()
        hist = MoveHistory()
        hist.commit(model, TurnIntent('BIG', 22, 'y', 0, -1))
        hist.commit(model, TurnIntent('MINI', 4, 'z', 1, 1))
        save_game(model, hist, self.save_path)
        raw = json.loads(self.save_path.read_text(encoding='utf8'))
        self.assertEqual(set(raw), {'format', 'minis'})
        self.assertEqual(raw['format'], FractalRubik.FORMAT)
        self.assertEqual(load(self.save_path).as_dict(), model.as_dict())
        loaded, journal, warning = load_game(self.save_path)
        self.assertIsNone(warning)
        self.assertEqual(model.as_dict(), loaded.as_dict())
        self.assertEqual(hist, journal)
        journal.commit(loaded, journal.undo_intent(), 'undo')
        self.assertEqual(len(journal.future), 1)

    def test_changed_legacy_model_rejects_stale_history_without_data_loss(self):
        model = FractalRubik()
        hist = MoveHistory()
        hist.commit(model, TurnIntent('MINI', 3, 'z', -1, 1))
        save_game(model, hist, self.save_path)
        replacement = FractalRubik()
        save(replacement, self.save_path)  # Emulates older version overwriting only model.
        loaded, journal, warning = load_game(self.save_path)
        self.assertEqual(loaded.as_dict(), replacement.as_dict())
        self.assertFalse(journal.can_undo())
        self.assertIn('different', warning)

    def test_corrupt_sidecar_does_not_block_model_loading(self):
        model = FractalRubik()
        save(model, self.save_path)
        meta = self.save_path.with_name('game_history.json')
        meta.write_text('{ corrupt JSON', encoding='utf8')
        loaded, hist, warning = load_game(self.save_path)
        self.assertEqual(loaded.as_dict(), model.as_dict())
        self.assertFalse(hist.can_undo())
        self.assertIn('ignored', warning)


if __name__ == '__main__':
    unittest.main()
