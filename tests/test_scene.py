"""Test describing scenes, and turning them into geometry."""
import json
import math
import statistics
import unittest
from array import array
from itertools import combinations, pairwise
from pathlib import Path
from unittest import mock
import coloraide
from coloraide.contrast import ColorContrast
from coloraide.everything import ColorAll as Color
from coloraide_explorer import charts, geometry, scene
from coloraide_explorer.fields import CHOICES, DETAIL, SCENE, SPACES, TITLES, TONES, Layer, SceneError
from coloraide_explorer.layers import LAYERS, name_hue
from . import util


EXAMPLES = Path(__file__).parent.parent / 'examples'


class TestExamples(util.Case):
    """Test the example scenes."""

    def test_examples(self):
        """Test that all examples work, and that there is one for every view."""

        views = set()
        for path in sorted(EXAMPLES.rglob('*.json')):
            with self.subTest(example=path.name):
                result = scene.normalize(json.loads(path.read_text(encoding='utf-8')))
                self.assertTrue(result['title'])
                self.assertTrue(scene.plot(result))
                views.add(result['view'])
        # Examples have to work with every version of ColorAide
        self.assertEqual(views, {v for v in TITLES if not v.startswith('tone-')})


class TestNormalize(util.Case):
    """Test checking scenes."""

    def test_defaults(self):
        """Test that everything is filled in."""

        result = scene.normalize({})
        self.assertEqual(result['view'], '3d')
        self.assertEqual(result['space'], 'oklch')
        self.assertEqual(result['theme'], 'dark')
        self.assertFalse(result['casing'])
        self.assertEqual(result['layers'], [])
        self.assertEqual(set(result), {*SCENE, 'camera', 'cut', 'plane', 'diagram', 'filter', 'layers'})

    def test_legend(self):
        """Test that scenes from when only CIE diagrams had a legend still work."""

        for old, new in ((True, 'inside'), (False, 'none')):
            with self.subTest(legend=old):
                given = {'view': 'cie', 'diagram': {'legend': old}, 'layers': []}
                result = scene.normalize(given)
                self.assertEqual(result['legend'], new)
                self.assertNotIn('legend', result['diagram'])
                # What was given is left alone, and is saved the new way
                self.assertEqual(given['diagram'], {'legend': old})
                self.assertEqual(scene.trim(result, given), {'view': 'cie', 'legend': new, 'layers': []})
        both = scene.normalize({'legend': 'side', 'diagram': {'legend': False, 'fill': False}})
        self.assertEqual((both['legend'], both['diagram']['fill']), ('side', False))
        self.fails("does not have 'legend'", {'diagram': {'legend': 'above'}})
        self.fails("'legend' cannot be 'below'", {'legend': 'below'})

    def test_layer_defaults(self):
        """Test that layers are filled in."""

        layer = scene.normalize({'layers': [{'type': 'gamut'}]})['layers'][0]
        self.assertEqual(set(layer), {'type', 'visible', 'title', *LAYERS['gamut'].fields})
        self.assertTrue(layer['visible'])

    def test_stable(self):
        """Test that a complete scene stays as it is."""

        for name in LAYERS:
            with self.subTest(layer=name):
                once = scene.normalize({'layers': [{'type': name}]})
                self.assertEqual(scene.normalize(once), once)

    def test_given_is_untouched(self):
        """Test that what was given is not changed."""

        given = {'view': '2d', 'cut': {}, 'layers': [{'type': 'gamut'}]}
        before = json.dumps(given)
        scene.normalize(given)
        self.assertEqual(json.dumps(given), before)

    def test_2d_cut(self):
        """Test that there is always a slice in 2D."""

        self.assertEqual(scene.normalize({'view': '2d'})['cut']['channel'], 'l')
        self.assertEqual(scene.normalize({})['cut']['channel'], '')

    def test_errors(self):
        """Test that whatever makes no sense is refused."""

        self.fails('should be an object', [])
        self.fails("does not have 'nope'", {'nope': 1})
        self.fails("'space' cannot be 'nope'", {'space': 'nope'})
        self.fails("'scale' should be more than 0", {'scale': 0})
        self.fails("'scale' should be a number", {'scale': True})
        self.fails("'size' should be", {'size': [0, 10]})
        self.fails('not a recognized color', {'background': 'nope'})
        self.fails("'distance' should be at least 0.3", {'camera': {'distance': 0.1}})
        self.fails('not a recognized color', {'camera': {'focus': 'nope'}})
        self.fails("'offset' should be three numbers", {'camera': {'offset': [0, 1]}})
        self.fails("'offset' should be a list of numbers", {'camera': {'offset': ['a', 0, 0]}})
        self.fails('Cut: oklch cannot be cut along', {'cut': {'channel': 'a'}})
        self.fails('not a recognized color', {'cut': {'through': 'nope'}})
        self.fails("'range' should be null, or a list", {'cut': {'channel': 'l', 'range': [0.5, 0.5]}})
        self.fails('from the lowest to the highest value of l', {'cut': {'channel': 'l', 'range': [0.5, 0.2]}})
        # Only hues go around
        cut = {'channel': 'h', 'range': [330, 90]}
        self.assertEqual(scene.normalize({'cut': cut})['cut']['range'], [330, 90])
        self.fails("'layers' should be a list", {'layers': {}})
        self.fails("Layer 1: 'type' cannot be 'nope'", {'layers': [{'type': 'nope'}]})
        self.fails("Layer 1: 'type' cannot be None", {'layers': [1]})
        layers = [{'type': 'gamut'}, {'type': 'gamut', 'gamut': ''}]
        self.fails("Layer 2 (gamut): 'gamut' cannot be", {'layers': layers})
        self.fails("'methods' should be a list", {'layers': [{'type': 'gamut-map', 'methods': 'clip'}]})
        self.fails("'fit-options' should be an object", {'fit-options': 1})
        for method, options in (
            ('scale', {'adaptive': 0.5}), ('raytrace', {'pspace': 'nope'}), ('oklch-chroma', {'pspace': 'nope'}),
            ('oklch-chroma', {'jnd': 'nope'}), ('raytrace', {'adaptive': 'nope'})
        ):
            self.fails(f"'fit-options' do not work with {method}", {'fit': method, 'fit-options': options})
        self.fails('Filter: ', {'filter': {'name': 'deutan', 'options': {'method': 'nope'}}})

    def test_tube(self):
        """Test that chroma can be cut, but only laid flat if it is a channel."""

        for view in ('3d', '2d'):
            self.assertEqual(scene.normalize({'view': view, 'cut': {'channel': 'c'}})['cut']['channel'], 'c')
        cut = {'space': 'oklab', 'cut': {'channel': 'chroma'}}
        self.assertEqual(scene.normalize(cut)['cut']['channel'], 'chroma')
        self.fails('cannot be cut along', {'view': '2d', **cut})
        self.fails('cannot be cut along', {'space': 'srgb', 'cut': {'channel': 'chroma'}})


class TestTrim(util.Case):
    """Test leaving out what was left out before."""

    def test_nothing_changed(self):
        """Test a scene that is saved as it was opened."""

        for base in (
            {},
            {'space': 'oklab', 'camera': {'azimuth': 10}, 'layers': [{'type': 'gamut'}]},
            {'filter': {}, 'layers': [{'type': 'colors', 'colors': ['red'], 'visible': False}]}
        ):
            with self.subTest(base=base):
                self.assertEqual(scene.trim(scene.normalize(base), base), {'layers': [], **base})

    def test_changes(self):
        """Test that only changes are added."""

        base = {'layers': [{'type': 'gamut'}]}
        changed = scene.normalize(base)
        changed['space'] = 'oklab'
        changed['cut']['flip'] = True
        changed['layers'][0]['gamut'] = 'rec2020'
        self.assertEqual(
            scene.trim(changed, base),
            {'space': 'oklab', 'cut': {'flip': True}, 'layers': [{'type': 'gamut', 'gamut': 'rec2020'}]}
        )

    def test_other_layers(self):
        """Test that layers that were not there before are complete."""

        changed = scene.normalize({'layers': [{'type': 'colors'}, {'type': 'gamut'}]})
        self.assertEqual(scene.trim(changed, {'layers': [{'type': 'gamut'}]})['layers'], changed['layers'])


class TestSetDefaults(util.Case):
    """Test changing the defaults."""

    def setUp(self):
        """Put everything back once done."""

        before = dict(SCENE)
        self.addCleanup(lambda: SCENE.update(before))

    def test_defaults(self):
        """Test that scenes use them, unless they have something else."""

        scene.set_defaults({'theme': 'light', 'thickness': 2})
        self.assertEqual(scene.normalize({})['theme'], 'light')
        self.assertEqual(scene.normalize({})['thickness'], 2)
        self.assertEqual(scene.normalize({'theme': 'dark'})['theme'], 'dark')
        self.assertEqual(scene.info()['fields']['theme']['default'], 'light')

    def test_fit(self):
        """Test that the default options are only used for the default method."""

        scene.set_defaults({'fit-options': {'adaptive': 0.5}})
        self.assertEqual(scene.normalize({})['fit-options'], {'adaptive': 0.5})
        self.assertEqual(scene.normalize({'fit': 'scale'})['fit-options'], {})
        self.assertEqual(scene.normalize({'fit': 'clip', 'fit-options': {'a': 1}})['fit-options'], {'a': 1})

    def test_errors(self):
        """Test defaults that make no sense."""

        for given in ({'theme': 'nope'}, {'camera': {}}, {'scale': 100}, []):
            with self.subTest(given=given), self.assertRaises(SceneError):
                scene.set_defaults(given)


class TestSpaces(util.Case):
    """Test how color spaces are arranged."""

    def test_layout(self):
        """Test which channels go where."""

        self.assertEqual(SPACES['oklch']['names'], ['h', 'c', 'l'])
        self.assertEqual(SPACES['hsl']['names'], ['h', 's', 'l'])
        self.assertEqual(SPACES['oklab']['names'], ['a', 'b', 'l'])
        self.assertEqual(SPACES['srgb']['names'], ['r', 'g', 'b'])
        self.assertEqual([SPACES[n]['kind'] for n in ('oklch', 'oklab', 'srgb')], ['polar', 'lab', 'rect'])
        self.assertTrue(SPACES['hwb']['shell'])

    def test_place(self):
        """Test that hue goes around."""

        self.assertClose(geometry.place(Color('oklch', [0.5, 0.2, 90]), 'oklch'), [0, 0.2, 0.5])
        self.assertClose(geometry.place(Color('oklab', [0.5, 0.1, -0.2]), 'oklab'), [0.1, -0.2, 0.5])
        self.assertClose(geometry.place(Color('srgb', [0.1, 0.2, 0.3]), 'srgb'), [0.1, 0.2, 0.3])

    def test_round_trip(self):
        """Test getting the color that is at the position of another, in every space."""

        color = Color('color(srgb 0.2 0.5 0.7)')
        for space in CHOICES['solid-spaces']:
            with self.subTest(space=space):
                back = geometry.unplace(geometry.place(color, space), space)
                self.assertClose(back.convert('srgb').coords(), color.coords(), 1e-4)

    def test_probe(self):
        """Test describing a color."""

        self.assertEqual(
            geometry.probe('oklch', geometry.place(Color('red'), 'oklch')), 'oklch(0.628 0.2577 29.23)\n#ff0000'
        )
        self.assertIn('outside srgb', geometry.probe('oklch', [0.4, 0, 0.7]))


class TestFourChannels(util.Case):
    """Test spaces that have too many channels for 3D."""

    def slice(self, space, channel='', layers=({'type': 'gamut'},), at=None, through='', **plane):
        """Plot a slice."""

        cut = {'channel': channel, 'at': at, 'through': through}
        return self.plot(*layers, view='2d', space=space, cut=cut, plane=plane)

    def test_views(self):
        """Test that they are allowed everywhere but in 3D."""

        for space in ('cmyk', 'prismatic'):
            self.fails(f'{space} has too many channels for 3D', {'space': space})
            for view in CHOICES['views']:
                if view != '3d':
                    with self.subTest(space=space, view=view):
                        json.dumps(self.plot(space=space, view=view), allow_nan=False)
            # What layers use has nothing to do with what is shown
            for name in ('interpolate', 'mix', 'average'):
                self.assertTrue(self.plot({'type': name, 'space': space})['plots'][0]['marks'])

    def test_channels(self):
        """Test that charts have every channel, and alpha only if something is transparent."""

        def names(*colors):
            chart = self.plot({'type': 'interpolate', 'colors': [*colors]}, view='channels', space='cmyk')['chart']
            return [p['name'] for p in chart['panels']]

        self.assertEqual(names('red', 'blue'), ['c', 'm', 'y', 'k'])
        self.assertEqual(names('red', 'rgb(0 0 255 / 0.5)'), ['c', 'm', 'y', 'k', 'alpha'])

    def test_prismatic(self):
        """Test that any channel can be held, the one that is left out being the rest."""

        color = Color('orange')
        for channel, names in (('l', 'rgl'), ('r', 'rgl'), ('g', 'rgl'), ('b', 'rbl')):
            with self.subTest(channel=channel):
                lay = self.slice('prismatic', channel)['layout']
                self.assertEqual(''.join(lay['names']), names)
                back = geometry.unplace(geometry.place(color, 'prismatic', lay), 'prismatic', lay)
                self.assertClose(back.convert('srgb').coords(), color.coords(), 1e-6)

    def test_inks(self):
        """Test that two channels are held."""

        lay = self.slice('cmyk')['layout']
        self.assertEqual((lay['names'], lay['fixed']), (['c', 'm', 'k'], 0))
        lay = self.slice('cmyk', 'k', fixed={'c': 0.5})['layout']
        self.assertEqual((lay['names'], lay['fixed']), (['m', 'y', 'k'], 0.5))
        self.assertClose(geometry.unplace([0.1, 0.2, 0.3], 'cmyk', lay).coords(), [0.5, 0.1, 0.2, 0.3])
        self.assertIn('0.5 0.1 0.2 0.3', geometry.probe('cmyk', [0.1, 0.2, 0.3], lay))

    def test_through(self):
        """Test that everything that is held is that of the color."""

        result = self.slice('cmyk', 'm', through='orange', fixed={'y': 0})
        color = Color('orange').convert('cmyk')
        self.assertAlmostEqual(result['at'], color['m'])
        self.assertAlmostEqual(result['layout']['fixed'], color['y'])

    def test_refused(self):
        """Test what cannot be held."""

        for fixed in ({'k': 0}, {'c': 0, 'm': 0}, {'c': '0'}, {'x': 0}):
            with self.subTest(fixed=fixed):
                self.fails("'fixed' should be one of c, m, y", {
                    'view': '2d', 'space': 'cmyk', 'cut': {'channel': 'k'}, 'plane': {'fixed': fixed}
                })
        self.fails("nothing that can be 'fixed'", {'view': '2d', 'space': 'oklch', 'plane': {'fixed': {'c': 0}}})

    def test_gamuts(self):
        """Test that gamuts that lack some inks say that they cannot be shown."""

        given = {'view': '2d', 'space': 'cmyk', 'layers': [
            {'type': 'gamut', 'gamut': 'rec2020'}, {'type': 'gamut', 'gamut': 'pointer-gamut'}
        ]}
        first, second = scene.plot(scene.normalize(given))['plots']
        self.assertNotIn('error', first)
        self.assertIn('not pointer-gamut', second['error'])

    def test_sample(self):
        """Test that colors are those of the inks."""

        lay = self.slice('cmyk', 'k', fixed={'y': 0.5})['layout']
        options = {
            'space': 'cmyk', 'gamut': 'srgb', 'display': 'srgb', 'fit': 'clip', 'fit-options': {}, 'detail': 'draft',
            'full': True, 'filter': None, 'lay': lay
        }
        positions, colors = (memoryview(p).cast('f').tolist() for p in geometry.sample(options, 0, 1))
        for i in range(0, len(positions), 3):
            c, m, k = positions[i:i + 3]
            for ink, value in zip((c, m, 0.5), colors[i:i + 3]):
                self.assertAlmostEqual((1 - ink) * (1 - k), value, 5)


class TestShow(util.Case):
    """Test how colors are shown."""

    def test_fit(self):
        """Test that colors are brought into the display as asked."""

        color = Color('color(display-p3 0 1 0)')
        for method in ('clip', 'raytrace', 'oklch-chroma'):
            given = scene.normalize({'fit': method})
            self.assertClose(geometry.show(color, given), color.convert('srgb').fit(method=method).coords(), 1e-9)
        self.assertClose(geometry.show(color, scene.normalize({'display': 'display-p3'})), [0, 1, 0], 1e-9)

    def test_fit_options(self):
        """Test that options are used for everything that is brought into the display, or within a gamut."""

        color, options = 'color(rec2020 0.1 1 0.2)', {'adaptive': 2}
        plain, given = (scene.normalize({'fit-options': o}) for o in ({}, options))
        expected = Color(color).convert('srgb').fit(method='raytrace', **options).coords()
        self.assertClose(geometry.show(Color(color), given), expected, 1e-9)
        self.assertGreater(max(abs(a - b) for a, b in zip(geometry.show(Color(color), plain), expected)), 0.01)

        cut = {'channel': 'h', 'at': 145}
        for view, layer in (
            ('3d', {'type': 'gamut', 'gamut': 'rec2020'}),
            ('3d', {'type': 'gamut', 'gamut': 'rec2020', 'within': 'srgb'}),
            ('2d', {'type': 'mapped', 'gamut': 'rec2020'}), ('3d', {'type': 'delta-e', 'colors': [color]}),
            ('3d', {'type': 'harmony', 'color': color, 'within': 'srgb'})
        ):
            with self.subTest(layer=layer):
                found = []
                for own in ({}, options):
                    whole = scene.normalize(
                        {'view': view, 'detail': 'draft', 'fit-options': own, 'layers': [layer], 'cut': cut}
                    )
                    one = whole['layers'][0]
                    if layer['type'] == 'gamut':
                        shared = {k: whole[k] for k in (*geometry.SHOWN, 'detail')}
                        rows = {**shared, 'gamut': one['gamut'], 'within': one['within'], 'full': False}
                        found.append(geometry.sample(rows, 58, 59))
                    elif layer['type'] == 'mapped':
                        found.append(geometry.sample_mapped(geometry.lattice(one, whole), 20, 22))
                    elif layer['type'] == 'delta-e':
                        found.append(geometry.sample_surfaces(geometry.surfaces(one, whole), 0, 1))
                    else:
                        found.append(scene.plot(whole)['plots'])
                self.assertNotEqual(*found)

    def test_filter(self):
        """Test that what is shown is filtered, but not what tells things apart."""

        given = scene.normalize({'filter': {'name': 'grayscale'}})
        r, g, b = geometry.show(Color('red'), given)
        self.assertTrue(r == g == b)
        self.assertClose(geometry.tell(Color('red'), given), [1, 0, 0])

    def test_filter_list(self):
        """Test that filters are only a list if there are several."""

        def given(*names):
            return scene.normalize({'filter': [{'name': n} for n in names]})['filter']

        self.assertEqual([f['name'] for f in given('deutan-correct', 'deutan')], ['deutan-correct', 'deutan'])
        self.assertEqual(given('', 'deutan'), scene.normalize({'filter': {'name': 'deutan'}})['filter'])
        for names in ((), ('', '')):
            self.assertEqual(given(*names), scene.normalize({})['filter'])
        for bad in ([{'name': 'deutan'}, {'name': 'nope'}], [{}, {'name': 'deutan', 'options': {'method': 'nope'}}]):
            with self.assertRaisesRegex(SceneError, '^Filter 2: '):
                scene.normalize({'filter': bad})
        with self.assertRaises(SceneError):
            scene.normalize({'filter': 'deutan'})

    def test_filter_trim(self):
        """Test that saving filters leaves out what doesn't have to be there."""

        one, two = {'name': 'sepia'}, [{'name': 'deutan-correct', 'options': {}}, {'name': 'deutan'}]
        short = [{'name': 'deutan-correct'}, {'name': 'deutan'}]
        for base, new, expected in (
            (two, two, two), (one, two, short), ({}, two, short), (two, one, one), (two, {}, None),
            (two, [two[1], two[0]], [short[1], short[0]])
        ):
            with self.subTest(base=base, new=new):
                saved = scene.trim(scene.normalize({'filter': new}), {'filter': base})
                self.assertEqual(saved.get('filter'), expected)

    def test_filter_keeps_places(self):
        """Test that a filter does not move anything, nor change what is reported."""

        layer = {'type': 'colors'}
        plain, seen = (self.plot(layer, filter=f)['plots'][0] for f in ({}, {'name': 'deutan'}))
        for a, b in zip(plain['marks'], seen['marks']):
            self.assertEqual(a['point'][:3], b['point'][:3])
            self.assertNotEqual(a['point'][3:], b['point'][3:])
        self.assertEqual([r['text'] for r in plain['report']], [r['text'] for r in seen['report']])


class TestSample(util.Case):
    """Test sampling solids."""

    def sample(self, start=0, stop=1, **options):
        """Get the positions and colors, as numbers."""

        given = {
            'space': 'srgb', 'gamut': 'srgb', 'display': 'srgb', 'fit': 'clip', 'fit-options': {}, 'detail': 'draft',
            'full': False
        }
        return [
            memoryview(part).cast('f').tolist()
            for part in geometry.sample({**given, 'filter': None, **options}, start, stop)
        ]

    def test_black(self):
        """Test that solids go down to black, or the darkest slice, which is at 0.002, would be cut open."""

        for gamut in ('srgb', 'srgb-linear', 'rec2020', 'prophoto-rgb', 'macadam-limits', 'visible-spectrum'):
            with self.subTest(gamut=gamut):
                lights = DETAIL['draft'][2]
                positions = self.sample(0, 72, space='oklch', gamut=gamut)[0]
                lowest = [positions[i + 2] for i in range(0, len(positions), 3 * (lights + 1))]
                self.assertLess(max(v for v in lowest if v == v), 0.001)

    def test_edge(self):
        """Test that the fold next to blue is found in all rows, or a slice through it has a spike in some."""

        blue = Color('blue').convert('oklch')['h']
        hues, radii, lights = DETAIL['normal']
        start = hues * 2 // 3
        for gamut in ('srgb', 'srgb-linear'):
            positions = self.sample(start - 1, start + 1, space='oklch', gamut=gamut, detail='normal')[0]
            for l in range(1, lights // 2):
                with self.subTest(gamut=gamut, row=l):
                    places = [((n * (radii + 1) + radii) * (lights + 1) + l) * 3 for n in range(2)]
                    beside, at = [math.degrees(math.atan2(positions[i + 1], positions[i])) % 360 for i in places]
                    self.assertAlmostEqual(at, blue, 3)
                    # Hues go up at first on the way to cyan
                    self.assertGreater(beside, blue + 0.02)

    def test_saturated(self):
        """Test that solids don't end in a tip if colors are just as saturated all the way to black and white."""

        _, radii, lights = DETAIL['draft']
        for space, ends in (('hsl', (0, 1)), ('hsluv', (0, 1)), ('okhsl', (0, 1)), ('hsv', (0,))):
            for gamut in ('srgb', 'srgb-linear'):
                positions = self.sample(0, 72, space=space, gamut=gamut)[0]
                high = 100 if space == 'hsluv' else 1
                for end in ends:
                    with self.subTest(space=space, gamut=gamut, end=end):
                        first = (radii * (lights + 1) + end * lights) * 3
                        rim = [positions[i:i + 3] for i in range(first, len(positions), (radii + 1) * (lights + 1) * 3)]
                        self.assertEqual(len(rim), 72)
                        self.assertTrue(all(abs(math.hypot(x, y) / high - 1) < 0.01 for x, y, _ in rim))
                        self.assertTrue(all(abs(z / high - end) < 0.001 for *_, z in rim))

    def test_white(self):
        """Test that white is all around HWB, as if it was all in one place, it would be drawn over all other colors."""

        _, radii, lights = DETAIL['draft']
        for gamut in ('srgb', 'srgb-linear'):
            positions = self.sample(0, 72, space='hwb', gamut=gamut)[0]
            for r in (0, 1, radii):
                with self.subTest(gamut=gamut, r=r):
                    first = (r * (lights + 1) + lights) * 3
                    rim = [positions[i:i + 3] for i in range(first, len(positions), (radii + 1) * (lights + 1) * 3)]
                    self.assertEqual(len(rim), 72)
                    self.assertTrue(all(abs(math.hypot(x, y) - 1) < 0.001 and abs(z) < 0.001 for x, y, z in rim))
                    hues = sorted(math.degrees(math.atan2(y, x)) % 360 for x, y, _ in rim)
                    self.assertLess(max(b - a for a, b in pairwise([*hues, hues[0] + 360])), 10)
                    # How close to white a color still has a hue depends on the version of ColorAide
                    self.assertTrue(all(math.hypot(x, y) < 1 - 1e-6 for x, y, _ in rim))

    def test_size(self):
        """Test that there is a point for every place in the lattice, also when it is done in parts."""

        _, radii, lights = DETAIL['draft']
        positions, colors = self.sample(0, 2)
        self.assertEqual(len(positions), 2 * (radii + 1) * (lights + 1) * 3)
        self.assertEqual(len(colors), len(positions))
        first, second = self.sample(0, 1)[1], self.sample(1, 2)[1]
        self.assertEqual(str(colors), str([*first, *second]))

    def test_own_space(self):
        """Test that colors are where they should be, the surface of sRGB in sRGB being the surface of a cube."""

        for place, color in zip(*self.sample()):
            self.assertEqual(math.isnan(place), math.isnan(color))
            if not math.isnan(place):
                self.assertAlmostEqual(place, color, 5)

    def test_full(self):
        """Test that the inside is only there when asked for."""

        self.assertTrue(any(map(math.isnan, self.sample()[0])))
        self.assertFalse(any(map(math.isnan, self.sample(full=True)[0])))

    def test_extremes(self):
        """Test that only what is infinite or not a number is missing, no matter how large anything else is."""

        for value, kept in ((1e7, True), (-1e30, True), (1e39, False), (math.inf, False), (math.nan, False)):
            with self.subTest(value=value), mock.patch.object(geometry, 'point', return_value=[value, 0, 0, 1, 1, 1]):
                positions, _ = self.sample(full=True)
                self.assertEqual(all(map(math.isfinite, positions)), kept)
                self.assertEqual(all(map(math.isnan, positions)), not kept)

    def test_gamuts(self):
        """Test that every gamut has something to show."""

        for gamut in CHOICES['gamuts']:
            with self.subTest(gamut=gamut):
                positions, _ = self.sample(gamut=gamut, space='oklab')
                self.assertGreater(sum(map(math.isfinite, positions)), len(positions) / 10)

    def test_peak(self):
        """Test that the brightest white of any gamut has the luminance that was asked for."""

        for gamut in CHOICES['gamuts']:
            with self.subTest(gamut=gamut):
                values, _ = self.sample(gamut=gamut, space='xyz-d65', stop=1, peak=1000)
                plain, _ = self.sample(gamut=gamut, space='xyz-d65', stop=1)
                # Those of real surfaces are never white
                most = max(plain[1::3]) if gamut in Color.GAMUT_MAP else 1
                self.assertAlmostEqual(max(v for v in values[1::3] if v == v) / (1000 / 203 * most), 1, places=4)
        # It is the same light, only more of it
        values, _ = self.sample(gamut='rec2020', space='xyz-d65', stop=6, peak=812)
        plain, _ = self.sample(gamut='rec2020', space='xyz-d65', stop=6)
        for a, b in zip(values, plain):
            if not math.isnan(b):
                self.assertAlmostEqual(a, b * 4, places=5)

    def test_peak_within(self):
        """Test that what is brighter can be brought back."""

        values, _ = self.sample(gamut='srgb', space='srgb', stop=1, peak=1000, within='srgb')
        self.assertLess(max(v for v in values if v == v), 1.0001)

    def test_peak_outline(self):
        """Test that a brighter gamut has more colors that are just as bright."""

        def outline(**layer):
            layers = [{'type': 'gamut', 'gamut': 'rec2020', **layer}]
            return scene.plot(scene.normalize({'view': 'cie', 'layers': layers}))['plots'][0]

        # Four times the light at four times the peak is the same
        for a, b in (({'luminance': [0.8]}, {'luminance': [0.2]}), ({'lightness': [120]}, None)):
            if b is None:
                bright = Color('lab-d65', [120, 0, 0]).Y()
                b = {'luminance': [bright / 4]}
            ours, plain = (p['regions'][0] for p in (outline(peak=812, **a), outline(**b)))
            for key in ours.keys() - {'label'}:
                self.assertEqual(json.dumps(util.rounded(ours[key])), json.dumps(util.rounded(plain[key])))
        # Without either, it is only about chromaticity
        ours, plain = (outline(**o)['regions'][0] for o in ({'peak': 1000}, {}))
        self.assertEqual({**ours, 'label': ''}, {**plain, 'label': ''})
        self.assertEqual(ours['label'], 'rec2020 1000 cd/m²')
        # There is nothing past the peak
        self.assertIn('between 0 and 4,', outline(peak=812, luminance=[4])['error'])
        self.assertIn('Lightness should be between 0 and', outline(peak=812, lightness=[180])['error'])

    def test_peak_errors(self):
        """Test what can't be brighter."""

        for peak, space, text in ((0, 'oklch', 'more than 0'), (-5, 'oklch', 'more than 0'), (1000, 'cmyk', 'cmyk')):
            with self.subTest(peak=peak, space=space):
                layers = [{'type': 'gamut', 'gamut': 'prophoto-rgb', 'peak': peak}]
                plots = scene.plot(scene.normalize({'view': '2d', 'space': space, 'layers': layers}))['plots']
                self.assertIn(text, plots[0]['error'])
        for kind, view in (('slice', '3d'), ('volume', '3d'), ('area', '2d')):
            with self.subTest(kind=kind):
                layers = [{'type': kind, 'peak': 0}]
                plots = scene.plot(scene.normalize({'view': view, 'space': 'oklch', 'layers': layers}))['plots']
                self.assertIn('more than 0', plots[0]['error'])

    def test_within(self):
        """Test that a solid can be brought into another gamut, leaving what already was inside as it is."""

        for gamut, within in (
            ('rec2020', 'macadam-limits'), ('prophoto-rgb', 'visible-spectrum'), ('display-p3', 'srgb')
        ):
            with self.subTest(gamut=gamut, within=within):
                before, _ = self.sample(gamut=gamut, space='xyy', stop=6)
                after, _ = self.sample(gamut=gamut, space='xyy', stop=6, within=within)
                moved = 0
                for i in range(0, len(before), 3):
                    old, new = before[i:i + 3], after[i:i + 3]
                    if math.isnan(old[0]):
                        continue
                    # What is visible has a tolerance of its own, which is right where colors are brought to
                    allowed = {'xy_tolerance': 2e-3} if within == 'visible-spectrum' else {}
                    self.assertTrue(geometry.unplace(new, 'xyy').in_gamut(within, tolerance=1e-3, **allowed))
                    if geometry.unplace(old, 'xyy').in_gamut(within, tolerance=0):
                        self.assertClose(old, new, 1e-5)
                    else:
                        moved += 1
                self.assertGreater(moved, 0)


def lab_hue(colors, gray):
    """Get how far hues that should be 9 degrees apart are from that, trying every place that they could start at."""

    off = [math.degrees(math.atan2(c['b'] - gray['b'], c['a'] - gray['a'])) - i * 9 for i, c in enumerate(colors)]
    errors = (
        math.sqrt(statistics.fmean(((o - start / 10 + 180) % 360 - 180) ** 2 for o in off)) for start in range(3600)
    )
    return f'{min(errors):.1f}°'


class TestPlot(util.Case):
    """Test plotting layers."""

    def test_everywhere(self):
        """Test every layer in every view. It is either drawn or it says where it can be found."""

        for view in CHOICES['views']:
            for name in LAYERS:
                with self.subTest(view=view, layer=name):
                    result = self.plot({'type': name}, view=view)
                    # The page would not be able to read anything else
                    json.dumps(result, allow_nan=False)
                    p = result['plots'][0]
                    curves = result['chart'] and result['chart']['curves']
                    drawn = bool(p['marks'] or p['lines'] or p['regions'] or curves)
                    if (name == 'gamut' and view in ('3d', '2d')) or (
                        name in ('slice', 'volume') and view == '3d'
                    ) or (name, view) == ('area', '2d'):
                        # Solids are sampled separately
                        self.assertEqual(p['report'], [])
                    elif (name, view) == ('mapped', '2d'):
                        # And so is what is mapped
                        self.assertTrue(p['field'])
                    else:
                        self.assertEqual(drawn, view in LAYERS[name].views)
                        self.assertTrue(drawn or p['report'])

    def test_slice(self):
        """Test that slices know where they are."""

        def find(space='oklch', **options):
            return self.plot({'type': 'slice', **options}, space=space)['plots'][0]['slice']

        self.assertEqual(find(), {'channel': 'l', 'at': None})
        self.assertEqual(find(channel='h', at=30), {'channel': 'h', 'at': 30})
        self.assertEqual(find('srgb'), {'channel': 'b', 'at': None})
        # A color is more specific than a position
        color = Color('orange').convert('oklch')
        for channel in ('l', 'h'):
            with self.subTest(channel=channel):
                self.assertAlmostEqual(find(channel=channel, at=0, through='orange')['at'], color[channel])
        self.fails("Layer 1 (slice): oklch cannot be cut along 'x'", {'layers': [{'type': 'slice', 'channel': 'x'}]})

    def test_volume(self):
        """Test that volumes know what they are between."""

        def find(space='oklch', **options):
            return self.plot({'type': 'volume', **options}, space=space)['plots'][0]

        self.assertEqual(find()['slice'], {'channel': 'l', 'at': None, 'range': None, 'flip': False})
        self.assertEqual(find(at=0.3, flip=True)['slice'], {'channel': 'l', 'at': 0.3, 'range': None, 'flip': True})
        self.assertAlmostEqual(find(through='blue')['slice']['at'], 0.452, places=3)
        self.assertEqual(find(range=[0.2, 0.5])['slice']['range'], [0.2, 0.5])
        # Only hues go around
        self.assertEqual(find(channel='h', range=[330, 90])['slice']['range'], [330, 90])
        self.assertEqual(find('oklab', channel='hue', range=[330, 90])['slice']['range'], [330, 90])
        plots = scene.plot(scene.normalize({'layers': [{'type': 'volume', 'range': [0.5, 0.2]}]}))['plots']
        self.assertIn('from the lowest to the highest value of l', plots[0]['error'])
        for wrong in ([0.5, 0.5], [0.5], ['a', 1], 0.5):
            with self.subTest(range=wrong):
                self.fails("'range' should be null, or a list", {'layers': [{'type': 'volume', 'range': wrong}]})
        self.fails("Layer 1 (volume): oklch cannot be cut along 'x'", {'layers': [{'type': 'volume', 'channel': 'x'}]})

    def test_area(self):
        """Test what areas can be limited by."""

        def find(space, ranges):
            given = {'view': '2d', 'space': space, 'layers': [{'type': 'area', 'ranges': ranges}]}
            return scene.plot(scene.normalize(given))['plots'][0].get('error')

        for space, ranges in (
            ('oklch', {}), ('oklch', {'l': [0.2, 0.5], 'c': [0, 0.1], 'h': [330, 90]}), ('oklch', {'c': None}),
            ('oklab', {'chroma': [0.1, 0.2], 'a': [-0.1, 0.1]}), ('cmyk', {'k': [0, 0.5]}), ('srgb', {'r': [0, 0.5]})
        ):
            with self.subTest(space=space, ranges=ranges):
                self.assertIsNone(find(space, ranges))
        for space, ranges, text in (
            ('oklch', {'x': [0, 1]}, "cannot have 'x', only: h, c, l"),
            ('oklch', {'chroma': [0, 1]}, "cannot have 'chroma'"),
            ('oklch', {'l': [0.5, 0.2]}, 'The range of l should go from the lowest to the highest value'),
            ('oklab', {'chroma': [0.5, 0.2]}, 'The range of chroma should go from the lowest'),
            ('oklch', {'l': [0.5]}, 'The range of l should be null, or a list'),
            ('oklch', {'l': 0.5}, 'The range of l should be null, or a list')
        ):
            with self.subTest(space=space, ranges=ranges):
                self.assertIn(text, find(space, ranges) or '')

    def test_every_space(self):
        """Test that things can be placed in every space."""

        for space in SPACES:
            for view in ('3d', '2d') if space in CHOICES['solid-spaces'] else ('2d',):
                with self.subTest(space=space, view=view):
                    p = self.plot({'type': 'colors', 'colors': ['orange']}, space=space, view=view)['plots'][0]
                    self.assertEqual(len(p['marks']), 1)

    def test_titles(self):
        """Test that legends use the title of a layer, and what it is, or what is different, without one."""

        p = self.plot(
            {'type': 'gamut', 'gamut': 'rec2020', 'title': 'TV', 'peak': 1000},
            {'type': 'gamut', 'title': 'Old', 'lightness': [50, 70]},
            {'type': 'gamut'},
            view='cie'
        )['plots']
        self.assertEqual([r['label'] for q in p for r in q['regions']], ['TV', 'Old L*=50', 'Old L*=70', 'srgb'])
        p = self.plot(
            {'type': 'delta-e', 'title': 'Strict'}, {'type': 'delta-e', 'method': '76'}, view='2d', cut={'channel': 'l'}
        )['plots']
        self.assertEqual([k['label'] for q in p for k in q['keys']], ['Strict', 'ΔE 76'])

        easings = [{'type': 'easing', 'easing': 'linear', 'title': 'Steady'}, {'type': 'easing', 'easing': 'ease'}]
        chart = self.plot(*easings, view='easing')['chart']
        self.assertEqual([k['label'] for k in chart['keys']], ['Steady', 'ease'])
        self.assertEqual(self.plot(easings[0], view='easing')['chart']['name'], 'Steady')

        # These have nothing to tell apart if there is only one
        for view, expected, layers in (
            ('channels', ['Mine', 'oklab'], [
                {'type': 'interpolate', 'colors': ['red', 'blue'], 'space': 'srgb'},
                {'type': 'interpolate', 'colors': ['red', 'blue'], 'space': 'oklab'}
            ]),
            ('contrast', ['text', 'Mine', 'black'], [
                {'type': 'contrast', 'background': 'white'}, {'type': 'contrast', 'background': 'black'}
            ]),
            ('mapping', ['original', 'clip, Mine', 'clip, display-p3'], [
                {'type': 'gamut-sweep', 'methods': ['clip'], 'gamut': 'srgb'},
                {'type': 'gamut-sweep', 'methods': ['clip'], 'gamut': 'display-p3'}
            ])
        ):
            with self.subTest(view=view):
                layers[0]['title'] = 'Mine'
                strips = self.plot(*layers, view=view)['chart']['strips']
                self.assertEqual([s['label'] for s in strips], expected)
                strips = self.plot(layers[0], view=view)['chart']['strips']
                self.assertFalse(any('Mine' in s['label'] for s in strips))

    def test_hidden(self):
        """Test that a hidden layer has nothing."""

        p = self.plot({'type': 'colors', 'visible': False})['plots'][0]
        self.assertEqual((p['marks'], p['lines'], p['report']), ([], [], []))

    def test_failure(self):
        """Test that a layer that fails leaves the others alone."""

        plots = scene.plot(scene.normalize({
            'layers': [{'type': 'colors', 'colors': ['nope']}, {'type': 'colors', 'colors': ['red']}]
        }))['plots']
        self.assertIn('not a recognized color', plots[0]['error'])
        self.assertNotIn('error', plots[1])
        self.assertEqual(len(plots[1]['marks']), 1)

    def test_colors(self):
        """Test that colors are where they should be."""

        marks = self.plot({'type': 'colors', 'colors': ['red']}, space='oklab')['plots'][0]['marks']
        light, a, b = Color('red').convert('oklab').coords()
        self.assertClose(marks[0]['point'], [a, b, light, 1, 0, 0])

    def test_interpolate(self):
        """Test that a path goes through what ColorAide has."""

        layer = {'type': 'interpolate', 'colors': ['red', 'blue'], 'space': 'oklab', 'steps': 3}
        p = self.plot(layer, space='oklab')['plots'][0]
        middle = geometry.place(Color('red').mix('blue', space='oklab'), 'oklab')
        # The colors themselves, and the steps between them
        self.assertEqual(len(p['marks']), 5)
        self.assertTrue(any(math.dist(m['point'][:3], middle) < 1e-6 for m in p['marks']))
        points = p['lines'][0]['points']
        self.assertClose(points[0][:3], geometry.place(Color('red'), 'oklab'))
        self.assertClose(points[-1][:3], geometry.place(Color('blue'), 'oklab'))

    def test_average(self):
        """Test that the average is the one of ColorAide."""

        colors = ['red', 'yellow', 'blue']
        p = self.plot({'type': 'average', 'colors': colors, 'space': 'oklab'}, space='oklab')['plots'][0]
        expected = geometry.place(Color.average(colors, space='oklab'), 'oklab')
        self.assertTrue(any(math.dist(m['point'][:3], expected) < 1e-6 for m in p['marks']))

    def test_mix(self):
        """Test that a mix of more than two colors depends on the weights."""

        layer = {'type': 'mix', 'colors': ['red', 'blue'], 'weights': [1, 0], 'space': 'oklab'}
        p = self.plot(layer, space='oklab')['plots'][0]
        self.assertTrue(p['report'][0]['text'].startswith(Color('red').convert('oklab').to_string(precision=4)))

    def test_options(self):
        """Test options that layers do not use by default."""

        for name, options, views in (
            ('interpolate', {'easing': 'ease-in', 'labels': True}, ('3d', '2d', 'cie', 'channels')),
            ('interpolate', {'colors': ['red', 'blue', 'lime'], 'options': {'padding': 0.1}}, ('channels',)),
            ('harmony', {'name': 'rectangle', 'spokes': True}, ('3d', '2d', 'cie')),
            ('harmony', {'within': 'srgb', 'space': 'oklch'}, ('3d', '2d')),
            ('mix', {'pairs': False, 'labels': True}, ('3d', 'cie')),
            ('average', {'weights': [1, 2, 3]}, ('3d', 'cie')),
            ('colors', {'connect': True, 'labels': True}, ('3d', '2d', 'cie')),
            ('gamut-map', {'path': True}, ('3d', '2d', 'cie')),
            ('gamut-map', {'trace': True}, ('3d', '2d', 'cie')),
            ('gamut-map', {'trace': True, 'options': {'pspace': 'lch-d65'}}, ('3d', '2d')),
            ('gamut', {'lightness': [50], 'gamut': 'pointer-gamut'}, ('cie',)),
            ('gamut', {'lightness': [20, 80], 'gamut': 'macadam-limits'}, ('cie',)),
            ('gamut', {'luminance': [0.2, 0.8], 'gamut': 'macadam-limits'}, ('cie',)),
            ('gamut', {'gamut': 'hpluv'}, ('cie',)),
            ('gamut', {'lightness': [50], 'gamut': 'hpluv'}, ('cie',)),
            ('reflectance', {'colors': ['blue', 'yellow'], 'steps': 3}, ('reflectance',)),
            ('reflectance', {'parts': True}, ('reflectance',)),
            ('interpolate', {'extrapolate': True, 'at': [-0.5, 0.3, 1.5], 'labels': True}, (
                '3d', '2d', 'cie', 'channels'
            )),
            ('interpolate', {'extrapolate': True, 'options': {'domain': [-1, 0, 3], 'padding': 0.1}}, (
                '3d', 'channels'
            )),
            ('easing', {'easing': 'cubic-bezier(0.68, -0.6, 0.32, 1.6)', 'extrapolate': True}, ('easing',)),
            ('temperature', {'temperatures': [], 'colors': ['white', 'orange']}, ('cie',)),
            ('dominant-wavelength', {'wavelengths': [500, 600]}, ('cie',)),
            ('delta-e', {'colors': ['red', 'blue'], 'method': '76'}, ('3d', '2d', 'cie')),
            ('munsell', {'value': [2, 9], 'chroma': [4, 30], 'dots': True}, ('3d', '2d', 'cie')),
            ('munsell', {'rings': False, 'spokes': False, 'dots': True, 'within': ''}, ('3d', '2d', 'cie')),
        ):
            for view in views:
                with self.subTest(name=name, options=options, view=view):
                    result = self.plot({'type': name, **options}, view=view)
                    json.dumps(result, allow_nan=False)
                    p = result['plots'][0]
                    self.assertTrue(p['marks'] or p['lines'] or p['regions'] or result['chart']['curves'])

    def test_trace(self):
        """Test that the steps of ray tracing are only there when asked for."""

        plain, traced = (
            self.plot({'type': 'gamut-map', 'trace': on}, view='2d')['plots'][0] for on in (False, True)
        )
        self.assertGreater(len(traced['lines']), len(plain['lines']))
        self.assertTrue(any('hit 1' in m['label'] for m in traced['marks']))

    def map_slice(self, layer=None, **options):
        """Get where the colors of a slice are, and what they are mapped to."""

        given = scene.normalize({
            'view': '2d', 'space': 'oklch', 'detail': 'draft',
            'layers': [{'type': 'mapped', **(layer or {})}],
            **options
        })
        lattice = geometry.lattice(given['layers'][0], given)
        places, colors = (array('f', b) for b in geometry.sample_mapped(lattice, 0, lattice['grid'][1] + 1))
        return lattice, [*zip(*[iter(places)] * 2)], [*zip(*[iter(colors)] * 3)]

    def test_mapped(self):
        """Test that colors of a slice are what ColorAide maps them to, no matter if they were inside."""

        for method, options in (('raytrace', {'adaptive': 0.5}), ('clip', {}), ('oklch-chroma', {})):
            with self.subTest(method=method):
                _, places, colors = self.map_slice(
                    {'method': method, 'options': options}, cut={'channel': 'h', 'at': 150}
                )
                for (c, l), rgb in [*zip(places, colors)][::97]:
                    color = Color('oklch', [l, c, 150]).convert('srgb').fit('srgb', method=method, **options)
                    for a, b in zip(rgb, color.coords(nans=False)):
                        self.assertAlmostEqual(a, b, 4)

    def test_mapped_range(self):
        """Test how much of a slice is mapped."""

        def reach(plane, channel='h', space='oklch'):
            lattice = self.map_slice(plane=plane, cut={'channel': channel}, space=space)[0]
            return lattice['x'], lattice['y']

        # As far as channels go
        self.assertEqual(reach({}), ([0, 0.4], [0, 1]))
        self.assertEqual(reach({'opposite': True}), ([-0.4, 0.4], [0, 1]))
        self.assertEqual(reach({}, 'l'), ([0, 360], [0, 0.4]))
        self.assertEqual(reach({}, 'c'), ([0, 360], [0, 1]))
        self.assertEqual(reach({}, 'b', 'srgb'), ([0, 1], [0, 1]))
        # All that is asked for, but there is no less chroma than none, and nothing is darker than black
        self.assertEqual(reach({'x': [-1, 2], 'y': [-1, 0.5]}), ([0, 2], [0, 0.5]))
        self.assertEqual(reach({'x': [-90, 90], 'y': [-1, 2], 'polar': False}, 'l'), ([0, 90], [0, 2]))
        self.assertEqual(reach({'x': [-1, 2], 'y': [-1, 2]}, 'b', 'srgb'), ([-1, 2], [-1, 2]))
        # A color wheel that is seen up close is not walked around anymore, and covers at least what is asked for
        x, y = reach({'x': [0.1, 0.2], 'y': [0, 0.1]}, 'l')
        self.assertTrue(x[0] <= 0.1 and x[1] >= 0.2 and y[0] <= 0 and y[1] >= 0.1)
        # If both axes have the same scale there is more to see, unless they are stretched, which wheels never are
        plane = {'x': [0.1, 0.2], 'y': [0, 0.3]}
        self.assertLess(reach(plane, 'l', 'oklab')[0][0], 0)
        self.assertEqual(reach({**plane, 'stretch': True}, 'l', 'oklab'), (plane['x'], plane['y']))
        self.assertEqual(reach({**plane, 'stretch': True}, 'l'), reach(plane, 'l'))

    def test_mapped_spaces(self):
        """Test that all slices of every kind of space can be mapped."""

        for space in ('oklch', 'lab-d65', 'hsl', 'hwb', 'srgb', 'cmyk', 'prismatic'):
            for channel in SPACES[space]['slices']:
                with self.subTest(space=space, channel=channel):
                    lattice, places, colors = self.map_slice(space=space, cut={'channel': channel})
                    self.assertEqual(len(places), math.prod(n + 1 for n in lattice['grid']))
                    self.assertTrue(all(0 <= v <= 1 for rgb in colors for v in rgb))

    def test_mapped_failure(self):
        """Test that options which can't work are reported, instead of all colors being missing."""

        layer = {'type': 'mapped', 'options': {'adaptive': 'nope'}}
        plots = scene.plot(scene.normalize({'view': '2d', 'space': 'oklch', 'layers': [layer]}))['plots']
        self.assertTrue(plots[0]['error'])
        self.fails("'method' cannot be 'nope'", {'view': '2d', 'layers': [{'type': 'mapped', 'method': 'nope'}]})

    def test_palette_is_distinct(self):
        """Test that the first colors of a palette can be told apart by everyone."""

        for theme, colors in geometry.PALETTE.items():
            # Gamuts and curves only differ in what curves leave out
            self.assertEqual(charts.CURVES[theme], [c for c in colors if not Color(c).is_achromatic()])
            for kind in ('', 'protan', 'deutan', 'tritan'):
                seen = [Color(c).filter(kind) if kind else Color(c) for c in colors[:6]]
                for a, b in combinations(seen, 2):
                    with self.subTest(theme=theme, kind=kind, colors=(str(a), str(b))):
                        self.assertGreater(a.delta_e(b, method='2000'), 5)

    def test_palette_of_curves(self):
        """Test that curves get their colors from the palette of the theme."""

        layers = [{'type': 'easing', 'easing': name} for name in ('ease', 'linear')]
        for theme in ('dark', 'light'):
            chart = self.plot(*layers, view='easing', theme=theme)['chart']
            self.assertEqual({c['series'] for c in chart['curves']}, {0, 1})
            for color, given in zip(chart['palette'], charts.CURVES[theme], strict=True):
                for a, b in zip(color, Color(given).coords()):
                    self.assertAlmostEqual(a, b)

    def test_mapped_at(self):
        """Test that a slice that was not told where to be has a place, as there may not be a gamut to go by."""

        layer = {'type': 'mapped'}
        self.assertEqual(self.plot(layer, view='2d', space='oklch', cut={'channel': 'l'})['at'], 0.5)
        self.assertEqual(self.plot(layer, view='2d', space='oklch', cut={'channel': 'h'})['at'], 0)
        self.assertIsNone(self.plot({'type': 'gamut'}, view='2d', space='oklch', cut={'channel': 'l'})['at'])

    def test_outside(self):
        """Test that only colors that are outside of the gamut are diamonds."""

        def diamonds(gamut):
            layer = {'type': 'gamut-map', 'colors': ['red', 'color(display-p3 0 1 0)'], 'gamut': gamut}
            return [m['shape'] == 'diamond' for m in self.plot(layer)['plots'][0]['marks']]

        self.assertEqual(diamonds('srgb'), [False, False, True, False])
        self.assertEqual(diamonds('display-p3'), [False] * 4)

    def test_off_slice(self):
        """Test that only colors that are not on the slice are pentagons."""

        layer = {'type': 'delta-e', 'colors': ['#5080c0', '#a03020']}
        shown = self.plot(layer, view='2d', space='oklab', cut={'channel': 'l', 'through': '#5080c0'})
        self.assertEqual([m['shape'] for m in shown['plots'][0]['marks']], ['circle', 'pentagon'])

    def test_reduction(self):
        """Test that all of the path is shown if asked for, which ends at the lightness that is aimed for."""

        def ends(**options):
            layer = {'type': 'gamut-map', 'colors': ['oklch(0.9 0.4 270)'], **options}
            points = self.plot(layer, view='2d', cut={'channel': 'h', 'at': 270})['plots'][0]['lines'][0]['points']
            return [Color('oklch', [p[2], math.hypot(*p[:2]), 270]) for p in (points[0], points[-1])]

        self.assertGreater(ends()[1]['chroma'], 0.01)
        first, last = ends(path=True)
        self.assertAlmostEqual(first['chroma'], 0.4)
        self.assertAlmostEqual(last['chroma'], 0)
        self.assertAlmostEqual(last['lightness'], 0.9)
        last = ends(path=True, options={'adaptive': 0.5})[1]
        self.assertAlmostEqual(last['chroma'], 0)
        self.assertLess(last['lightness'], 0.89)
        # Nothing but ray tracing has such a path
        self.assertGreater(ends(path=True, methods=['clip'])[1]['chroma'], 0.01)

    def test_luminance(self):
        """Test that outlines can be at a luminance, which is the same as being at the lightness that it has."""

        light = Color('xyz-d65', [0, 0.3, 0]).convert('lab-d65')['lightness']
        by_light, by_luminance = (
            self.plot({'type': 'gamut', **options}, view='cie')['plots'][0]['regions']
            for options in ({'lightness': [light]}, {'luminance': [0.3]})
        )
        self.assertEqual(by_light[0]['outline'], by_luminance[0]['outline'])
        self.assertEqual(by_luminance[0]['label'], 'srgb Y=0.3')
        both = self.plot({'type': 'gamut', 'lightness': [50], 'luminance': [0.3]}, view='cie')['plots'][0]
        self.assertEqual([r['label'] for r in both['regions']], ['srgb L*=50', 'srgb Y=0.3'])
        for wrong in (0, 1, 30):
            given = {'view': 'cie', 'layers': [{'type': 'gamut', 'luminance': [wrong]}]}
            self.assertIn('Luminance', scene.plot(scene.normalize(given))['plots'][0]['error'])

    def test_dominant_wavelength(self):
        """Test that wavelengths are those of ColorAide."""

        p = self.plot({'type': 'dominant-wavelength', 'colors': ['red']}, view='cie')['plots'][0]
        self.assertIn(f"dominant {Color('red').wavelength()[0]:.0f} nm", p['report'][0]['text'])

    def test_compare(self):
        """Test that layers that would look the same are told apart."""

        layers = [{'type': 'interpolate', 'method': m} for m in ('linear', 'natural')]
        labels = {c['label'] for c in self.plot(*layers, view='channels')['chart']['curves']}
        self.assertEqual(len(labels), 2)
        layers = [{'type': 'delta-e', 'method': m} for m in ('76', '2000')]
        plots = self.plot(*layers, view='2d', space='lab-d65')['plots']
        self.assertNotEqual(plots[0]['keys'][0]['color'], plots[1]['keys'][0]['color'])
        # Those without any contours are not worth mentioning, and neither is one that is the only one left
        layers.append({'type': 'delta-e', 'method': 'ok', 'distances': [1000]})
        plots = self.plot(*layers, view='2d', space='lab-d65')['plots']
        self.assertEqual([len(p['keys']) for p in plots], [1, 1, 0])
        plots = self.plot(*layers[1:], view='2d', space='lab-d65')['plots']
        self.assertEqual([len(p['keys']) for p in plots], [0, 0])

    def test_harmony(self):
        """Test that a harmony is the one of ColorAide."""

        p = self.plot({'type': 'harmony', 'color': 'orange', 'name': 'triad', 'space': 'oklch'})['plots'][0]
        for m, color in zip(p['marks'], Color('orange').harmony('triad', space='oklch'), strict=True):
            self.assertClose(m['point'][:3], geometry.place(color, 'oklch'))

    def test_munsell(self):
        """Test that Munsell colors are where ColorAide has them."""

        layer = {'type': 'munsell', 'chroma': [4], 'hues': 5, 'within': ''}
        p = self.plot({**layer, 'spokes': False, 'dots': True}, space='oklab')['plots'][0]
        self.assertEqual([entry['text'] for entry in p['labels']], ['5R', '5Y', '5G', '5B', '5P'])
        self.assertEqual(len(p['lines']), 1)
        ring = p['lines'][0]['points']
        self.assertClose(ring[0], ring[-1])
        for m, name in zip(p['marks'], ('5R 5/4', '5Y 5/4', '5G 5/4', '5B 5/4', '5P 5/4', 'N 5/'), strict=True):
            self.assertClose(m['point'][:3], geometry.place(Color(name), 'oklab'))
            if name != 'N 5/':
                self.assertLess(min(math.dist(m['point'][:3], q[:3]) for q in ring), 1e-6)
        # In its own space, there is nothing to disagree on
        p = self.plot({**layer, 'spokes': False}, space='munsell')['plots'][0]
        for x, y, z, *_ in p['lines'][0]['points']:
            self.assertClose([math.hypot(x, y), z], [4, 5])

    def test_munsell_within(self):
        """Test that Munsell colors end exactly where a gamut does."""

        layer = {'type': 'munsell', 'chroma': [8, 30], 'dots': True}
        for within in ('srgb', 'macadam-limits'):
            with self.subTest(within=within):
                p = self.plot({**layer, 'within': within}, space='xyz-d65')['plots'][0]
                self.assertLess(len(p['marks']), 21)
                for q in [m['point'] for m in p['marks']] + [q for e in p['lines'] for q in e['points']]:
                    self.assertTrue(geometry.unplace(q[:3], 'xyz-d65').in_gamut(within, tolerance=1e-6))
                hue = next(e for e in p['lines'] if e['width'] == 2)
                end = geometry.unplace(hue['points'][-1][:3], 'xyz-d65').convert('munsell')
                self.assertFalse(end.set('c', lambda c: c + 0.01).in_gamut(within, tolerance=0))
        p = self.plot({**layer, 'chroma': [30], 'spokes': False, 'dots': False, 'within': 'srgb'})['plots'][0]
        self.assertFalse(p['lines'])
        self.assertIn('nothing', p['report'][0]['text'])

    def test_munsell_slice(self):
        """Test that a slice goes through the first value, unless it was told where to be."""

        layer = {'type': 'munsell', 'value': [3, 7]}
        given = {'view': '2d', 'space': 'lab-d65'}
        gray = Color('N 3/').convert('lab-d65')['l']
        self.assertAlmostEqual(self.plot(layer, **given)['at'], gray, places=4)
        self.assertIsNone(self.plot(layer, **given, cut={'channel': 'l', 'at': 20})['at'])
        self.assertIsNone(self.plot({**layer, 'value': []}, **given)['at'])

    def score(self, space, view='3d', **options):
        """Get the scores of a space, by name."""

        p = self.plot({'type': 'munsell', **options}, space=space, view=view)['plots'][0]
        return dict(entry['text'].split(': ') for entry in p['report'] if ': ' in entry['text'])

    def test_munsell_scores(self):
        """Test measuring how far off a space is from Munsell."""

        several = {'value': [3, 7]}
        own = self.score('munsell', **several)
        self.assertEqual(len(own), 6)
        self.assertEqual({v.strip('%°') for v in own.values()}, {'0.0'})
        # It is the same space, no matter how it is written, and no matter what is drawn
        lab = self.score('lab-d65', **several)
        self.assertEqual(self.score('lch-d65', **several), lab)
        self.assertEqual(self.score('lab-d65', **several, hues=3, rings=False, spokes=False), lab)
        self.assertEqual(self.score('lab-d65', view='2d', **several), lab)
        self.assertGreater(float(self.score('hsl', **several)['Lightness of a value'][:-1]), 1)

        gray = Color('N 5/').convert('lab-d65')
        found = [Color('munsell', [h, 5, 6]).convert('lab-d65') for h in range(0, 360, 9)]
        sizes = [math.hypot(c['a'] - gray['a'], c['b'] - gray['b']) for c in found]
        # With a single ring and value, there is nothing to compare them to
        self.assertEqual(self.score('lab-d65', chroma=[6]), {
            'Chroma around a ring': f'{statistics.pstdev(sizes) / statistics.fmean(sizes):.1%}',
            'Hue from one to the next': lab_hue(found, gray),
            'Lightness of a value': f"{statistics.pstdev([c['l'] for c in [gray, *found]]) / 100:.1%}"
        })

    def test_munsell_scores_drawn(self):
        """Test that scores are only drawn if asked to, and are the same as in the report."""

        layer = {'type': 'munsell', 'value': [3, 7]}
        self.assertIsNone(self.plot(layer, space='oklab')['plots'][0]['scores'])
        for view in ('2d', '3d'):
            p = self.plot({**layer, 'scores': True}, space='oklab', view=view)['plots'][0]
            self.assertIn('3, 7', p['scores']['title'])
            self.assertEqual(dict(p['scores']['rows']), self.score('oklab', **layer))
        p = self.plot({**layer, 'scores': True}, space='srgb')['plots'][0]
        self.assertIsNone(p['scores'])
        self.assertIn('nothing', p['report'][-1]['text'])

    def test_munsell_no_scores(self):
        """Test that there are no scores if there is nothing to measure."""

        for space in ('srgb', 'hwb'):
            self.assertFalse(self.score(space))
        self.assertFalse(self.score('oklab', view='cie'))
        self.assertFalse(self.score('oklab', chroma=[]))
        self.assertFalse(self.score('oklab', chroma=[40], within='srgb'))

    def test_munsell_bad(self):
        """Test values and chromas that there are no colors for, and having none."""

        for options, message in (
            ({'value': [0]}, 'value'), ({'value': [11]}, 'value'),
            ({'chroma': [0]}, 'chroma'), ({'chroma': [-2]}, 'chroma')
        ):
            for view in ('2d', '3d'):
                with self.subTest(options=options, view=view):
                    result = scene.plot(scene.normalize({'view': view, 'layers': [{'type': 'munsell', **options}]}))
                    self.assertIn(message, result['plots'][0]['error'])
        for options in ({'value': []}, {'chroma': []}, {'hues': 0, 'rings': False}):
            self.assertFalse(self.plot({'type': 'munsell', **options})['plots'][0]['lines'])

    def test_hue_names(self):
        """Test naming Munsell hues."""

        for hue, name in ((0, '10RP'), (18, '5R'), (36, '10R'), (45, '2.5YR'), (359.999, '10RP'), (342, '5RP')):
            self.assertEqual(name_hue(hue), name)

    def test_gamut_map(self):
        """Test that colors end up where ColorAide maps them to."""

        color = 'color(display-p3 0 1 0)'
        for method in ('clip', 'raytrace', 'minde-chroma'):
            with self.subTest(method=method):
                p = self.plot({'type': 'gamut-map', 'colors': [color], 'methods': [method]})['plots'][0]
                expected = geometry.place(Color(color).fit('srgb', method=method), 'oklch')
                self.assertTrue(any(math.dist(m['point'][:3], expected) < 1e-6 for m in p['marks']))

    def test_casing(self):
        """Test that lines only have a border if they, or all of them, were asked to."""

        for whole, own, expected in ((0, 0, 0), (0, 1, 1), (1, 0, 1), (1, 1, 1)):
            layer = {'type': 'interpolate', 'casing': bool(own)}
            p = self.plot(layer, casing=bool(whole), view='2d')['plots'][0]
            self.assertEqual(p['casing'], bool(expected))

    def test_stroke(self):
        """Test giving lines a color, which rays already have."""

        gray = list(Color('gray').coords())
        for kind, view in (
            ('interpolate', '3d'), ('harmony', '2d'), ('gamut-map', '2d'), ('munsell', '3d'), ('black-body', 'cie'),
            ('dominant-wavelength', 'cie')
        ):
            with self.subTest(kind=kind):
                lines = self.plot({'type': kind, 'stroke': 'gray'}, view=view)['plots'][0]['lines']
                self.assertTrue(lines)
                for entry in lines:
                    self.assertClose(entry['tint'], gray)
                lines = self.plot({'type': kind}, view=view)['plots'][0]['lines']
                self.assertFalse(any(entry.get('tint') for entry in lines))
        layer = {'type': 'gamut-map', 'trace': True}
        lines = self.plot({**layer, 'stroke': 'gray'})['plots'][0]['lines']
        self.assertEqual(
            [e['tint'] for e in lines if e['tint'] != lines[0]['tint']],
            [e['tint'] for e in self.plot(layer)['plots'][0]['lines'] if e.get('tint')]
        )

    def test_edge(self):
        """Test giving the edges of points a color, on all layers that have any."""

        gray = list(Color('gray').coords())
        views = {'2d': {'view': '2d', 'space': 'lab-d65', 'cut': {'channel': 'l'}}, 'cie': {'view': 'cie'}, '3d': {}}
        pointed = set()
        for kind in LAYERS:
            # Only some have points without asking for them
            layer = {'type': kind, **({'dots': True} if kind == 'munsell' else {})}
            for view, options in views.items():
                p = self.plot(layer, **options)['plots'][0]
                self.assertIsNone(p['edge'])
                if not p['marks']:
                    continue
                pointed.add(kind)
                with self.subTest(kind=kind, view=view):
                    self.assertClose(self.plot({**layer, 'edge': 'gray'}, **options)['plots'][0]['edge'], gray)
        self.assertEqual(pointed, {name for name, layer in LAYERS.items() if 'edge' in layer.fields})

    def test_stroke_bad(self):
        """Test that a color that isn't one is reported by the layer."""

        layers = [{'type': 'interpolate', 'stroke': 'nope'}, {'type': 'gamut'}]
        plots = scene.plot(scene.normalize({'layers': layers}))['plots']
        self.assertIn('nope', plots[0]['error'])
        self.assertNotIn('error', plots[1])

    def test_shade(self):
        """Test giving things a color for every theme."""

        def look(layer, theme, **options):
            result = self.plot(layer, theme=theme, **options)['plots'][0]
            self.assertNotIn('error', result)
            if 'edge' in layer:
                return result['edge']
            return result['tint'] if layer['type'] == 'gamut' else result['lines'][0].get('tint')

        for layer, name, options in (
            ({'type': 'interpolate'}, 'stroke', {}),
            ({'type': 'colors', 'edge': ''}, 'edge', {}),
            ({'type': 'gamut'}, 'color', {}),
            ({'type': 'delta-e'}, 'color', {'view': '2d', 'space': 'lab-d65', 'cut': {'channel': 'l'}})
        ):
            with self.subTest(layer=layer['type']):
                plain = {t: look(layer, t, **options) for t in ('dark', 'light')}
                red, blue = (look({**layer, name: c}, 'dark', **options) for c in ('red', 'blue'))
                self.assertNotEqual(red, blue)
                both = {**layer, name: {'dark': 'red', 'light': 'blue'}}
                self.assertEqual([look(both, t, **options) for t in ('dark', 'light')], [red, blue])
                # The one without is as if there was none at all
                one = {**layer, name: {'light': 'blue'}}
                self.assertEqual([look(one, t, **options) for t in ('dark', 'light')], [plain['dark'], blue])
                empty = {**layer, name: {'dark': '', 'light': ''}}
                self.assertEqual({t: look(empty, t, **options) for t in ('dark', 'light')}, plain)

    def test_palette(self):
        """Test that the colors that tell gamuts apart can be seen in either theme."""

        self.assertEqual(len(geometry.PALETTE['dark']), len(geometry.PALETTE['light']))
        layers = [{'type': 'gamut', 'gamut': name} for name in ('srgb', 'rec2020')]
        # The dark blue is the hardest to see, but it takes nine gamuts to get to it
        for theme, back, least in (('dark', '#3c3c3c', 2.1), ('light', '#ebebeb', 2.9)):
            with self.subTest(theme=theme):
                for color in geometry.PALETTE[theme]:
                    self.assertGreater(Color(color).contrast(back), least)
                plots = self.plot(*layers, view='cie', theme=theme)['plots']
                for p, color in zip(plots, geometry.PALETTE[theme]):
                    self.assertClose(p['regions'][0]['color'], list(Color(color).coords()))

    def test_shade_bad(self):
        """Test that a bad color is found, no matter the theme, and that there are only colors for themes."""

        for kind, name in (('interpolate', 'stroke'), ('colors', 'edge'), ('gamut', 'color')):
            with self.subTest(layer=kind):
                layer = {'type': kind, name: {'dark': 'red', 'light': 'nope'}}
                result = scene.plot(scene.normalize({'theme': 'dark', 'layers': [layer]}))
                self.assertIn('nope', result['plots'][0]['error'])
                for bad in ({'dim': 'red'}, {'dark': 1}, ['red'], None):
                    with self.assertRaises(SceneError):
                        scene.normalize({'layers': [{'type': kind, name: bad}]})

    def test_thickness(self):
        """Test that the thickness of a layer is on top of that of the scene."""

        p = self.plot({'type': 'interpolate', 'thickness': 3}, thickness=2)['plots'][0]
        self.assertEqual(p['thickness'], 6)

    def test_locate(self):
        """Test cutting through a color."""

        at = self.plot(cut={'channel': 'h', 'through': 'red'})['at']
        self.assertAlmostEqual(at, Color('red').convert('oklch')['hue'], 6)
        at = self.plot(cut={'channel': 'l', 'through': 'red'})['at']
        self.assertAlmostEqual(at, Color('red').convert('oklch')['lightness'], 6)
        self.assertIsNone(self.plot()['at'])

    def test_difference_locates(self):
        """Test that the color that differences are from is what is looked at in 2D."""

        at = self.plot({'type': 'delta-e', 'colors': ['#5080c0']}, view='2d', space='oklab')['at']
        self.assertAlmostEqual(at, Color('#5080c0').convert('oklab')['lightness'], 6)

    def test_black_body(self):
        """Test that temperatures are where ColorAide has them."""

        p = self.plot({'type': 'temperature', 'temperatures': [6500]}, view='cie')['plots'][0]
        self.assertClose(p['marks'][0]['point'][:2], Color.blackbody('xyz-d65', 6500, scale=False).xy(), 1e-4)

    def test_white_points(self):
        """Test that white points are where they should be."""

        p = self.plot({'type': 'white-points', 'whites': ['D65']}, view='cie')['plots'][0]
        self.assertClose(p['marks'][0]['point'][:2], [0.3127, 0.329], 1e-6)


class TestDifferences(util.Case):
    """Test lines along which colors are as different."""

    def check(self, method, distance, view='2d', **options):
        """Check that every point is as far as it should be."""

        layer = {'type': 'delta-e', 'colors': ['#5080c0'], 'method': method, 'distances': [distance]}
        result = self.plot(layer, view=view, space='lab-d65', **options)
        color = Color('#5080c0')
        points = [p for line in result['plots'][0]['lines'] for p in line['points']]
        self.assertGreater(len(points), 20)
        for p in points[::5]:
            other = geometry.unplace(p[:3], 'lab-d65')
            self.assertAlmostEqual(color.delta_e(other, method=method), distance, delta=distance * 1e-3)

    def test_methods(self):
        """Test several methods."""

        for method, distance in (('76', 10), ('2000', 10), ('ok', 0.1), ('hyab', 10)):
            with self.subTest(method=method):
                self.check(method, distance)

    def sample(self, space='lab-d65', **options):
        """Get the colors on every surface."""

        given = scene.normalize({'space': space, 'layers': [{'type': 'delta-e', 'resolution': 10, **options}]})
        found = geometry.surfaces(given['layers'][0], given)
        around, shells, steps = found['grid']
        count = len(found['surfaces'])
        values = memoryview(geometry.sample_surfaces(found, 0, around * count)[0]).cast('f')
        self.assertEqual(len(values), count * around * (shells + 1) * (steps + 1) * 3)
        places = [values[i:i + 3].tolist() for i in range(0, len(values), 3)]
        size = (shells + 1) * (steps + 1)
        rows = [places[i + shells * (steps + 1):i + size] for i in range(0, len(places), size)]
        return [
            [geometry.unplace(p, space) for row in rows[n * around:(n + 1) * around] for p in row] for n in range(count)
        ]

    def test_surfaces(self):
        """Test that everything on a surface is as far away as it should be, no matter in which space it is shown."""

        color = Color('#5080c0')
        for method, distance, space in (
            ('76', 10, 'lab-d65'), ('2000', 10, 'lab-d65'), ('ok', 0.1, 'oklch'), ('hyab', 10, 'oklab')
        ):
            with self.subTest(method=method):
                found, = self.sample(space, colors=['#5080c0'], method=method, distances=[distance])
                for other in found:
                    self.assertAlmostEqual(color.delta_e(other, method=method), distance, delta=distance * 2e-3)

    def test_surface_ends(self):
        """Test that surfaces only have colors that can be seen, no matter how large they are."""

        for color in ('black', 'blue', 'white'):
            with self.subTest(color=color):
                found, = self.sample(colors=[color], distances=[60])
                self.assertTrue(all(min(c.convert('xyz-d65').coords()) > -1e-4 for c in found))
                self.assertLess(max(c['lightness'] for c in found), 401)

    def test_surface_count(self):
        """Test that there is one for every distance around every color, except for those that nobody can see."""

        layer = {'type': 'delta-e', 'colors': ['red', 'color(xyz-d65 0 1 0)', 'blue'], 'distances': [5, 10]}
        p = self.plot(layer)['plots'][0]
        self.assertEqual([s[0] for s in p['surfaces']['surfaces']], ['red', 'red', 'blue', 'blue'])
        self.assertEqual(len(p['labels']), 4)
        self.assertIn('nothing around it', ' '.join(r['text'] for r in p['report']))
        self.assertNotIn('surfaces', self.plot(layer, view='2d', space='oklab')['plots'][0])

    def test_resolution(self):
        """Test that the resolution follows the detail unless there is one."""

        for detail, given, steps in (('draft', None, 16), ('fine', None, 48), ('draft', 30, 30)):
            layer = {'type': 'delta-e', 'resolution': given}
            self.assertEqual(self.plot(layer, detail=detail)['plots'][0]['surfaces']['grid'], [steps * 2, 4, steps])
        for wrong in (5, 101, 10.5, 'high'):
            with self.subTest(wrong=wrong), self.assertRaises(SceneError):
                self.plot({'type': 'delta-e', 'resolution': wrong})

    def test_surface_options(self):
        """Test that options that are wrong are reported before anything is sampled."""

        given = {'layers': [{'type': 'delta-e', 'method': '76', 'options': {'space': 'nope'}}]}
        self.assertIn('error', scene.plot(scene.normalize(given))['plots'][0])


class TestCharts(util.Case):
    """Test what is in charts."""

    def curve(self, result, panel=0, label=None):
        """Get a curve."""

        return next(
            c for c in result['chart']['curves'] if c['panel'] == panel and (label is None or c['label'] == label)
        )

    def test_channels(self):
        """Test the values of channels along an interpolation."""

        result = self.plot(
            {'type': 'interpolate', 'colors': ['red', 'blue'], 'space': 'oklab'}, view='channels', space='oklab'
        )
        steps = Color.interpolate(['red', 'blue'], space='oklab')
        for panel in range(3):
            curve = self.curve(result, panel)
            self.assertClose(curve['y'][::20], [steps(x).convert('oklab')[panel] for x in curve['x'][::20]])

    def test_extrapolate(self):
        """Test that channels go on past the first and the last color, which stay where they are."""

        colors = ['red', 'lime', 'blue']
        for method in ('linear', 'natural'):
            layer = {'type': 'interpolate', 'colors': colors, 'space': 'oklab', 'method': method, 'extrapolate': True}
            path = Color.interpolate(colors, space='oklab', method=method, extrapolate=True)
            with self.subTest(method=method):
                result = self.plot({**layer, 'at': [1.25]}, view='channels', space='oklab')
                self.assertEqual(result['chart']['x']['range'], [-0.5, 1.5])
                curve = self.curve(result, 1)
                self.assertClose([curve['x'][0], curve['x'][-1]], [-0.5, 1.5])
                self.assertClose(curve['y'][::50], [path(x)[1] for x in curve['x'][::50]])
                dots = [d for d in result['chart']['dots'] if d['panel'] == 1]
                self.assertClose([d['x'] for d in dots], [1.25, 0, 0.5, 1], 1e-6)
                self.assertClose([d['y'] for d in dots], [path(d['x'])[1] for d in dots], 1e-5)

                points = self.plot(layer, space='oklab')['plots'][0]['lines'][0]['points']
                self.assertClose(points[0][:3], geometry.place(path(-0.5), 'oklab'))
                self.assertClose(points[-1][:3], geometry.place(path(1.5), 'oklab'))

    def test_extrapolate_range(self):
        """Test that it can go as far as wanted."""

        layer = {'type': 'interpolate', 'colors': ['red', 'blue'], 'space': 'oklab', 'extrapolate': True}
        path = Color.interpolate(['red', 'blue'], space='oklab', extrapolate=True)
        for low, high in ((-1, 2), (0.25, 0.5), (1, 3), (-500, 500)):
            with self.subTest(low=low, high=high):
                options = {**layer, 'range': [low, high], 'at': [high]}
                points = self.plot(options, space='oklab')['plots'][0]['lines'][0]['points']
                self.assertClose(points[0][:3], geometry.place(path(low), 'oklab'))
                self.assertClose(points[-1][:3], geometry.place(path(high), 'oklab'))
                self.assertLess(len(points), 2000)
                chart = self.plot(options, view='channels', space='oklab')['chart']
                self.assertClose(chart['x']['range'], [low, high])
                dots = [d for d in chart['dots'] if d['panel'] == 1]
                self.assertClose([d['y'] for d in dots], [path(d['x'])[1] for d in dots], 1e-5)
                self.assertTrue(all(low <= d['x'] <= high for d in dots))

        # There is nothing to go on to otherwise
        chart = self.plot({**layer, 'extrapolate': False, 'range': [-1, 2]}, view='channels')['chart']
        self.assertEqual(chart['x']['range'], [0, 1])
        chart = self.plot({**layer, 'range': [-1, 2]}, layer, view='channels')['chart']
        self.assertEqual({c['label'] for c in chart['curves']}, {'-1 to 2', '-0.5 to 1.5'})
        self.assertIn('-1 to 2', self.failed({**layer, 'range': [-1, 2], 'at': [2.5]}, '3d'))
        self.fails('range', {'layers': [{**layer, 'range': [2, -1]}]})

    def test_extrapolate_option(self):
        """Test that the option of ColorAide does the same, and that paths can be told apart by it."""

        layer = {'type': 'interpolate'}
        a, b = self.plot(
            {**layer, 'extrapolate': True}, {**layer, 'options': {'extrapolate': True}}
        )['plots']
        self.assertEqual(a['lines'], b['lines'])
        chart = self.plot({**layer, 'extrapolate': True}, layer, view='channels')['chart']
        self.assertEqual({c['label'] for c in chart['curves']}, {'extrapolated', 'not extrapolated'})

    def test_at(self):
        """Test that exact positions are marked, if there is something."""

        layer = {'type': 'interpolate', 'colors': ['red', 'blue'], 'space': 'oklab', 'at': [0.3], 'labels': True}
        found = self.plot(layer, space='oklab')['plots'][0]['marks']
        self.assertEqual([m['label'] for m in found], ['0.3', 'red', 'blue'])
        self.assertClose(found[0]['point'][:3], geometry.place(Color('red').mix('blue', 0.3, space='oklab'), 'oklab'))
        for given, view in (
            (layer, '3d'), (layer, 'channels'), ({'type': 'reflectance', 'colors': ['red', 'blue']}, 'reflectance')
        ):
            with self.subTest(view=view):
                self.assertIn('0 to 1', self.failed({**given, 'at': [1.2]}, view))
        self.assertIn('-0.5 to 1.5', self.failed({**layer, 'extrapolate': True, 'at': [1.6]}, '3d'))

    def failed(self, layer, view):
        """Get what is wrong with a layer."""

        return scene.plot(scene.normalize({'view': view, 'layers': [layer]}))['plots'][0]['error']

    def test_reflectance_at(self):
        """Test that exact mixes are named, unlike those that are only steps."""

        layer = {'type': 'reflectance', 'colors': ['blue', 'yellow'], 'steps': 1, 'at': [0.25]}
        chart = self.plot(layer, view='reflectance')['chart']
        self.assertEqual([k['label'] for k in chart['keys']], ['mix 25%', 'blue', 'yellow'])
        self.assertEqual(len(chart['curves']), 4)

        layer = {'type': 'reflectance', 'colors': ['blue', 'yellow', 'red'], 'at': [0.25]}
        labels = [k['label'] for k in self.plot(layer, view='reflectance')['chart']['keys']]
        self.assertEqual(labels[:2], ['mix 25% of blue and yellow', 'mix 25% of yellow and red'])

    def test_easing(self):
        """Test the progress of an easing."""

        curve = self.curve(self.plot({'type': 'easing', 'easing': 'linear'}, view='easing'))
        self.assertClose(curve['x'], curve['y'], 1e-9)

    def test_reflectance(self):
        """Test that white reflects everything."""

        curve = self.curve(self.plot({'type': 'reflectance', 'colors': ['white']}, view='reflectance'))
        self.assertTrue(all(0.95 < v < 1.05 for v in curve['y']))

    def sweep(self, **options):
        """Get a gamut mapping chart."""

        return self.plot({'type': 'gamut-sweep', 'methods': ['clip', 'raytrace'], **options}, view='mapping')

    def test_mapping(self):
        """Test that shifts are what ColorAide's gamut mapping causes."""

        for method in ('clip', 'raytrace'):
            result = self.sweep()
            for i in range(0, charts.SWEEP, 40):
                before = Color('oklch', [0.7, 0.25, 360 * i / charts.SWEEP])
                after = before.clone().fit('srgb', method=method)
                now = after.convert('oklch')
                hue = (now['hue'] - before['hue'] + 180) % 360 - 180
                expected = [
                    now['lightness'] - 0.7, now['chroma'] - 0.25, hue, before.delta_e(after, method='2000')
                ]
                with self.subTest(method=method, i=i):
                    self.assertClose([self.curve(result, n, method)['y'][i] for n in range(4)], expected)

    def test_mapping_values(self):
        """Test that hues stay next to the original instead of jumping to the other end."""

        result = self.sweep(shift=False)
        first, last = self.curve(result, 2, 'original'), self.curve(result, 2, 'clip')
        self.assertLess(max(abs(a - b) for a, b in zip(first['y'], last['y'])), 90)

    def test_mapping_blank(self):
        """Test that the original is left blank where it can't be shown."""

        strip = self.sweep()['chart']['strips'][0]
        self.assertEqual([c is None for c in strip['colors']], [bool(v) for v in strip['outside']])
        self.assertIn(True, strip['outside'])
        self.assertIn(False, strip['outside'])

    def test_mapping_turn(self):
        """Test that it knows what a full turn is, as not all hues are in degrees."""

        for space, turn in (('oklch', 360), ('msh', math.tau)):
            with self.subTest(space=space):
                chart = self.plot({'type': 'gamut-sweep', 'space': space}, view='mapping', space=space)['chart']
                self.assertEqual(chart['x']['turn'], turn)
                self.assertEqual([p['turn'] for p in chart['panels']], [None, None, turn, None])

    def test_mapping_mismatch(self):
        """Test that rows have to be about the same."""

        layers = [{'type': 'gamut-sweep'}, {'type': 'gamut-sweep', 'channel': 'c'}]
        plots = scene.plot(scene.normalize({'view': 'mapping', 'layers': layers}))['plots']
        self.assertNotIn('error', plots[0])
        self.assertIn('Every row needs the same', plots[1]['error'])

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_curve(self):
        """Test that curves are those of ColorAide, in luminance."""

        layer = {'type': 'tone-curve', 'source': 1000, 'white': 100, 'target': 300}
        result = self.plot(layer, view='tone-curve')
        json.dumps(result, allow_nan=False)
        for method in TONES:
            curve = self.curve(result, 0, method)
            for i in range(0, len(curve['x']), 100):
                v = curve['x'][i]
                expected = Color('rec2100-linear', [v / 100] * 3).tonemap(1000, 300, white=100, method=method)[0] * 100
                with self.subTest(method=method, v=v):
                    self.assertAlmostEqual(curve['y'][i], expected)
                    self.assertLessEqual(curve['y'][i], 300.0001)
        self.assertEqual({d['x'] for d in result['chart']['dots']}, {100, 1000})
        self.assertEqual(
            [g['label'] for g in result['chart']['guides'] if g.get('label')],
            ['SDR white 100', 'source 1000', 'target 300']
        )

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_sweep(self):
        """Test that colors are tone mapped before they are fit."""

        for fitted in (True, False):
            layer = {'type': 'tone-sweep', 'color': 'orange', 'blend': 0.25, 'fitted': fitted, 'source': 2000}
            result = self.plot(layer, view='tone-mapping')
            json.dumps(result, allow_nan=False)
            start = Color('orange').convert('rec2100-linear')
            names = [s['label'] for s in result['chart']['strips']]
            self.assertEqual(
                names, ['original', *(['only fit'] if fitted else []), 'max, blend 0.25', 'luminance', 'channels']
            )
            for apply, name in (('max', 'max, blend 0.25'), ('luminance', 'luminance'), ('channels', 'channels')):
                curve = self.curve(result, 0, name)
                self.assertClose([curve['x'][0], curve['x'][-1]], [10, 2000])
                for i in range(0, charts.SWEEP + 1, 40):
                    # What is across is the luminance of the brightest channel
                    color = Color('rec2100-linear', [c / max(start[:-1]) * curve['x'][i] / 203 for c in start[:-1]])
                    color.tonemap(2000, apply=apply, blend=0.25)
                    if fitted:
                        color.fit('srgb', method='raytrace')
                    with self.subTest(fitted=fitted, apply=apply, i=i):
                        self.assertClose(
                            [self.curve(result, n, name)['y'][i] for n in range(2)], color.convert('oklch')[:2]
                        )

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_map(self):
        """Test that colors go from what was given to where tone mapping, and then gamut mapping, takes them."""

        color = Color('rec2100-pq', [0.7, 0.6, 0.4])
        layer = {'type': 'tone-map', 'colors': [color.to_string(fit=False)], 'apply': ['channels'], 'samples': 2}
        for view in ('3d', '2d', 'cie'):
            result = self.plot(layer, view=view)
            json.dumps(result, allow_nan=False)
            normal = result['scene']
            p = result['plots'][0]
            marks = {m['label']: m for m in p['marks'] if m['label']}
            mapped = color.clone().tonemap(1000, apply='channels')
            with self.subTest(view=view):
                self.assertEqual(set(marks), {'original', 'bt2390'})
                self.assertClose(marks['original']['point'], geometry.point(color, normal))
                self.assertClose(marks['bt2390']['point'], geometry.point(mapped, normal))
                self.assertEqual({m['shape'] for m in marks.values()}, {'diamond'})
                fitted = geometry.point(mapped.clone().fit('srgb', method='raytrace'), normal)
                self.assertTrue(any(math.dist(m['point'], fitted) < 1e-6 for m in p['marks']))
                # Two paths, a line for each sample and for the color, and one for each that has to be fit
                self.assertEqual([len(p['lines']), len(p['marks'])], [7, 8])
                # Without it, there is only tone mapping
                off = self.plot({**layer, 'fitted': False, 'labels': False}, view=view)['plots'][0]
                self.assertEqual([len(off['lines']), len(off['marks'])], [5, 6])

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_map_path(self):
        """Test that the path goes up to the peak of the source, and further if the color is brighter."""

        for nits, options, low, high in (
            (500, {}, 0.01, 1000), (4000, {}, 0.01, 4000), (500, {'source': 4000}, 0.01, 4000),
            (0.005, {}, 0.005, 1000), (500, {'range': [100, 300]}, 100, 300)
        ):
            text = f'color(rec2100-linear {nits / 203} 0 0)'
            result = self.plot({'type': 'tone-map', 'colors': [text], **options}, space='rec2100-linear')
            path = result['plots'][0]['lines'][0]['points']
            with self.subTest(nits=nits, options=options):
                self.assertClose([path[0][0] * 203, path[-1][0] * 203], [low, high])
                self.assertIn(f'brightest channel: {nits} cd/m²', result['plots'][0]['report'][0]['text'])
        # Samples are evenly spaced, and leave out what is too dark
        layer = {'type': 'tone-map', 'colors': ['color(rec2100-linear 2 0 0)'], 'samples': 1}
        p = self.plot(layer, space='rec2100-linear')['plots'][0]
        self.assertAlmostEqual(p['marks'][0]['point'][0] * 203, 100)
        # There is no path for black, which stays where it is
        p = self.plot({'type': 'tone-map', 'colors': ['black']})['plots'][0]
        self.assertTrue(p['marks'])
        self.assertEqual({tuple(m['point'][:3]) for m in p['marks']}, {(0, 0, 0)})

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_map_several(self):
        """Test that the report tells colors and ways apart, and that a slice goes through what they turn into."""

        colors = ['color(rec2100-linear 4 2 0.4)', 'blue']
        layer = {'type': 'tone-map', 'colors': colors, 'methods': TONES, 'apply': ['max']}
        report = [r['text'].partition(':')[0] for r in self.plot(layer)['plots'][0]['report']]
        self.assertEqual(report, [f'{name} {c}' for c in colors for name in ('original', *TONES)])
        result = self.plot({**layer, 'colors': colors[:1]}, view='2d', cut={'channel': 'l'})
        mapped = Color(colors[0]).tonemap(1000, method=TONES[0]).convert('oklch')
        self.assertAlmostEqual(result['at'], mapped['l'], places=5)
        # What is wrong with a color is up to the layer
        plots = scene.plot(scene.normalize({'view': '2d', 'layers': [{**layer, 'colors': ['nope']}]}))['plots']
        self.assertIn('not a recognized color', plots[0]['error'])

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_sweep_color(self):
        """Test that a sweep says where the color is, if it is in sight."""

        for nits, options, there in ((500, {}, True), (4000, {}, True), (500, {'range': [10, 100]}, False)):
            layer = {'type': 'tone-sweep', 'color': f'color(rec2100-linear {nits / 203} 0 0)', **options}
            chart = self.plot(layer, view='tone-mapping')['chart']
            with self.subTest(nits=nits, options=options):
                labels = [g['label'] for g in chart['guides'] if g.get('label')]
                self.assertEqual(labels, ['SDR white 203', *([f'color {nits}'] if there else [])])
                if there:
                    self.assertAlmostEqual(chart['x']['range'][1], max(nits, 1000))

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_names(self):
        """Test that ways to tone map are named by what is different about them."""

        layers = [
            {'type': 'tone-sweep', 'apply': ['max'], 'shift': True},
            {
                'type': 'tone-sweep', 'apply': ['max'], 'source': 4000, 'target': 1000,
                'options': {'space': 'srgb-linear'}
            }
        ]
        result = scene.plot(scene.normalize({'view': 'tone-mapping', 'layers': layers}))
        self.assertEqual([p.get('error') for p in result['plots']], [None, None])
        self.assertEqual([p['name'] for p in result['chart']['panels']], ['l shift', 'c shift', 'h shift'])
        self.assertEqual(
            [s['label'] for s in result['chart']['strips']],
            [
                'original', 'only fit', 'bt2390, source 1000, target 203',
                'original', 'only fit', 'bt2390, source 4000, target 1000, space: srgb-linear'
            ]
        )

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_titles(self):
        """Test that a title says what is different in charts, but isn't on points."""

        own = [{'source': 4000, 'title': 'Mine'}, {}]
        for view, kind, given in (
            ('tone-curve', 'tone-curve', {}), ('tone-mapping', 'tone-sweep', {'apply': ['max'], 'fitted': True})
        ):
            with self.subTest(view=view):
                layers = [{'type': kind, 'methods': ['bt2390'], **given, **o} for o in own]
                chart = self.plot(*layers, view=view)['chart']
                labels = {e['label'] for e in chart['keys'] or chart['strips']}
                self.assertIn('bt2390, Mine', labels)
                self.assertIn('bt2390, source 1000', labels)
                self.assertEqual('only fit, Mine' in labels, kind == 'tone-sweep')
                chart = self.plot(layers[0], view=view)['chart']
                self.assertFalse(any('Mine' in e['label'] for e in [*chart['keys'], *chart['strips']]))
        points = self.plot(*({'type': 'tone-map', **o} for o in own))['plots']
        self.assertFalse(any('Mine' in m['label'] for p in points for m in p['marks']))

    @unittest.skipUnless(TONES, 'ColorAide cannot tone map')
    def test_tone_wrong(self):
        """Test what can't be tone mapped."""

        for layer, text in (
            ({'color': 'black'}, 'is black'),
            ({'source': 0}, 'should be more than 0'),
            ({'range': [0, 100]}, 'start at more than 0'),
            ({'methods': []}, 'at least one'),
            ({'options': {'space': 'nope'}}, 'nope')
        ):
            with self.subTest(layer=layer):
                view = {'view': 'tone-mapping', 'layers': [{'type': 'tone-sweep', **layer}]}
                plots = scene.plot(scene.normalize(view))['plots']
                self.assertIn(text, plots[0]['error'])

    def test_tone_missing(self):
        """Test that what is about tone mapping is only there if ColorAide can do it."""

        there = {name for name in LAYERS if name.startswith('tone-')}
        self.assertEqual(there, {'tone-curve', 'tone-sweep', 'tone-map'} if TONES else set())
        self.assertEqual({v for v in CHOICES['views'] if v.startswith('tone-')}, {
            view for name in there for view in LAYERS[name].views if view.startswith('tone-')
        })

    def contrasts(self, *layers):
        """Get a contrast chart, with everything that its layers say."""

        layers = [{'type': 'contrast', **layer} for layer in layers]
        result = scene.plot(scene.normalize({'view': 'contrast', 'layers': layers}))
        return result['plots'], result['chart']

    def test_contrast(self):
        """Test that contrasts are those of ColorAide, the row being the text."""

        plots, chart = self.contrasts({'color': 'oklch(50% 0.1 30)', 'background': 'navy'})
        self.assertNotIn('error', plots[0])
        self.assertEqual([p['name'] for p in chart['panels']], sorted(Color.CONTRAST_MAP))
        for curve, method in zip(chart['curves'], sorted(Color.CONTRAST_MAP)):
            for i in range(0, charts.SWEEP + 1, 40):
                text = Color('oklch', [i / charts.SWEEP, 0.1, 30])
                with self.subTest(method=method, i=i):
                    self.assertAlmostEqual(curve['y'][i], text.contrast('navy', method=method))

    def test_contrast_levels(self):
        """Test that it says where a level is reached."""

        layer = {'background': 'white', 'methods': ['wcag21'], 'levels': {'wcag21': 4.5, 'lstar': 50}}
        plots, chart = self.contrasts(layer)
        text = plots[0]['report'][0]['text']
        edge = float(text.rpartition(' to ')[2])
        self.assertAlmostEqual(Color('oklch', [edge, 0, 0]).contrast('white'), 4.5, delta=0.05)
        # Only what is there has a line
        self.assertEqual([g['points'] for g in chart['guides']], [[[0, 4.5], [1, 4.5]]])
        self.assertEqual([p['note'] for p in chart['panels']], ['dashed: 4.5'])

        plots, _ = self.contrasts({**layer, 'background': '#777', 'levels': {'wcag21': 7}})
        self.assertIn('Never as much as 7', plots[0]['report'][0]['text'])

    def test_contrast_signed(self):
        """Test a method that tells light text from dark text, and one that has no limit."""

        class Signed(ColorContrast):
            """Negative for light text."""

            NAME = 'signed'

            def contrast(self, color1, color2, **kwargs):
                """Contrast."""

                return color2.luminance() - color1.luminance()

        class Steep(ColorContrast):
            """Goes through the roof next to black."""

            NAME = 'steep'

            def contrast(self, color1, color2, **kwargs):
                """Contrast."""

                return 1 / max(color1.luminance(), 1e-9)

        names = [*CHOICES['contrasts'], 'signed', 'steep']
        with (
            mock.patch.dict(Color.CONTRAST_MAP, {'signed': Signed(), 'steep': Steep()}),
            mock.patch.dict(CHOICES, {'contrasts': names})
        ):
            plots, chart = self.contrasts(
                {'background': '#808080', 'methods': ['signed', 'steep'], 'levels': {'signed': 0.1}}
            )
        self.assertNotIn('error', plots[0])
        self.assertEqual([g['points'][0][1] for g in chart['guides']], [0.1, -0.1])
        self.assertEqual(plots[0]['report'][0]['text'].count(' to '), 3)
        self.assertIsNone(chart['panels'][0]['range'])
        self.assertLess(chart['panels'][1]['range'][1], 1000)

    def test_contrast_names(self):
        """Test that layers are named by what is different, and that the rest is only there once."""

        for layers, expected in (
            ([{}], ['text', 'background']),
            ([{'background': 'white'}, {'background': 'black'}], ['text', 'white', 'black']),
            ([{'color': 'red'}, {'color': 'blue'}], ['background', 'red', 'blue']),
            (
                [{'color': 'red', 'background': 'white'}, {'color': 'blue', 'background': 'black'}],
                ['text', 'red on white', 'text', 'blue on black']
            )
        ):
            with self.subTest(expected=expected):
                _, chart = self.contrasts(*layers)
                self.assertEqual([s['label'] for s in chart['strips']], expected)
                # Only those that say which curves are theirs look like one
                keyed = [s['label'] for s in chart['strips'] if s['series'] is not None]
                self.assertEqual(keyed, [e for e in expected if e not in ('text', 'background')])

    def test_contrast_methods(self):
        """Test that layers share the panels of methods they both have."""

        _, chart = self.contrasts({'methods': ['wcag21']}, {'methods': ['lstar', 'wcag21'], 'background': 'white'})
        self.assertEqual([p['name'] for p in chart['panels']], ['wcag21', 'lstar'])
        self.assertEqual([c['panel'] for c in chart['curves']], [0, 1, 0])

    def test_contrast_errors(self):
        """Test what does not make sense."""

        for layer, text in (
            ({'methods': []}, 'at least one method'),
            ({'levels': {'nope': 1}}, "no contrast 'nope'"),
            ({'levels': {'wcag21': 0}}, 'more than 0'),
            ({'levels': {'wcag21': 'AA'}}, 'more than 0'),
            ({'channel': 'nope'}, "does not have a channel 'nope'")
        ):
            with self.subTest(layer=layer):
                plots, _ = self.contrasts(layer)
                self.assertIn(text, plots[0]['error'])
        plots, _ = self.contrasts({}, {'channel': 'c'})
        self.assertNotIn('error', plots[0])
        self.assertIn('Every row needs the same', plots[1]['error'])


class TestLayer(util.Case):
    """Test describing layers."""

    def test_made_up(self):
        """Test that a layer works everywhere once it is described."""

        with mock.patch.dict(LAYERS, {'made-up': util.made_up()}):
            info = scene.info()
            self.assertEqual(info['views']['made-up'], ['2d', '3d'])
            self.assertEqual(info['views']['made-up.extra'], ['2d'])
            self.assertEqual(info['views']['made-up.casing'], ['2d', 'cie'])
            self.assertEqual(info['traits']['made-up'], {'solid': True, 'fills': False, 'follows': True})
            common = ['thickness', 'casing', 'stroke', 'edge']
            self.assertEqual([*info['layers']['made-up']], ['gamut', 'within', 'mark', 'extra', *common])

            layer = {'type': 'made-up', 'stroke': 'lime', 'edge': 'blue', 'thickness': 2}
            self.assertClose(self.plot(layer)['plots'][0]['lines'][0]['tint'], [0, 1, 0])
            result = self.plot(layer, view='2d', space='oklab', cut={'channel': 'l'})
            p = result['plots'][0]
            self.assertEqual((len(p['marks']), p['thickness']), (1, 2))
            self.assertClose(p['lines'][0]['tint'], [0, 1, 0])
            self.assertClose(p['edge'], [0, 0, 1])
            # The slice goes through the color it asks for
            self.assertAlmostEqual(result['at'], Color('red').convert('oklab')['lightness'])
            self.assertEqual(
                self.plot(layer, view='cie')['plots'][0]['report'], [{'text': 'Not shown in a CIE diagram'}]
            )
            self.fails("does not have 'x'", {'layers': [{'type': 'made-up', 'x': 1}]})
            self.assertTrue(scene.takes_text(['layers', '0'], layer, 'mark'))
            self.assertTrue(scene.takes_text(['layers', '0'], layer, 'title'))

    def test_traits(self):
        """Test what layers get for what they have."""

        def fields(*args, **options):
            return [*Layer(None, *args, **options).fields]

        self.assertEqual(fields(['cie'], lines=False), [])
        self.assertEqual(fields(['cie']), ['thickness', 'casing', 'stroke'])
        # There are no borders in 3D
        self.assertEqual(fields(['3d']), ['thickness', 'stroke'])
        # Charts have colors of their own, and `color` does the same as `stroke`
        self.assertEqual(fields(['easing']), ['thickness', 'casing'])
        self.assertEqual(fields(['2d'], {'color': ('shade', '')}), ['color', 'thickness', 'casing'])
        self.assertEqual(fields(['2d'], {'color': ('text', '')}), ['color', 'thickness', 'casing', 'stroke'])
        both = Layer(None, ['2d', 'channels'], points=True)
        self.assertEqual((both.only['stroke'], both.only['edge']), (['2d'], ['2d']))
        self.assertTrue(Layer(None, ['2d'], fills=True).follows)

    def test_mistakes(self):
        """Test that what a layer says about views and fields has to exist."""

        for text, args, options in (("'4d'", ['4d'], {}), ("'sharp'", ['2d'], {'only': {'sharp': ['2d']}})):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, text):
                Layer(None, args, **options)


class TestInfo(util.Case):
    """Test what the window is told."""

    def test_info(self):
        """Test that everything that can be chosen has choices, and can be sent."""

        info = scene.info()
        json.dumps(info, allow_nan=False)
        self.assertEqual(info['coloraide'], coloraide.__version__)
        self.assertEqual([*info['layers']], [*LAYERS])
        for fields in (info['fields'], *info['layers'].values()):
            for name, field in fields.items():
                if field['choices']:
                    with self.subTest(name=name):
                        self.assertIn(field['choices'], info['choices'])
