"""Test telling how ray tracing maps a color."""
from coloraide.everything import ColorAll as Color
from coloraide_explorer import trace
from coloraide_explorer.fields import CHOICES
from . import util


class TestTrace(util.Case):
    """Test what there is to tell."""

    COLOR = 'color(display-p3 0 1 0)'

    def test_result(self):
        """Test that asking for rays does not change the outcome."""

        for gamut, options in (
            ('srgb', {}), ('srgb', {'pspace': 'lch-d65'}), ('srgb', {'adaptive': 0.5}), ('hsl', {}), ('rec2020', {})
        ):
            with self.subTest(gamut=gamut, options=options):
                color = Color('color(prophoto-rgb 0 1 0)')
                mapped, _ = trace.fit(color, gamut, method='raytrace', **options)
                expected = color.clone().fit(gamut, method='raytrace', **options)
                self.assertClose(mapped.coords(), expected.coords(), 1e-12)

    def test_rays(self):
        """Test that there are rays."""

        for options in ({}, {'pspace': 'lch-d65'}):
            with self.subTest(options=options):
                _, runs = trace.fit(Color(self.COLOR), 'srgb', method='raytrace', **options)
                self.assertEqual(len(runs), 1)
                self.assertGreaterEqual(len(runs[0].rays), 2)
                for start, aim, hit in runs[0].rays:
                    self.assertEqual({len(start), len(aim)}, {3})
                    # Every hit is on the surface
                    self.assertTrue(not hit or runs[0].at(hit).in_gamut('srgb', tolerance=1e-4))

    def test_path(self):
        """Test that chroma is reduced until there is none, hue staying as it is."""

        _, runs = trace.fit(Color(self.COLOR), 'srgb', method='raytrace', pspace='oklch')
        path = runs[0].path()
        first, last = path[0], path[-1]
        self.assertAlmostEqual(last['chroma'], 0)
        self.assertAlmostEqual(first['hue'], last['hue'])

    def test_no_rays(self):
        """Test methods and colors that need no rays."""

        self.assertEqual(trace.fit(Color(self.COLOR), 'srgb', method='clip')[1], [])
        self.assertEqual(trace.fit(Color('gray'), 'srgb', method='raytrace')[1], [])

    def test_every_method(self):
        """Test that only ray tracing is asked for rays, as others may not accept that."""

        for method in CHOICES['methods']:
            with self.subTest(method=method):
                mapped, runs = trace.fit(Color(self.COLOR), 'srgb', method=method)
                self.assertEqual(len(runs), method == 'raytrace')
                self.assertClose(mapped.coords(), Color(self.COLOR).fit('srgb', method=method).coords(), 1e-12)

    def test_coerced(self):
        """Test that positions are colors, even if rays are cast in a space that isn't RGB."""

        _, runs = trace.fit(Color(self.COLOR), 'okhsl', method='raytrace')
        self.assertIsNotNone(runs[0].cs)
        for start, aim, hit in runs[0].rays:
            ray = runs[0].ray(start, aim, hit)
            self.assertEqual(ray[0].space(), runs[0].rspace)
            self.assertTrue(not hit or runs[0].at(hit).in_gamut('okhsl', tolerance=1e-4))

    def test_lightness(self):
        """Test that the path ends at the lightness that ColorAide aims for."""

        light = Color(self.COLOR).convert('oklch')['l']
        for adaptive in (0, 0.5):
            with self.subTest(adaptive=adaptive):
                _, runs = trace.fit(Color(self.COLOR), 'srgb', method='raytrace', adaptive=adaptive)
                self.assertAlmostEqual(runs[0].path()[-1]['l'], runs[0].light)
                self.assertEqual(abs(runs[0].light - light) < 1e-9, not adaptive)

    def test_options(self):
        """Test that problems with options are still reported."""

        with self.assertRaises(TypeError):
            trace.fit(Color(self.COLOR), 'srgb', method='raytrace', rays='many')
