"""Test watching ray tracing. This relies on what ColorAide does internally, so it tells if that changes."""
from unittest import mock
from coloraide.everything import ColorAll as Color
from coloraide_explorer import scene, trace
from . import util


class TestTrace(util.Case):
    """Test what is recorded."""

    COLOR = 'color(display-p3 0 1 0)'

    def test_result(self):
        """Test that watching does not change the outcome."""

        for gamut, options in (
            ('srgb', {}), ('srgb', {'pspace': 'lch-d65'}), ('srgb', {'adaptive': 0.5}), ('hsl', {}), ('rec2020', {})
        ):
            with self.subTest(gamut=gamut, options=options):
                color = Color('color(prophoto-rgb 0 1 0)')
                mapped, _ = trace.fit(color, gamut, method='raytrace', **options)
                expected = color.clone().fit(gamut, method='raytrace', **options)
                self.assertClose(mapped.coords(), expected.coords(), 1e-12)

    def test_rays(self):
        """Test that rays are recorded."""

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

    def test_only_while_watching(self):
        """Test that nothing is recorded otherwise."""

        trace.fit(Color(self.COLOR), 'srgb', method='raytrace')
        self.assertIsNone(trace.WATCHING.runs)
        Color(self.COLOR).fit('srgb', method='raytrace')
        self.assertIsNone(trace.WATCHING.runs)

    def test_changed(self):
        """Test that colors are still mapped if ColorAide isn't what it used to be."""

        color = Color(self.COLOR)
        expected = color.clone().fit('srgb', method='raytrace').coords()

        def note(runs, function, *args, **kwargs):
            raise TypeError('unexpected argument')

        with mock.patch.object(trace.fit_raytrace, 'raytrace_box', trace.fit_raytrace.raytrace_box):
            trace.watch('raytrace_box', note)
            mapped, runs = trace.fit(color, 'srgb', method='raytrace')
        self.assertIsNone(runs)
        self.assertClose(mapped.coords(), expected, 1e-12)

        with mock.patch.object(trace, 'MISSING', []):
            trace.watch('not_there_anymore', note)
            self.assertEqual(trace.MISSING, ['not_there_anymore'])
            mapped, runs = trace.fit(color, 'srgb', method='raytrace')
            self.assertIsNone(runs)
            self.assertClose(mapped.coords(), expected, 1e-12)

            # A line takes the place of the rays, and it says why
            given = scene.normalize({'layers': [{'type': 'gamut-map', 'trace': True, 'path': True}]})
            result, = scene.plot(given)['plots']
            self.assertNotIn('error', result)
            self.assertEqual((len(result['marks']), len(result['lines'])), (2, 1))
            self.assertIn('does not tell', result['report'][-1]['text'])

    def test_options(self):
        """Test that problems with options are still reported."""

        with self.assertRaises(TypeError):
            trace.fit(Color(self.COLOR), 'srgb', method='raytrace', rays='many')
