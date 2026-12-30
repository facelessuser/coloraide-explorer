"""Test answering what the page asks for."""
import unittest
from coloraide_explorer import answers


class TestShare(unittest.TestCase):
    """Test doing only a part of it."""

    def test_parts(self):
        """Test that all parts together are the same as doing it at once."""

        for path, layer, more in (
            ('/model', {'type': 'gamut'}, {}),
            ('/model', {'type': 'delta-e', 'colors': ['red', 'blue']}, {'space': 'oklab'}),
            ('/mapped', {'type': 'mapped'}, {'view': '2d'})
        ):
            with self.subTest(layer=layer):
                data = {'scene': {'detail': 'draft', 'layers': [layer], **more}, 'layer': 0, 'full': False}
                whole = answers.answer(path, data, answers.Share())
                shares = [answers.Share(i, 7) for i in range(7)]
                found = [(answers.answer(path, data, s), s.split) for s in shares]
                self.assertTrue(whole)
                self.assertEqual(b''.join([*(p[:n] for p, n in found), *(p[n:] for p, n in found)]), whole)
