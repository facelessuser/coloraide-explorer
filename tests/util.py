"""What tests have in common."""
import math
import os
import tempfile
import unittest
from pathlib import Path
from coloraide_explorer import commands, geometry, scene
from coloraide_explorer.color import Color
from coloraide_explorer.fields import Layer, SceneError, parse


def made_up():
    """Describe a kind of layer that has a bit of everything, as if someone just added it."""

    def plot(layer, given):
        color = parse(layer['mark'])
        # Only what is asked for again tells where the slice is by now
        label = '' if given['view'] == '3d' else f"{given['cut']['at'] or 0:.2f}"
        return {
            'marks': [geometry.mark(color, given, label=label)],
            'lines': [geometry.line([color, Color('white')], given)]
        }

    fields = {
        'gamut': ('choice', 'display-p3', 'gamuts'), 'within': ('choice', '', 'limits'), 'mark': ('text', 'red'),
        'extra': ('bool', False)
    }
    return Layer(
        plot, ['2d', '3d'], fields, only={'extra': ['2d']}, points=True, solid=True, follows=True,
        through=lambda layer: [layer['mark']]
    )


def has_browser():
    """Check whether there is something to draw with."""

    try:
        return bool(commands.find_browser())
    except SceneError:
        return False


class Case(unittest.TestCase):
    """Checks for scenes."""

    def assertClose(self, first, second, tolerance=1e-6):
        """Compare lists of numbers, where nothing is only the same as nothing."""

        self.assertEqual(len(first), len(second))
        for a, b in zip(first, second):
            if a is None or b is None:
                self.assertIsNone(a)
                self.assertIsNone(b)
            else:
                self.assertTrue(math.isclose(a, b, rel_tol=0, abs_tol=tolerance), f'{first} != {second}')

    def plot(self, *layers, **options):
        """Plot layers, none of which should fail."""

        result = scene.plot(scene.normalize({'layers': [*layers], **options}))
        for p in result['plots']:
            self.assertNotIn('error', p)
        return result

    def fails(self, text, given):
        """Check that a scene is refused, and that it says why."""

        with self.assertRaises(SceneError) as e:
            scene.normalize(given)
        self.assertIn(text, str(e.exception))


class FolderCase(Case):
    """Checks for things that use files, each test being run from an empty folder of its own."""

    def setUp(self):
        """Go to the folder."""

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        # Some systems have more than one name for the same folder
        self.folder = Path(temp.name).resolve()


def rounded(value):
    """Round everything, so that it can be compared."""

    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(v) for v in value]
    return round(value, 6) + 0.0 if isinstance(value, float) else value
