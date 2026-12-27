"""Test using another Color object."""
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock
import coloraide_explorer
from coloraide import Color as Base
from coloraide.everything import ColorAll
from coloraide_explorer import color
from . import util

PROJECT = '''
from coloraide import Color as Base
from coloraide.spaces.oklab import Oklab


class Mine(Oklab):
    """Space that only this project has."""

    NAME = 'mine'
    SERIALIZE = ('--mine',)


class {name}(Base):
    """Color object of this project."""


{name}.register(Mine())
'''
SCENE = {'space': 'mine', 'layers': [{'type': 'gamut'}, {'type': 'colors', 'colors': ['red', 'color(--mine 0.5 0 0)']}]}


class TestColor(util.Case):
    """Test finding and completing Color objects."""

    def test_find(self):
        """Test finding one."""

        self.assertIs(color.find('coloraide.everything:ColorAll'), ColorAll)
        self.assertIs(color.find('coloraide:Color'), Base)

    def test_errors(self):
        """Test what can't be used."""

        for name, text in (
            ('coloraide', 'module:name'), ('coloraide:', 'module:name'), (':Color', 'module:name'),
            ('.color:Color', 'module:name'), ('coloraide.nope:Color', 'No module named'),
            ('coloraide:Nope', "no 'Nope'"), ('coloraide:algebra', 'not a Color object'),
            ('coloraide.spaces:Space', 'not a Color object')
        ):
            with self.subTest(name=name), self.assertRaises(ImportError) as e:
                color.find(name)
            self.assertIn(text, str(e.exception))

    def test_complete(self):
        """Test that what is missing is added to a copy, and that what is there is kept."""

        class Custom(Base):
            """Has something of its own."""

            FIT = 'raytrace'

        mine = type(ColorAll.CS_MAP['oklab'])()
        Custom.register(mine, overwrite=True)
        before = len(Custom.CS_MAP)
        done = color.complete(Custom)
        self.assertTrue(issubclass(done, Custom))
        self.assertEqual((done.FIT, done.__name__), ('raytrace', 'Custom'))
        self.assertIs(done.CS_MAP['oklab'], mine)
        for plugins in color.PLUGINS:
            self.assertLessEqual({*getattr(ColorAll, plugins)}, {*getattr(done, plugins)})
        self.assertEqual(len(Custom.CS_MAP), before)
        self.assertIs(color.complete(ColorAll), ColorAll)


class TestCommand(util.FolderCase):
    """Test picking one from the command line, in another process as it can't be changed later."""

    def run_main(self, *args, **env):
        """Run a command that stops before it draws, as there is no such browser."""

        root = str(Path(coloraide_explorer.__file__).parents[1])
        Path('mine.json').write_text(json.dumps(SCENE), 'utf-8')
        with mock.patch.dict(os.environ, {'PYTHONPATH': root, 'EXPLORER_COLOR': '', **env}):
            done = subprocess.run(
                [sys.executable, '-m', 'coloraide_explorer', *args], capture_output=True, encoding='utf-8', timeout=60
            )
        return done.returncode, done.stderr

    def check(self, *args, **env):
        """Check that a scene with a space that only a project has gets as far as starting the browser."""

        code, err = self.run_main('render', 'mine.json', '--browser', 'nope', *args, **env)
        self.assertEqual(code, 1)
        self.assertIn('Could not start nope', err)

    def test_color(self):
        """Test naming one, and the one of ColorAide Extras."""

        Path('project.py').write_text(PROJECT.format(name='Color'), 'utf-8')
        self.check('--color', 'project:Color')
        self.check(EXPLORER_COLOR='project:Color')
        Path('coloraide_extras').mkdir()
        Path('coloraide_extras/__init__.py').write_text('', 'utf-8')
        Path('coloraide_extras/everything.py').write_text(PROJECT.format(name='ColorAll'), 'utf-8')
        self.check('--extras')
        # An option matters more than the environment
        self.check('--extras', EXPLORER_COLOR='nope:Color')

    def test_errors(self):
        """Test that problems are explained."""

        for args, code, text in (
            ((), 1, "'space' cannot be 'mine'"), (('--color', 'nope:Color'), 1, "No module named 'nope'"),
            (('--color', 'nope:Color', '--extras'), 2, 'not allowed with')
        ):
            with self.subTest(args=args):
                result = self.run_main('render', 'mine.json', *args)
                self.assertEqual(result[0], code)
                self.assertIn(text, result[1])
                self.assertNotIn('Traceback', result[1])
