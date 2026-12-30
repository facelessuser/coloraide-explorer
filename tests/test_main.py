"""Test the command line, except for drawing."""
import contextlib
import io
import http.client
import json
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit
import coloraide
from coloraide_explorer import __main__ as main
from coloraide_explorer import __version__, commands, scene
from coloraide_explorer.fields import SCENE, SceneError
from . import util


class TestChange(util.Case):
    """Test changing part of a scene."""

    def change(self, setting, **given):
        """Get a scene after changing it."""

        commands.change(given, setting)
        return given

    def test_change(self):
        """Test values that are JSON, and those that are text."""

        self.assertEqual(self.change('space=oklab'), {'space': 'oklab'})
        self.assertEqual(self.change('camera.azimuth=30'), {'camera': {'azimuth': 30}})
        self.assertEqual(self.change('shading=false'), {'shading': False})
        self.assertEqual(self.change('title=a=b'), {'title': 'a=b'})
        self.assertEqual(self.change('layers.0.gamut=rec2020', layers=[{}]), {'layers': [{'gamut': 'rec2020'}]})

    def test_text(self):
        """Test that what has to be text stays that way, even if it looks like something else."""

        self.assertEqual(self.change('proportions=true'), {'proportions': 'true'})
        self.assertEqual(self.change('proportions="true"'), {'proportions': 'true'})
        self.assertEqual(self.change('title=2024'), {'title': '2024'})
        layers = self.change('layers.0.method=2000', layers=[{'type': 'delta-e'}])['layers']
        self.assertEqual(layers[0]['method'], '2000')
        layers = self.change('layers.0.labels=true', layers=[{'type': 'delta-e'}])['layers']
        self.assertIs(layers[0]['labels'], True)
        self.assertEqual(self.change('cut.at=1'), {'cut': {'at': 1}})

    def test_errors(self):
        """Test what can't be changed."""

        for setting in ('space', 'layers.1.gamut=srgb', 'layers.a.gamut=srgb', 'title.a=1'):
            with self.subTest(setting=setting), self.assertRaises(SceneError):
                self.change(setting, title='text', layers=[{}])


class TestOutputs(util.FolderCase):
    """Test where images go."""

    def outputs(self, sources, output=None, everything=False):
        """Get the paths of the images."""

        return commands.outputs(SimpleNamespace(output=output, all=everything), sources)

    def test_outputs(self):
        """Test one and several scenes."""

        self.assertEqual(self.outputs(['x/a.json']), [Path('a.png')])
        self.assertEqual(self.outputs(['a.json'], 'b.png'), [Path('b.png')])
        self.assertEqual(self.outputs(['a.json', 'b.json'], 'out'), [Path('out/a.png'), Path('out/b.png')])
        self.assertEqual(self.outputs(['a.json'], 'out', True), [Path('out/a.png')])
        self.assertEqual(self.outputs(['a.json'], '.'), [Path('a.png')])
        self.assertEqual(self.outputs(['-']), [Path('scene.png')])
        # Scenes that are in a folder of the folder for scenes have their images in one like it
        folders = {Path('scenes/x/a.json'): Path('x'), Path('scenes/a.json'): Path()}
        args = SimpleNamespace(output='out', all=True)
        self.assertEqual(commands.outputs(args, [*folders], folders), [Path('out/x/a.png'), Path('out/a.png')])

    def test_errors(self):
        """Test outputs that can't be right."""

        wrong = ((['a.json'], 'a.jpg'), (['a.json', 'b.json'], 'a.png'), (['x/a.json', 'y/a.json'], None))
        for sources, output in wrong:
            with self.subTest(sources=sources), self.assertRaises(SceneError):
                self.outputs(sources, output)


class TestDress(util.Case):
    """Test drawing scenes in another theme."""

    def dress(self, theme, *paths):
        """Get the themes that are drawn, and where to."""

        given = [scene.normalize({'title': p, 'theme': 'light'}) for p in paths]
        jobs, images = commands.dress(theme, given, [Path(p) for p in paths])
        self.assertEqual([job['theme'] for job in given], ['light'] * len(paths))
        return [(job['title'], job['theme'], path.as_posix()) for job, path in zip(jobs, images, strict=True)]

    def test_one(self):
        """Test that images keep their name with a single theme, which is that of the scene if there is none."""

        self.assertEqual(self.dress(None, 'a.png'), [('a.png', 'light', 'a.png')])
        self.assertEqual(self.dress('light', 'a.png'), [('a.png', 'light', 'a.png')])
        self.assertEqual(
            self.dress('dark', 'a.png', 'x/b.png'), [('a.png', 'dark', 'a.png'), ('x/b.png', 'dark', 'x/b.png')]
        )

    def test_both(self):
        """Test that there is an image for each theme."""

        self.assertEqual(self.dress('both', 'x/a.b.png', 'c.png'), [
            ('x/a.b.png', 'dark', 'x/a.b-dark.png'), ('x/a.b.png', 'light', 'x/a.b-light.png'),
            ('c.png', 'dark', 'c-dark.png'), ('c.png', 'light', 'c-light.png')
        ])


class FakeBrowser:
    """Something that asks for scenes like the page does. After drawing so many of them, it loses its graphics card."""

    def __init__(self, url, good):
        """Initialize."""

        self.host = urlsplit(url).netloc
        self.good = good
        self.thread = threading.Thread(target=self.work)
        self.thread.start()

    def ask(self, path, data):
        """Ask the server."""

        connection = http.client.HTTPConnection(self.host, timeout=30)
        try:
            connection.request('POST', path, data, {'X-Explorer': '1'})
            return json.loads(connection.getresponse().read())
        finally:
            connection.close()

    def work(self):
        """Draw."""

        while 'id' in (job := self.ask('/job', 'null')):
            if not self.good:
                self.ask('/failed', json.dumps({'id': job['id'], 'error': 'lost', 'lost': True}))
                return
            self.good -= 1
            self.ask(f"/image/{job['id']}", job['scene']['title'])

    def poll(self):
        """Never stop unexpectedly."""

    def terminate(self):
        """Stop."""

        self.thread.join()

    def wait(self, timeout=None):
        """Wait until it stopped."""


class TestDraw(util.FolderCase):
    """Test what happens when the graphics card can't be used."""

    def draw(self, *good, browser='chrome'):
        """Draw three scenes. Every number is how many a browser can draw before it fails."""

        launched = []

        def launch(name, profile, url, software=False):
            launched.append(software)
            return FakeBrowser(url, good[len(launched) - 1])

        out, err = io.StringIO(), io.StringIO()
        jobs = [scene.normalize({'title': t}) for t in 'abc']
        with mock.patch.object(commands, 'launch', launch):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = commands.draw(browser, jobs, [Path(f'{t}.png') for t in 'abc'], 30)
        return code, launched, {p.stem: p.read_text() for p in Path('.').glob('*.png')}

    def test_fine(self):
        """Test that nothing is done differently if there is no problem."""

        self.assertEqual(self.draw(9), (0, [False], {'a': 'a', 'b': 'b', 'c': 'c'}))

    def test_lost(self):
        """Test that it continues without it, wherever it was."""

        for good in range(3):
            with self.subTest(good=good):
                self.assertEqual(self.draw(good, 9), (0, [False, True], {'a': 'a', 'b': 'b', 'c': 'c'}))

    def test_lost_again(self):
        """Test that it doesn't try forever."""

        self.assertEqual(self.draw(1, 1), (1, [False, True], {'a': 'a', 'b': 'b'}))

    def test_firefox(self):
        """Test that Firefox, which can't be told to do without, only fails."""

        self.assertEqual(self.draw(1, browser='firefox'), (1, [False], {'a': 'a'}))


class TestMain(util.FolderCase):
    """Test running commands."""

    def setUp(self):
        """Put the defaults back once done."""

        super().setUp()
        before = dict(SCENE)
        self.addCleanup(lambda: SCENE.update(before))

    def run_main(self, *args):
        """Run a command, returning its exit code and what it said."""

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main.main([*args])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def write(self, name, content):
        """Create a file."""

        Path(name).write_text(content if isinstance(content, str) else json.dumps(content), 'utf-8')
        return name

    def refuses(self, text, *args):
        """Check that a command fails with an explanation, and not with a traceback."""

        code, _, err = self.run_main(*args)
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith('Error: '))
        self.assertIn(text, err)

    def test_version(self):
        """Test asking for the version."""

        code, out, _ = self.run_main('--version')
        self.assertEqual((code, out.strip()), (0, f'coloraide-explorer {__version__}'))

    def test_errors(self):
        """Test scenes that can't be drawn. This is found out before there is a need for a browser."""

        self.refuses('nothing to render', 'render')
        self.refuses('nothing to render', 'render', '--all')
        self.refuses('missing.json', 'render', 'missing.json')
        self.refuses('broken.json', 'render', self.write('broken.json', '{'))
        self.refuses("'space' cannot be", 'render', self.write('a.json', {'space': 'nope'}))
        self.refuses("does not have 'nope'", 'render', self.write('a.json', {}), '--set', 'nope=1')
        layers = [{'type': 'gamut'}, {'type': 'colors', 'colors': ['nope']}]
        self.refuses('Layer 2 (colors)', 'render', self.write('a.json', {'layers': layers}))
        self.refuses('should end with .json', 'explore', 'a.txt')

    def test_folder(self):
        """Test using another folder for scenes."""

        Path('other').mkdir()
        self.refuses('nothing to render', 'render', '--all', '--scenes', 'other')
        self.write('other/a.json', {'space': 'nope'})
        self.refuses('a.json', 'render', '--all', '--scenes', 'other')
        self.refuses('nothing to render', 'render', '--all')
        Path('other/a.json').unlink()
        Path('other/deeper').mkdir()
        self.write('other/deeper/b.json', {'space': 'nope'})
        self.refuses('b.json', 'render', '--all', '--scenes', 'other')
        for command in ('render', 'explore'):
            self.refuses('missing is not a folder', command, '--scenes', 'missing')

    def test_explore(self):
        """Test that it says which ColorAide is used, and that it uses the folder it was given."""

        Path('other').mkdir()
        self.write('other/a.json', {})
        found = []

        def serve(server):
            found.extend(server.files.list())
            raise KeyboardInterrupt

        with mock.patch.object(commands.Server, 'serve_forever', serve):
            code, out, _ = self.run_main('explore', '--no-open', '--port', '0', '--scenes', 'other')
        self.assertEqual(code, 0)
        self.assertIn(f'ColorAide {coloraide.__version__} from {Path(coloraide.__file__).parent}\n', out)
        self.assertEqual([f['name'] for f in found], ['a'])

    def test_theme(self):
        """Test that the theme that was asked for is used, and what images are called."""

        name = self.write('a.json', {'theme': 'dark'})
        for options, expected in (
            ([], {'a.png': 'dark'}),
            (['--theme', 'light'], {'a.png': 'light'}),
            (['--theme', 'light', '--set', 'theme=dark'], {'a.png': 'light'}),
            (['--theme', 'both'], {'a-dark.png': 'dark', 'a-light.png': 'light'}),
            (['--theme', 'both', '-o', 'b.png'], {'b-dark.png': 'dark', 'b-light.png': 'light'}),
            (['--suffix', '2'], {'a2.png': 'dark'}),
            (['--theme', 'light', '--suffix=-light'], {'a-light.png': 'light'}),
            (['--suffix=-new', '-o', 'x.y.png'], {'x.y-new.png': 'dark'}),
            (['--theme', 'both', '--suffix=-new'], {'a-new-dark.png': 'dark', 'a-new-light.png': 'light'})
        ):
            with self.subTest(options=options), mock.patch.object(commands, 'draw', return_value=0) as draw:
                self.assertEqual(self.run_main('render', name, '--browser', 'any', *options)[0], 0)
                _, jobs, paths, _ = draw.call_args.args
                self.assertEqual({str(p): job['theme'] for p, job in zip(paths, jobs, strict=True)}, expected)
        self.assertEqual(self.run_main('render', name, '--theme', 'nope')[0], 2)
        self.refuses("can't have a folder", 'render', name, '--suffix', '/b')

    def test_browser(self):
        """Test a browser that isn't there."""

        self.refuses('Could not start', 'render', self.write('a.json', {}), '--browser', 'no-such-browser')

    def test_defaults(self):
        """Test the defaults of the folder."""

        self.write('defaults.json', {'theme': 'light'})
        self.run_main('render')
        self.assertEqual(scene.normalize({})['theme'], 'light')

    def test_bad_defaults(self):
        """Test that it says what is wrong with the defaults."""

        self.write('defaults.json', '{')
        self.refuses('defaults.json', 'render')
        self.write('defaults.json', {'theme': 'nope'})
        self.refuses("'theme' cannot be", 'render')

    def test_standard_input(self):
        """Test reading a scene from standard input."""

        text = '{"space": "oklab", "title": "é"}'
        for encoding in ('utf-8', 'utf-8-sig'):
            # Whatever the computer usually uses makes no difference
            given = io.TextIOWrapper(io.BytesIO(text.encode(encoding)), 'cp1252')
            with self.subTest(encoding), mock.patch('sys.stdin', given):
                scene = commands.load('-', ['theme=light'])
                self.assertEqual((scene['space'], scene['title'], scene['theme']), ('oklab', 'é', 'light'))

    def test_find_browser(self):
        """Test that the one that was asked for is used."""

        with mock.patch.dict('os.environ', {'EXPLORER_BROWSER': 'mine'}):
            self.assertEqual(commands.find_browser(), 'mine')
        with mock.patch.dict('os.environ', {'EXPLORER_BROWSER': ''}), mock.patch.object(commands, 'APPS', ()):
            with mock.patch('shutil.which', return_value=None), self.assertRaises(SceneError):
                commands.find_browser()
