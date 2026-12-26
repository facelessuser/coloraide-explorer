"""Test the shapes of CIE diagrams."""
from coloraide.everything import ColorAll as Color
from coloraide_explorer import chromaticity
from . import util

D65 = chromaticity.WHITES['D65']


class TestPlace(util.Case):
    """Test where things are."""

    def test_place(self):
        """Test the diagrams of the CIE."""

        self.assertClose(chromaticity.place(D65, 'xy-1931', D65), [0.3127, 0.329])
        self.assertClose(chromaticity.place(D65, 'uv-1960', D65), [0.19783, 0.31221], 1e-4)
        self.assertClose(chromaticity.place(D65, 'uv-1976', D65), [0.19783, 0.46832], 1e-4)

    def test_lab(self):
        """Test that white is in the middle of spaces that have a lightness."""

        self.assertClose(chromaticity.place(D65, 'lab-d65', D65), [0, 0], 1e-3)

    def test_visible(self):
        """Test what can be seen."""

        self.assertTrue(chromaticity.visible(*D65))
        for x, y in ((0, 0), (0.8, 0.8), (0.1, 0.9)):
            self.assertFalse(chromaticity.visible(x, y))


class TestLight(util.Case):
    """Test the color of light."""

    def test_white(self):
        """Test that white is white, whichever it is."""

        for name in ('D65', 'D50', 'A'):
            white = chromaticity.WHITES[name]
            for display in chromaticity.LINEAR:
                with self.subTest(white=name, display=display):
                    self.assertClose(chromaticity.shade(white, white, display), [1, 1, 1], 1e-3)

    def test_primary(self):
        """Test that a primary is only itself."""

        self.assertClose(chromaticity.shade(Color('red').xy(), D65, 'srgb'), [1, 0, 0], 1e-3)

    def test_aim(self):
        """Test that every diagram has the light of the chromaticity that is there, at whatever brightness."""

        xy = [0.4, 0.3]
        for chart in ('xy-1931', 'uv-1960', 'uv-1976'):
            with self.subTest(chart=chart):
                x, y, z = chromaticity.aim(xy, chart, chromaticity.place(xy, chart, D65))
                self.assertClose([x / (x + y + z), y / (x + y + z)], xy, 1e-6)


class TestBoundary(util.Case):
    """Test the outlines of gamuts."""

    def test_triangle(self):
        """Test that RGB gamuts are a triangle between their primaries."""

        for gamut in ('srgb', 'display-p3', 'rec2020'):
            points, _ = chromaticity.boundary(gamut)
            corners = [Color(gamut, c).xy() for c in ([1, 0, 0], [0, 1, 0], [0, 0, 1])]
            with self.subTest(gamut=gamut):
                self.assertEqual(len(points), 3)
                for a, b in zip(sorted(points), sorted(corners)):
                    self.assertClose(a, b)

    def test_lightness(self):
        """Test that there is less to choose from when it has to be light."""

        def width(lightness):
            points, _ = chromaticity.boundary('srgb', lightness)
            return max(p[0] for p in points) - min(p[0] for p in points)

        self.assertGreater(width(30), width(60))
        self.assertGreater(width(60), width(95))
        for lightness in (0, 100):
            with self.assertRaises(ValueError):
                chromaticity.boundary('srgb', lightness)

    def test_hull(self):
        """Test that dents are left out."""

        square = [[0, 0], [1, 0], [1, 1], [0, 1]]
        self.assertEqual(sorted(chromaticity.hull([*square, [0.5, 0.5], [0.5, 0.1]])), sorted(square))

    def test_shapes(self):
        """Test that shapes are complete in every kind of diagram."""

        for chart in ('xy-1931', 'uv-1960', 'uv-1976', 'oklab'):
            with self.subTest(chart=chart):
                shape = chromaticity.region('srgb', None, chart, D65, 'srgb')
                self.assertGreaterEqual(len(shape['outline']), 3)
                self.assertEqual({len(ring) for ring in shape['rings']}, {len(shape['outline'])})


class TestDescribe(util.Case):
    """Test describing a place."""

    def test_white(self):
        """Test white, which has a temperature but no wavelength."""

        text = chromaticity.describe([1, 1, 1], D65, 'srgb')
        self.assertIn('xy 0.3127 0.3290', text)
        self.assertIn('650', text)
        self.assertNotIn(' nm', text)

    def test_wavelength(self):
        """Test a color that has a wavelength."""

        self.assertRegex(chromaticity.describe([1, 0, 0], D65, 'srgb'), r'61\d nm')
