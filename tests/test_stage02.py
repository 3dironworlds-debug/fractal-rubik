"""Stage-02 CPU tests for drag/ray/animation (no GPU required)."""
import copy
import math
import unittest

from rubik.animation import TimedTurn, smoothstep
from rubik.geometry import make_mesh_data
from rubik.interaction import CameraRig, TurnIntent, pick_mini, swipe_to_turn
from rubik.model import FractalRubik
from rubik.view import _axis_quaternion, _quat_mul, _rotate_position


class RayPickingTests(unittest.TestCase):
    def setUp(self):
        self.model = FractalRubik()
        self.camera = CameraRig(yaw=0., pitch=0., distance=10.)

    def test_front_center_hit_matches_world_slot_and_face(self):
        hit = pick_mini(self.model, self.camera, 640, 400)
        self.assertIsNotNone(hit)
        self.assertEqual(self.model.minis[hit.mini_id].slot, (0, 0, 1))
        self.assertEqual(hit.face_local, (0, 0, 1))
        self.assertEqual(hit.cubie, (0, 0, 1))

    def test_screen_corners_outside_cube_do_not_pick(self):
        for x, y in ((0, 0), (1279, 799), (0, 799), (1279, 0)):
            self.assertIsNone(pick_mini(self.model, self.camera, x, y))

    def test_sticker_horizontal_swipe_axis_and_direction(self):
        hit = pick_mini(self.model, self.camera, 640, 400)
        for mode in ('BIG', 'MINI'):
            self.assertEqual(swipe_to_turn(self.model, self.camera, hit, 80, 0, mode),
                             TurnIntent(mode, hit.mini_id, 'y', 0, 1))
            self.assertEqual(swipe_to_turn(self.model, self.camera, hit, -80, 0, mode),
                             TurnIntent(mode, hit.mini_id, 'y', 0, -1))

    def test_vertical_swipe_and_short_drag(self):
        hit = pick_mini(self.model, self.camera, 640, 400)
        self.assertEqual(swipe_to_turn(self.model, self.camera, hit, 0, -80, 'BIG'),
                         TurnIntent('BIG', hit.mini_id, 'x', 0, -1))
        self.assertIsNone(swipe_to_turn(self.model, self.camera, hit, 9, 6, 'MINI'))

    def test_turned_mini_orientations_are_pickable(self):
        self.model.turn_large('y', 0, 1)
        hit = pick_mini(self.model, self.camera, 640, 400)
        self.assertIsNotNone(hit)
        self.assertEqual(hit.face_local.count(0), 2)
        intent = swipe_to_turn(self.model, self.camera, hit, 100, 5, 'MINI')
        self.assertIsNotNone(intent)
        self.assertEqual(intent.mode, 'MINI')
        self.assertIn(intent.axis, 'xyz')
        self.assertIn(intent.layer, (-1, 0, 1))

    def test_big_uses_world_layer_while_mini_uses_local_layer(self):
        # Move a different cubie row under the mouse by changing camera target.
        self.camera.target = (1.035, 0, 0)
        hit = pick_mini(self.model, self.camera, 640, 400)
        self.assertEqual(self.model.minis[hit.mini_id].slot, (1, 0, 1))
        big = swipe_to_turn(self.model, self.camera, hit, 0, -75, 'BIG')
        mini = swipe_to_turn(self.model, self.camera, hit, 0, -75, 'MINI')
        self.assertEqual(big.layer, 1)
        self.assertEqual(mini.layer, hit.cubie[0])

    def test_orbit_pan_zoom_bounds_and_ray_unit(self):
        self.camera.orbit(250, 3000)
        self.assertTrue(-1.43 < self.camera.pitch < 1.43)
        self.camera.pan(100, -45)
        self.assertNotEqual(self.camera.target, (0, 0, 0))
        self.camera.zoom(-100000)
        self.assertEqual(self.camera.distance, 2.7)
        self.camera.zoom(100000)
        self.assertEqual(self.camera.distance, 30.)
        _, direction = self.camera.ray(640, 400)
        self.assertAlmostEqual(sum(x*x for x in direction), 1)
        self.camera.reset()
        self.assertEqual(self.camera.target, (0, 0, 0))


class AnimationTests(unittest.TestCase):
    def test_smoothstep_boundaries(self):
        self.assertEqual(smoothstep(-12), 0)
        self.assertEqual(smoothstep(0), 0)
        self.assertEqual(smoothstep(1), 1)
        self.assertEqual(smoothstep(12), 1)
        self.assertAlmostEqual(smoothstep(.5), .5)
        self.assertLess(smoothstep(.2), smoothstep(.4))

    def test_frame_time_and_direction(self):
        turn = TurnIntent('MINI', 4, 'z', -1, -1)
        animation = TimedTurn(turn, started=10.0, seconds=.4)
        self.assertEqual(animation.sample(9.9), (0., False))
        self.assertAlmostEqual(animation.sample(10.2)[0], -math.pi / 4)
        angle, done = animation.sample(10.4)
        self.assertAlmostEqual(angle, -math.pi/2)
        self.assertTrue(done)
        self.assertTrue(animation.sample(10.7)[1])

    def test_rotation_matrices_90_degree_match_integer_logic(self):
        for axis in 'xyz':
            for sign in (-1, 1):
                for pos in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
                    from rubik.model import rotate_vec
                    rotated = _rotate_position(pos, axis, sign * math.pi/2)
                    self.assertEqual(tuple(round(x) for x in rotated),
                                     rotate_vec(pos, axis, sign))

    def test_quaternions_compose_without_drift(self):
        q1 = _axis_quaternion('y', math.pi/2)
        self.assertAlmostEqual(sum(x*x for x in q1), 1)
        q2 = _quat_mul(q1, q1)
        q4 = _quat_mul(q2, q2)
        self.assertAlmostEqual(abs(q4[3]), 1.)

    def test_split_mesh_covers_all_cubies_without_overlap(self):
        mini = FractalRubik().minis[4]
        for axis_index in range(3):
            for layer in (-1, 0, 1):
                moving = make_mesh_data(mini, lambda c: c.pos[axis_index] == layer)
                standing = make_mesh_data(mini, lambda c: c.pos[axis_index] != layer)
                full = make_mesh_data(mini)
                for field in ('positions', 'normals', 'colors', 'indices'):
                    self.assertEqual(moving[field].shape[0] + standing[field].shape[0],
                                     full[field].shape[0])
                self.assertGreater(len(moving['positions']), 0)
                self.assertGreater(len(standing['positions']), 0)

    def test_stage01_save_format_is_unchanged(self):
        model = FractalRubik()
        self.assertEqual(model.as_dict()['format'], 'fractal-rubik-stage1-v1')
        before = copy.deepcopy(model.as_dict())
        model.minis[2].turn('x', 1, 1)
        model.minis[2].turn('x', 1, -1)
        self.assertEqual(before, model.as_dict())

    def test_reject_invalid_intents(self):
        for args in [('SMALL', 2, 'x', 0, 1), ('BIG', -1, 'x', 0, 1),
                     ('BIG', 2, 'w', 0, 1), ('MINI', 2, 'x', 5, -1),
                     ('MINI', 2, 'x', 0, 0)]:
            with self.assertRaises(ValueError):
                TurnIntent(*args)


if __name__ == '__main__':
    unittest.main()
