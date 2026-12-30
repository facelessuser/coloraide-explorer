"""Test the server that the page talks to."""
import http.client
import json
import threading
from pathlib import Path
from coloraide_explorer import __version__, geometry, scene
from coloraide_explorer.color import Color
from coloraide_explorer.fields import DETAIL, LAYERS, SceneError
from coloraide_explorer.scene import CHANNELS, pick
from coloraide_explorer.server import PAGE, Files, Jobs, Server
from . import util


class TestFiles(util.FolderCase):
    """Test opening and saving scenes."""

    def test_empty(self):
        """Test that there does not have to be a folder with scenes."""

        self.assertEqual(Files().list(), [])
        self.assertFalse(Path('scenes').exists())

    def test_save(self):
        """Test that a new scene goes in the folder for scenes, which is created if needed."""

        files = Files()
        result = files.save({'title': 'Mine'}, 'mine')
        self.assertEqual(Path(result['path']), self.folder / 'scenes' / 'mine.json')
        self.assertEqual([f['name'] for f in result['files']], ['mine'])
        self.assertEqual(files.open('mine')['scene']['title'], 'Mine')

    def test_folder(self):
        """Test using another folder for scenes."""

        folder = self.folder / 'other'
        folder.mkdir()
        files = Files(folder='other')
        self.assertEqual(Path(files.save({}, 'mine')['path']), folder / 'mine.json')
        self.assertEqual([f['name'] for f in files.list()], ['mine'])
        self.assertFalse(Path('scenes').exists())

    def test_overwrite(self):
        """Test that another scene is only replaced if that is what is wanted."""

        files = Files()
        path = files.save({'title': 'First'}, 'mine')['path']
        self.assertEqual(files.save({'title': 'Second'}, 'mine'), {'exists': path})
        self.assertEqual(files.open('mine')['scene']['title'], 'First')
        files.save({'title': 'Second'}, 'mine', overwrite=True)
        self.assertEqual(files.open('mine')['scene']['title'], 'Second')

    def test_stays_short(self):
        """Test that what a scene left out is still left out after saving it."""

        path = self.folder / 'short.json'
        path.write_text('{"space": "oklab"}', 'utf-8')
        files = Files(path)
        given = files.open(str(path))['scene']
        given['theme'] = 'light'
        files.save(given, str(path), str(path), overwrite=True)
        self.assertEqual(json.loads(path.read_text('utf-8')), {'space': 'oklab', 'theme': 'light', 'layers': []})

    def test_beside(self):
        """Test that names are next to the current scene."""

        # Unless that is in the folder for scenes, where names can have a folder, and always start at the same one
        for current in ('a.json', 'gamut/a.json', 'gamut/cie/a.json'):
            with self.subTest(current=current):
                path = str(self.folder / 'scenes' / current)
                self.assertEqual(Files().locate('b', path), self.folder / 'scenes' / 'b.json')
                self.assertEqual(Files().locate('mix/b', path), self.folder / 'scenes' / 'mix' / 'b.json')
        current = self.folder / 'other' / 'a.json'
        self.assertEqual(Files().locate('b', str(current)), self.folder / 'other' / 'b.json')
        self.assertEqual(Files().locate('b.JSON', str(current)).name, 'b.JSON')

    def test_no_other_folders(self):
        """Test that folders are not made up because of a typing mistake."""

        for name, folder in (('nope/mine', self.folder / 'scenes' / 'nope'), ('../nope/mine', self.folder / 'nope')):
            with self.subTest(name=name):
                self.assertEqual(Files().save({}, name), {'missing': str(folder)})
                self.assertFalse(Path('scenes').exists())
                self.assertFalse(folder.exists())

    def test_create_folder(self):
        """Test that folders are created if that is what is wanted, after which nobody has to ask."""

        files = Files()
        path = files.save({'title': 'Mine'}, 'gamut/cie/mine', create=True)['path']
        self.assertEqual(Path(path), self.folder / 'scenes' / 'gamut' / 'cie' / 'mine.json')
        self.assertIn('path', files.save({}, 'gamut/cie/other', path))
        self.assertEqual(files.open('gamut/cie/mine')['scene']['title'], 'Mine')

    def test_describe(self):
        """Test what scenes can be found by, and that those that are broken can be found as well."""

        folder = self.folder / 'scenes' / 'mix'
        folder.mkdir(parents=True)
        layers = [{'type': 'gamut'}, {'type': 'mix'}, {'type': 'gamut'}]
        for name, text in (
            ('a', json.dumps({'title': 'Mine', 'view': '2d', 'space': 'oklab', 'layers': layers})),
            ('b', json.dumps({'view': 'cie', 'layers': []})),
            ('c', '{'), ('d', '{"view": "nope"}'), ('e', '[1]')
        ):
            (folder / f'{name}.json').write_text(text, 'utf-8')
        found = Files().describe()
        self.assertEqual({f['group'] for f in found}, {'mix'})
        self.assertEqual([(f['name'], f['title'], f['about']) for f in found], [
            ('a', 'Mine', ['2d', 'oklab', 'gamut', 'mix']), ('b', '', ['cie']), ('c', '', []),
            ('d', '', []), ('e', '', [])
        ])

    def test_groups(self):
        """Test that scenes are listed by the folder they are in, and which ones are not listed."""

        names = (
            'b.json', 'a.json', 'mix/z.json', 'gamut/b.json', 'gamut/a.json', 'gamut/cie/c.json', 'gamut-2/d.json',
            'b-2.json', '.hidden/e.json', 'mix/.hidden/f.json', '.g.json', 'mix/notes.txt'
        )
        for name in names:
            path = self.folder / 'scenes' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}', 'utf-8')
        elsewhere = self.folder / 'h.json'
        elsewhere.write_text('{}', 'utf-8')
        expected = [
            (None, 'h.json'), ('', 'a'), ('', 'b'), ('', 'b-2'), ('gamut', 'a'), ('gamut', 'b'), ('gamut/cie', 'c'),
            ('gamut-2', 'd'), ('mix', 'z')
        ]
        self.assertEqual([(f['group'], f['name']) for f in Files(elsewhere).list()], expected)

    def test_errors(self):
        """Test files that can't be used."""

        files = Files()
        with self.assertRaises(SceneError):
            files.open('missing')
        path = self.folder / 'broken.json'
        path.write_text('{', 'utf-8')
        with self.assertRaises(SceneError):
            files.open(str(path))

    def test_new(self):
        """Test starting with a scene that doesn't exist yet."""

        path = self.folder / 'new.json'
        self.assertIsNone(Files(path).open(str(path))['scene'])


class TestJobs(util.Case):
    """Test handing out scenes to draw."""

    def test_jobs(self):
        """Test that every scene is handed out once, and that outcomes belong to the right one."""

        jobs = Jobs(['a', 'b'])
        expected = [{'id': 0, 'scene': 'a'}, {'id': 1, 'scene': 'b'}, {'done': True}]
        self.assertEqual([jobs.take() for _ in range(3)], expected)
        jobs.finish(1, error='failed')
        jobs.finish(0, image=b'image')
        self.assertEqual(jobs.wait(0, 1), (b'image', None))
        self.assertEqual(jobs.wait(1, 1), (None, 'failed'))
        self.assertIsNone(jobs.wait(1, 0.01))

    def test_resume(self):
        """Test starting over with a scene after there was nothing to draw with."""

        jobs = Jobs(['a', 'b', 'c'])
        jobs.take()
        jobs.finish(0, image=b'image')
        jobs.take()
        jobs.finish(1, error='failed', lost=True)
        self.assertTrue(jobs.lost)
        jobs.resume(1)
        self.assertFalse(jobs.lost)
        self.assertIsNone(jobs.wait(1, 0.01))
        expected = [{'id': 1, 'scene': 'b'}, {'id': 2, 'scene': 'c'}, {'done': True}]
        self.assertEqual([jobs.take() for _ in range(3)], expected)


class TestServer(util.FolderCase):
    """Test requests."""

    def setUp(self):
        """Start a server."""

        super().setUp()
        self.server = Server()
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()

        def stop():
            self.server.shutdown()
            # Windows cannot remove a folder that a process is in, and closing the server doesn't wait for those
            self.server.models.pool.shutdown()
            self.server.server_close()
            thread.join()

        self.addCleanup(stop)

    def request(self, method, path, body=None, **headers):
        """Get the status, type, and content of a response."""

        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=60)
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            return response.status, response.getheader('Content-Type'), response.read()
        finally:
            connection.close()

    def ask(self, path, data, status=200):
        """Ask for something the way the page does."""

        found, _, body = self.request('POST', path, json.dumps(data), **{'X-Explorer': '1'})
        self.assertEqual(found, status, body[:200])
        return json.loads(body)

    def test_page(self):
        """Test that all of the page is there."""

        for path, (_, kind) in PAGE.items():
            with self.subTest(path=path):
                status, found, body = self.request('GET', path)
                self.assertEqual(status, 200)
                self.assertTrue(found.startswith(kind))
                self.assertTrue(body)
        self.assertEqual(self.request('GET', '/nope')[0], 404)
        self.assertEqual(self.request('GET', '/../server.py')[0], 404)

    def test_info(self):
        """Test what the window starts with."""

        info = json.loads(self.request('GET', '/info')[2])
        self.assertEqual(info['files'], [])
        self.assertEqual(Path(info['folder']), self.folder / 'scenes')
        self.assertEqual(info['version'], __version__)

    def test_strangers(self):
        """Test that other sites are not answered."""

        self.assertEqual(self.request('GET', '/info', Host='example.com')[0], 403)
        self.assertEqual(self.request('POST', '/plot', '{}')[0], 403)
        self.assertEqual(self.request('POST', '/plot', '{}', **{'X-Explorer': '1', 'Host': 'example.com'})[0], 403)

    def test_plot(self):
        """Test plotting."""

        result = self.ask('/plot', {'layers': [{'type': 'colors', 'colors': ['red']}]})
        self.assertEqual(len(result['plots'][0]['marks']), 1)
        self.assertIn('nope', self.ask('/plot', {'space': 'nope'}, 400)['error'])

    def test_complete(self):
        """Test filling in what a scene leaves out, including what older ones have."""

        given = {'view': '2d', 'space': 'cmyk', 'diagram': {'legend': False}, 'layers': [{'type': 'colors'}]}
        result = self.ask('/complete', given)
        self.assertEqual(result, scene.normalize(given))
        self.assertEqual(result['legend'], 'none')
        self.assertIn('nope', self.ask('/complete', {'layers': [{'type': 'nope'}]}, 400)['error'])
        # What a new scene starts with already is
        starter = scene.info()['starter']
        self.assertEqual(self.ask('/complete', starter), starter)
        for view, layers in scene.info()['starters'].items():
            with self.subTest(view=view):
                result = self.ask('/complete', {'view': view, 'layers': layers})
                self.assertEqual(result['layers'], layers)
                # There is something to see
                plots = scene.plot(result)['plots']
                self.assertTrue(all(view in LAYERS[layer['type']].views for layer in layers))
                self.assertFalse([p['error'] for p in plots if p.get('error')])
        self.ask('/nope', {}, 404)
        self.ask('/job', {}, 404)

    def test_model(self):
        """Test that a solid that is sampled in parts is the same as one that is not."""

        for peak in (None, 1000):
            given = scene.normalize({'detail': 'draft', 'layers': [{'type': 'gamut', 'peak': peak}]})
            status, kind, body = self.request(
                'POST', '/model', json.dumps({'scene': given, 'layer': 0, 'full': False}), **{'X-Explorer': '1'}
            )
            with self.subTest(peak=peak):
                self.assertEqual((status, kind), (200, 'application/octet-stream'))
                options = {**{k: given[k] for k in (*geometry.SHOWN, 'detail')}, 'peak': peak}
                positions, colors = geometry.sample(
                    {**options, 'gamut': 'srgb', 'full': False}, 0, DETAIL['draft'][0]
                )
                self.assertTrue(body == positions + colors)

    def test_surfaces(self):
        """Test that surfaces that are sampled in parts are the same as those that are not."""

        for colors in (['red', 'blue'], []):
            given = scene.normalize({'layers': [{'type': 'delta-e', 'colors': colors, 'resolution': 8}]})
            status, kind, body = self.request(
                'POST', '/model', json.dumps({'scene': given, 'layer': 0}), **{'X-Explorer': '1'}
            )
            self.assertEqual((status, kind), (200, 'application/octet-stream'))
            options = geometry.surfaces(given['layers'][0], given)
            self.assertTrue(body == b''.join(geometry.sample_surfaces(options, 0, 16 * 3 * len(colors))))

    def test_mapped(self):
        """Test that a slice that is mapped in parts is the same as one that is not, and that it can be a rough one."""

        given = scene.normalize({'view': '2d', 'space': 'oklch', 'layers': [{'type': 'mapped'}]})
        sizes = []
        for quick in (True, False):
            status, kind, body = self.request(
                'POST', '/mapped', json.dumps({'scene': given, 'layer': 0, 'quick': quick}), **{'X-Explorer': '1'}
            )
            self.assertEqual((status, kind), (200, 'application/octet-stream'))
            sizes.append(len(body))
            if quick:
                options = geometry.lattice(given['layers'][0], {**given, 'detail': 'draft'})
                places, colors = geometry.sample_mapped(options, 0, options['grid'][1] + 1)
                self.assertTrue(body == places + colors)
        self.assertLess(sizes[0], sizes[1])

    def test_probe(self):
        """Test looking something up."""

        found = self.ask('/probe', {'space': 'srgb', 'point': [1, 0, 0]})
        self.assertIn('#ff0000', found['text'])
        found = self.ask('/probe', {
            'light': [2, 2, 2], 'white': 'D65', 'display': 'srgb', 'filter': {'name': '', 'amount': None, 'options': {}}
        })
        self.assertIn('0.3127', found['text'])
        self.assertClose(found['rgb'], [1, 1, 1])

    def test_preview(self):
        """Test what colors look like next to where they are typed."""

        green = 'color(display-p3 0 1 0)'
        found = self.ask('/preview', {'colors': ['red', '#0000ff80', 'nope', '', green], 'scene': {'fit': 'clip'}})
        self.assertEqual([found[0]['rgb'], found[0]['alpha'], found[0]['outside']], [[1, 0, 0], 1, False])
        self.assertClose([*found[1]['rgb'], found[1]['alpha']], [0, 0, 1, 128 / 255])
        self.assertEqual(found[2:4], [None, None])
        self.assertClose(found[4]['rgb'], [0, 1, 0])
        self.assertTrue(found[4]['outside'])
        # It goes by what the scene does with colors that are outside of the display
        other = self.ask('/preview', {'colors': [green], 'scene': {'fit': 'raytrace'}})
        self.assertGreater(other[0]['rgb'][0] + other[0]['rgb'][2], 0.01)
        other = self.ask('/preview', {'colors': [green], 'scene': {'display': 'display-p3'}})
        self.assertClose(other[0]['rgb'], [0, 1, 0])
        self.assertFalse(other[0]['outside'])
        self.ask('/preview', {'colors': ['red'], 'scene': {'fit': 'scale', 'fit-options': {'adaptive': 1}}}, 400)

    def test_pick(self):
        """Test what a color picker shows."""

        found = self.ask('/pick', {'text': 'color(display-p3 0 1 0)', 'to': 'oklch', 'scene': {}})
        self.assertEqual([found['space'], found['outside'], len(found['tracks'])], ['oklch', True, 3])
        self.assertClose(found['coords'], Color('color(display-p3 0 1 0)').convert('oklch').coords())
        # Text, what is shown for it, and coordinates are all the same color, even if there is no hue
        found = self.ask('/pick', {'space': 'okhsl', 'coords': [None, 0, 0.5], 'alpha': 0.5, 'scene': {}})
        self.assertIsNone(found['coords'][0])
        self.assertEqual(self.ask('/pick', {'text': found['text'], 'scene': {}}), found)
        self.assertEqual(found['alpha'], 0.5)
        for data in (
            {'text': 'nope'}, {'text': 'red', 'to': 'nope'}, {'space': 'nope', 'coords': [0, 0, 0], 'alpha': 1}
        ):
            self.ask('/pick', {**data, 'scene': {}}, 400)

    def test_pick_all(self):
        """Test that every space can be picked in, even if a color is far out of range."""

        for space, channels in CHANNELS.items():
            for text in ('orange', 'black', 'white', 'color(srgb 3 -1 0)'):
                with self.subTest(space=space, text=text):
                    found = pick({'text': text, 'to': space, 'scene': {}})
                    # Browsers can't read anything else
                    json.dumps(found, allow_nan=False)
                    self.assertEqual([len(t) for t in found['tracks']], [25] * len(channels))
                    again = pick({**{k: found[k] for k in ('space', 'coords', 'alpha')}, 'scene': {}})
                    self.assertEqual(Color(again['text']).space(), space)

    def test_files(self):
        """Test saving a scene, and opening it again."""

        saved = self.ask('/save', {'scene': {'title': 'Mine'}, 'name': 'mine', 'current': '', 'overwrite': False})
        found = self.ask('/open', {'name': saved['path'], 'current': ''})
        self.assertEqual(found['scene']['title'], 'Mine')
        self.assertIn('does not exist', self.ask('/open', {'name': 'nope', 'current': ''}, 400)['error'])
