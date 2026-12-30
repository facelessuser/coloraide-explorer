"""Test that the documentation matches what it describes."""
import json
import re
import unittest
from pathlib import Path
from coloraide_explorer import scene
from coloraide_explorer.fields import CAMERA, CUT, DIAGRAM, FILTER, PLANE, SCENE, TONES
from coloraide_explorer.layers import LAYERS

DOCS = Path(__file__).parents[1] / 'docs'
PAGES = DOCS / 'src' / 'markdown'
# Not all versions of ColorAide have what is needed for these
MISSING = () if TONES else ('tone-curve', 'tone-sweep', 'tone-map')
COMMON = ('thickness', 'casing', 'stroke', 'edge')


def tables(page):
    """Get the fields, and their defaults, that are in a table below each heading."""

    found = {}
    heading = ''
    for line in (PAGES / page).read_text('utf-8').splitlines():
        if line.startswith('#'):
            heading = line.strip('# ').lower().replace(' ', '-')
        m = re.match(r'`([\w-]+)`\s*\| `(.+?)`\s*\|', line)
        if m:
            found.setdefault(heading, {})[m[1]] = json.loads(m[2])
    return found


@unittest.skipUnless(PAGES.exists(), 'Needs the documentation')
class TestDocs(unittest.TestCase):
    """Test the documentation."""

    def defaults(self, fields):
        """Get the default of every field."""

        return {name: default for name, (_, default, *_) in fields.items()}

    def test_layers(self):
        """Test that all layers have all of their fields, with the right defaults."""

        found = {}
        for page in (PAGES / 'layers').glob('*.md'):
            if page.name != 'index.md':
                found.update(tables(page.relative_to(PAGES)))
        for name, layer in LAYERS.items():
            with self.subTest(layer=name):
                own = {k: v for k, v in self.defaults(layer.fields).items() if k not in COMMON}
                self.assertEqual(found.pop(name, {}), own)
        self.assertEqual({k: v for k, v in found.items() if k not in MISSING}, {})
        self.assertEqual(
            tables('layers/index.md')['common-fields'],
            {'visible': True, 'title': '', 'thickness': 1, 'casing': False, 'stroke': '', 'edge': ''}
        )

    def test_overview(self):
        """Test that the list of layers has all of them, and where they work."""

        text = (PAGES / 'layers' / 'index.md').read_text('utf-8')
        rows = re.findall(r'^\[`([\w-]+)`\]\(\S+\)\s*\| (.+?)\s*\|', text, re.M)
        names = {'3D': '3d', '2D': '2d', 'CIE': 'cie'}
        views = {
            name: [names.get(v, v.strip('`')) for v in where.split(', ')] for name, where in rows if name not in MISSING
        }
        self.assertEqual(views, {name: layer.views for name, layer in LAYERS.items()})

    def test_scene(self):
        """Test that everything else in a scene has all of its fields."""

        for page, heading, fields in (
            ('index', 'scene', SCENE), ('index', 'cut', CUT), ('3d', 'camera', CAMERA),
            ('2d', 'plane', PLANE), ('cie', 'diagram', DIAGRAM), ('filters', 'filter', FILTER)
        ):
            with self.subTest(part=heading):
                self.assertEqual(tables(f'scenes/{page}.md')[heading], self.defaults(fields))

    def test_diagrams(self):
        """Test that every diagram has a scene that works, and a place where it is shown in both themes."""

        text = '\n'.join(p.read_text('utf-8') for p in PAGES.rglob('*.md'))
        for path in (DOCS / 'scenes').glob('*.json'):
            with self.subTest(scene=path.name):
                result = scene.plot(scene.normalize(json.loads(path.read_text('utf-8'))))
                self.assertFalse([p['error'] for p in result['plots'] if 'error' in p])
                for name in (path.stem, f'{path.stem}-light'):
                    self.assertIn(f'images/diagrams/{name}.png', text)
