"""Test the curves of charts."""
import math
from itertools import pairwise
from coloraide import easing
from coloraide.everything import ColorAll as Color
from coloraide_explorer import curves
from . import util


class TestEase(util.Case):
    """Test easing functions."""

    def test_names(self):
        """Test finding easings by name, however it is written."""

        self.assertIs(curves.ease('ease'), easing.ease)
        self.assertIs(curves.ease(' EASE_IN '), easing.ease_in)

    def test_functions(self):
        """Test making easings."""

        custom, known = curves.ease('cubic-bezier(0.42, 0, 1, 1)'), easing.ease_in
        self.assertClose([custom(t / 10) for t in range(11)], [known(t / 10) for t in range(11)])
        self.assertAlmostEqual(curves.ease('hint(0.25)')(0.25), 0.5)

    def test_errors(self):
        """Test what is not an easing."""

        for text in ('', 'nope', 'hint()', 'hint(1, 2)', 'cubic-bezier(1, 2, 3)', 'hint(nan)', 'hint(x)'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                curves.ease(text)

    def test_handles(self):
        """Test getting the points that pull at a curve."""

        self.assertEqual(curves.handles(curves.ease('cubic-bezier(0.1, 0.2, 0.3, 0.4)')), [[0.1, 0.2], [0.3, 0.4]])
        self.assertEqual(curves.handles(curves.ease('hint(0.5)')), [])


class TestReflectance(util.Case):
    """Test reflectance."""

    def test_parts(self):
        """Test that the parts of a color add up to all of it."""

        color = Color('orange')
        total = [sum(values) for values in zip(*curves.parts(color))]
        self.assertClose(total, curves.reflectance(color), 1e-3)

    def test_blend(self):
        """Test that a mix is the one of ColorAide."""

        _, mixed = curves.blend(Color('blue'), Color('yellow'), 0.5)
        expected = Color.interpolate(['blue', 'yellow'], method='spectral')(0.5)
        self.assertClose(mixed.convert('srgb').coords(), expected.convert('srgb').coords(), 1e-6)

    def test_smooth(self):
        """Test that a smooth line goes through every value, and not past them."""

        curve = curves.reflectance(Color('orange'))
        smooth = curves.smooth(curve)
        self.assertEqual(len(smooth), len(curves.WAVES))
        self.assertClose(smooth[::curves.FINE], curve)
        self.assertGreaterEqual(min(smooth), min(curve) - 1e-9)
        self.assertLessEqual(max(smooth), max(curve) + 1e-9)


class TestChannels(util.Case):
    """Test the values of channels."""

    def test_hue_continues(self):
        """Test that hues don't jump."""

        colors = [Color('hsl', [h % 360, 1, 0.5]) for h in range(300, 420, 10)]
        hues = curves.channels(colors, 'oklch')[2]
        self.assertTrue(all(abs(b - a) < 60 for a, b in pairwise(hues)))

    def test_undefined(self):
        """Test that there is nothing where a channel is undefined."""

        self.assertEqual(curves.channels([Color('oklch', [0.5, 0, math.nan])], 'oklch'), [[0.5], [0], [None], [1]])

    def test_shifts(self):
        """Test that hues go the shorter way."""

        before = [Color('oklch', [0.5, 0.1, 350]), Color('oklch', [0.5, 0.1, 10])]
        light, chroma, hue = curves.shifts(before, before[::-1], 'oklch')
        self.assertClose(light, [0, 0])
        self.assertClose(chroma, [0, 0])
        self.assertClose(hue, [20, -20])
