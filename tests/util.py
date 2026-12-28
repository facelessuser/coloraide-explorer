"""What tests have in common."""
import math
import os
import tempfile
import unittest
from pathlib import Path
from coloraide_explorer import commands, scene


def has_browser():
    """Check whether there is something to draw with."""

    try:
        return bool(commands.find_browser())
    except scene.SceneError:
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

        with self.assertRaises(scene.SceneError) as e:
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
