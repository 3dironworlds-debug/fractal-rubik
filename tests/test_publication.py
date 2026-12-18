import unittest
from rubik.model import FractalRubik
from rubik.i18n import translate

class PublicationTests(unittest.TestCase):
    def test_invalid_color_inventory(self):
        data = FractalRubik().as_dict()
        sticker = next(s for c in data['minis'][0]['cubies'] for s in c['stickers'] if s['color'] == 'red')
        sticker['color'] = 'blue'
        with self.assertRaises(ValueError):
            FractalRubik.from_dict(data)

    def test_dynamic_translation(self):
        self.assertEqual(translate('کوچک‌های حل‌شده: 3/27', 'en'), 'Solved minis: 3/27')
