import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from rubik.model import FractalRubik, MiniCube, DIRECTIONS, rotate_vec, IDENTITY
from rubik.geometry import make_mesh_data, RGB
from rubik.storage import save, load
from rubik.view import _orientation_quaternion


class RotationTests(unittest.TestCase):
    def test_rotate_vector_roundtrip(self):
        for axis in "xyz":
            for direction in (-1, 1):
                for vec in DIRECTIONS:
                    self.assertEqual(rotate_vec(rotate_vec(vec, axis, direction), axis, -direction), vec)

    def test_mini_has_27_cubies_and_54_stickers(self):
        mini = MiniCube.solved(0, (0, 0, 0))
        self.assertEqual(len(mini.cubies), 27)
        self.assertEqual(len({c.pos for c in mini.cubies}), 27)
        self.assertEqual(sum(len(c.stickers) for c in mini.cubies), 54)
        self.assertEqual(sorted([color for c in mini.cubies for color in c.stickers.values()]).count("red"), 9)

    def test_mini_turn_and_inverse_every_layer(self):
        mini = MiniCube.solved(0, (0, 0, 0))
        before = mini.as_dict()
        for axis in "xyz":
            for layer in (-1, 0, 1):
                mini.turn(axis, layer, 1)
                mini.turn(axis, layer, -1)
                self.assertEqual(mini.as_dict(), before)

    def test_four_mini_turns_identity(self):
        mini = MiniCube.solved(0, (0, 0, 0))
        before = mini.as_dict()
        for _ in range(4):
            mini.turn("y", 1, -1)
        self.assertEqual(mini.as_dict(), before)

    def test_exterior_face_stickers_after_scramble(self):
        model = FractalRubik()
        model.scramble(seed=42, count=150)
        for mini in model.minis:
            self.assertEqual(len({cubie.pos for cubie in mini.cubies}), 27)
            for cubie in mini.cubies:
                for normal in cubie.stickers:
                    self.assertEqual(sum(a*b for a, b in zip(cubie.pos, normal)), 1)

    def test_big_turn_four_times(self):
        puzzle = FractalRubik()
        before = puzzle.as_dict()
        for _ in range(4):
            puzzle.turn_large("z", 1, 1)
        self.assertEqual(puzzle.as_dict(), before)

    def test_big_turn_and_inverse_all_layers(self):
        puzzle = FractalRubik()
        before = puzzle.as_dict()
        for axis in "xyz":
            for layer in (-1, 0, 1):
                puzzle.turn_large(axis, layer, 1)
                puzzle.turn_large(axis, layer, -1)
                self.assertEqual(puzzle.as_dict(), before)

    def test_27_subpuzzles_independent(self):
        puzzle = FractalRubik()
        before = [m.as_dict() for m in puzzle.minis]
        puzzle.minis[26].turn("x", 1, 1)
        self.assertEqual([m.as_dict() for m in puzzle.minis[:26]], before[:26])
        self.assertNotEqual(puzzle.minis[26].as_dict(), before[26])

    def test_json_roundtrip_scrambled(self):
        puzzle = FractalRubik()
        puzzle.scramble(seed=123, count=110)
        copy_model = FractalRubik.from_dict(json.loads(json.dumps(puzzle.as_dict())))
        self.assertEqual(copy_model.as_dict(), puzzle.as_dict())

    def test_save_load_from_temporary_directory(self):
        puzzle = FractalRubik()
        puzzle.scramble(seed=5)
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "custom.json"
            save(puzzle, p)
            self.assertEqual(load(p).as_dict(), puzzle.as_dict())
            self.assertFalse((Path(directory) / "custom.json.tmp").exists())

    def test_reject_incorrect_save(self):
        bad = FractalRubik().as_dict()
        bad["minis"][0]["cubies"][0]["pos"] = [5, 0, 0]
        with self.assertRaises(ValueError):
            FractalRubik.from_dict(bad)

    def test_mesh_has_correct_size(self):
        mesh = make_mesh_data(FractalRubik().minis[0])
        self.assertEqual(mesh["positions"].shape, (864, 3))
        self.assertEqual(mesh["normals"].shape, (864, 3))
        self.assertEqual(mesh["colors"].shape, (864, 4))
        self.assertEqual(mesh["indices"].shape, (432, 3))
        self.assertLess(int(mesh["indices"].max()), 864)
        self.assertEqual(len(RGB), 6)

    def test_quaternions_are_unit_length(self):
        puzzle = FractalRubik()
        for axis in "xyz":
            puzzle.turn_large(axis, 1, 1)
        for mini in puzzle.minis:
            q = _orientation_quaternion(mini.orientation)
            self.assertAlmostEqual(sum(x*x for x in q), 1, places=6)
        self.assertEqual(_orientation_quaternion(IDENTITY), (0, 0, 0, 1))


if __name__ == "__main__":
    unittest.main()
