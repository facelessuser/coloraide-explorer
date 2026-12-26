"""
Test drawing, by looking at colors in images.

Images are not compared to others, as text and the edges of shapes are never the same from one machine to the next. This
needs a browser. Without one it is skipped, except where tests are automated, as nobody would notice there.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from coloraide.everything import ColorAll as Color
from coloraide_explorer import __main__ as main
from coloraide_explorer import scene


def has_browser():
    """Check whether there is something to draw with."""

    try:
        return bool(main.find_browser())
    except scene.SceneError:
        return False


GAMUT = {'type': 'gamut'}
SLICE = {'view': '2d', 'space': 'oklab', 'cut': {'channel': 'l', 'at': 0.7}, 'layers': [GAMUT]}
CIE = {'view': 'cie', 'diagram': {'wavelengths': False, 'border': False}}
SCENES = {
    'solid': {'layers': [GAMUT], 'shading': False},
    'light': {'layers': [GAMUT], 'theme': 'light'},
    'empty': {},
    'cut': {'layers': [GAMUT], 'cut': {'channel': 'h', 'at': 30}},
    'cloud': {'layers': [{'type': 'gamut', 'style': 'cloud'}]},
    'slice': SLICE,
    'slice-filter': {**SLICE, 'filter': {'name': 'grayscale'}},
    'cie': CIE,
    'cie-filter': {**CIE, 'filter': {'name': 'grayscale'}},
    'channels': {'view': 'channels', 'layers': [{'type': 'interpolate'}]},
    'reflectance': {'view': 'reflectance', 'layers': [{'type': 'reflectance'}]},
    'easing': {'view': 'easing', 'layers': [{'type': 'easing'}]},
    'mapping': {'view': 'mapping', 'layers': [{'type': 'gamut-sweep'}]},
    'large': {'size': [300, 200], 'scale': 2, 'background': 'rebeccapurple'},
    'lines': {'view': '2d', 'space': 'oklab', 'layers': [
        {'type': 'interpolate'}, {'type': 'harmony'}, {'type': 'gamut-map', 'trace': True}, {'type': 'delta-e'}
    ]}
}


@unittest.skipUnless(os.environ.get('CI') or has_browser(), 'There is no browser to draw with')
class TestRender(unittest.TestCase):
    """Test images, which are all drawn at once as starting a browser is slow."""

    @classmethod
    def setUpClass(cls):
        """Draw everything."""

        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        folder = Path(temp.name)
        for name, given in SCENES.items():
            (folder / f'{name}.json').write_text(json.dumps({'size': [400, 400], 'detail': 'draft', **given}), 'utf-8')
        done = subprocess.run(
            [sys.executable, '-m', 'coloraide_explorer', 'render', *(f'{n}.json' for n in SCENES), '-o', 'out'],
            cwd=folder, capture_output=True, text=True, timeout=300
        )
        if done.returncode:
            raise AssertionError(f'Drawing failed:\n{done.stdout}{done.stderr}')
        cls.images = {}
        for name in SCENES:
            with Image.open(folder / 'out' / f'{name}.png') as image:
                cls.images[name] = image.convert('RGB')

    def share(self, name, test):
        """Get how much of an image passes a test."""

        image = self.images[name]
        counts = image.getcolors(image.width * image.height)
        return sum(n for n, rgb in counts if test(*rgb)) / (image.width * image.height)

    @staticmethod
    def vivid(r, g, b):
        """Check if a color is not gray."""

        return max(r, g, b) - min(r, g, b) > 40

    def test_size(self):
        """Test the size, and that it can be scaled."""

        self.assertEqual(self.images['empty'].size, (400, 400))
        self.assertEqual(self.images['large'].size, (600, 400))

    def test_background(self):
        """Test the background of the themes, and one that was chosen."""

        self.assertEqual(self.images['large'].getpixel((2, 2)), (102, 51, 153))
        self.assertLess(max(self.images['solid'].getpixel((2, 2))), 80)
        self.assertGreater(min(self.images['light'].getpixel((2, 2))), 170)

    def test_solid(self):
        """Test that a gamut has all kinds of colors, and that there are none without it."""

        self.assertEqual(self.share('empty', self.vivid), 0)
        for name in ('solid', 'light', 'cut'):
            with self.subTest(name=name):
                self.assertGreater(self.share(name, self.vivid), 0.03)
        self.assertGreater(self.share('cloud', self.vivid), 0.01)

    def test_slice(self):
        """Test that the colors of a slice are as light as they should be."""

        def right(r, g, b):
            return abs(Color('srgb', [r / 255, g / 255, b / 255]).convert('oklab')['lightness'] - 0.7) < 0.02

        shown = self.share('slice', self.vivid)
        self.assertGreater(shown, 0.1)
        self.assertGreater(self.share('slice', lambda *rgb: self.vivid(*rgb) and right(*rgb)), shown * 0.9)

    def test_cie(self):
        """Test that a CIE diagram has the colors of the display."""

        for i in range(3):
            with self.subTest(channel='rgb'[i]):
                found = self.share('cie', lambda *rgb, i=i: rgb[i] > 200 and sum(rgb) - rgb[i] < 120)
                self.assertGreater(found, 0.0005)

    def test_filters(self):
        """Test that no color is left without color, whether filtered here or by the graphics card."""

        for name in ('slice', 'cie'):
            with self.subTest(name=name):
                self.assertGreater(self.share(name, self.vivid), 0.1)
                self.assertEqual(self.share(f'{name}-filter', self.vivid), 0)

    def test_lines(self):
        """Test that everything else shows up."""

        for name in ('channels', 'reflectance', 'easing', 'mapping', 'lines'):
            with self.subTest(name=name):
                self.assertGreater(self.share(name, lambda r, g, b: max(r, g, b) > 120), 0.005)
