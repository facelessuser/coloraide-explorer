"""A local server that does the color math for the page, whether someone is looking at the page or not."""
import json
import os
import threading
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import pairwise
from pathlib import Path
from urllib.parse import urlsplit
from .__meta__ import __version__
from . import chromaticity, filters, geometry
from . import scene as scenes
from .color import Color
from .fields import DETAIL, SPACELESS, SceneError
from .layers import LAYERS

HERE = Path(__file__).parent
# Belongs to whoever is using this, so unless they say otherwise, it is wherever they are working
SCENES = Path('scenes')
PAGE = {
    '/': ('index.html', 'text/html'),
    '/style.css': ('style.css', 'text/css'),
    '/app.js': ('app.js', 'text/javascript'),
    '/renderer.js': ('renderer.js', 'text/javascript'),
    '/chart.js': ('chart.js', 'text/javascript'),
    '/flat.js': ('flat.js', 'text/javascript'),
    '/spatial.js': ('spatial.js', 'text/javascript'),
    '/geometry.js': ('geometry.js', 'text/javascript'),
    '/picker.js': ('picker.js', 'text/javascript'),
    '/dialog.js': ('dialog.js', 'text/javascript'),
    '/marquee.js': ('marquee.js', 'text/javascript'),
    '/common.js': ('common.js', 'text/javascript'),
    '/logo.svg': ('logo.svg', 'image/svg+xml'),
}
# Large enough for an image of any size that is likely to be asked for
LIMIT = 512 * 1024 * 1024


def find(folder):
    """Find the scenes in a folder, followed by those in each of the folders in it. Hidden ones are left alone."""

    found: list[Path] = []
    for parent, folders, names in os.walk(folder):
        folders[:] = [f for f in folders if not f.startswith('.')]
        found.extend(Path(parent, n) for n in names if n.endswith('.json') and not n.startswith('.'))
    return sorted(found, key=lambda p: (p.parent.relative_to(folder).parts, p.stem))


class Files:
    """The scenes that can be opened: those in the folder for scenes, and any others that were used."""

    def __init__(self, first=None, folder=None):
        """Initialize with the scene to start with, and the folder for scenes."""

        self.folder = Path(folder or SCENES).resolve()
        self.first = str(Path(first).resolve()) if first else ''
        self.others = [self.first] if first else []
        self.lock = threading.Lock()

    def list(self):
        """List all the scenes. Those in the folder for scenes have a group, which is the folder within it."""

        own = {
            str(p): {'path': str(p), 'name': p.stem, 'group': p.parent.relative_to(self.folder).as_posix().lstrip('.')}
            for p in find(self.folder)
        }
        others = [{'path': p, 'name': Path(p).name, 'group': None} for p in self.others if p not in own]
        return [*others, *own.values()]

    def describe(self):
        """List all the scenes, along with what they can be found by. Those that are broken only have a name."""

        found = []
        for file in self.list():
            try:
                scene = scenes.normalize(self.read(Path(file['path'])) or {})
            except SceneError:
                found.append({**file, 'title': '', 'about': []})
                continue
            kinds = dict.fromkeys(layer['type'] for layer in scene['layers'])
            space = [] if scene['view'] in SPACELESS else [scene['space']]
            found.append({**file, 'title': scene['title'], 'about': [scene['view'], *space, *kinds]})
        return found

    def locate(self, name, beside=''):
        """
        Get the path for a name that someone typed.

        It starts at the folder for scenes, or if the given scene isn't anywhere in there, at the folder of that one.
        """

        folder = self.folder if not beside or self.folder in Path(beside).parents else Path(beside).parent
        path = (folder / Path(name).expanduser()).resolve()
        return path if path.suffix.lower() == '.json' else path.with_name(f'{path.name}.json')

    def used(self, path):
        """Describe a scene that was just used, along with all that there are now."""

        with self.lock:
            if str(path) not in self.others:
                self.others.append(str(path))
        return {'path': str(path), 'file': path.name, 'files': self.list()}

    def read(self, path):
        """Read a scene, there being nothing if it doesn't exist yet."""

        try:
            return json.loads(path.read_text('utf-8'))
        except FileNotFoundError:
            return None
        except OSError as e:
            raise SceneError(f'{path}: {e.strerror}') from e
        except ValueError as e:
            raise SceneError(f'{path}: {e}') from e

    def open(self, name, beside=''):
        """Open a scene."""

        path = self.locate(name, beside)
        scene = self.read(path)
        if scene is None and str(path) not in self.others:
            raise SceneError(f'{path} does not exist')
        return {'scene': scene and scenes.normalize(scene), **self.used(path)}

    def save(self, scene, name, current='', overwrite=False, create=False):
        """Save a scene, asking first if it would replace one that isn't the current one, or needs a new folder."""

        path = self.locate(name, current)
        if not overwrite and path.exists():
            return {'exists': str(path)}
        # The usual folder is always fine, but any other could be a typing mistake
        if not create and path.parent != self.folder and not path.parent.exists():
            return {'missing': str(path.parent)}
        scene = scenes.normalize(scene)
        if current:
            try:
                base = self.read(Path(current))
                scene = scenes.trim(scene, base) if base else scene
            except SceneError:
                # Whatever it was, it is no longer of any use
                pass
        try:
            path.parent.mkdir(parents=create, exist_ok=True)
            path.write_text(json.dumps(scene, indent=2, ensure_ascii=False) + '\n', 'utf-8')
        except OSError as e:
            raise SceneError(f'{path}: {e.strerror}') from e
        return self.used(path)


class Models:
    """Sample solids and slices using all available processors, remembering the most recent."""

    def __init__(self, size=24):
        """Initialize."""

        self.workers = max(1, (os.cpu_count() or 2) - 1)
        self.pool = ProcessPoolExecutor(self.workers)
        self.cache = OrderedDict()
        self.size = size
        self.lock = threading.Lock()

    def get(self, options, work=geometry.sample, count=0):
        """Get the positions, followed by the colors, of a solid, or of what else there is a certain count of."""

        key = json.dumps(options, sort_keys=True)
        with self.lock:
            future = self.cache.get(key)
            if future is None:
                count = count or DETAIL[options['detail']][0]
                edges = sorted({count * i // (self.workers * 2) for i in range(self.workers * 2 + 1)})
                future = [self.pool.submit(work, options, a, b) for a, b in pairwise(edges)]
                self.cache[key] = future
                while len(self.cache) > self.size:
                    self.cache.popitem(last=False)
            self.cache.move_to_end(key)
        parts = [f.result() for f in future]
        return b''.join([*(p[0] for p in parts), *(p[1] for p in parts)])

    def close(self):
        """Stop all the workers."""

        self.pool.shutdown(wait=False, cancel_futures=True)


class Jobs:
    """Scenes that are waiting for a page to draw them."""

    def __init__(self, jobs):
        """Initialize with a list of scenes."""

        self.jobs = jobs
        self.next = 0
        self.results = {}
        # Whether the page has nothing to draw with anymore, and gave up
        self.lost = False
        self.changed = threading.Condition()

    def take(self):
        """Get the next scene."""

        with self.changed:
            if self.next >= len(self.jobs):
                return {'done': True}
            self.next += 1
            return {'id': self.next - 1, 'scene': self.jobs[self.next - 1]}

    def finish(self, index, image=None, error=None, lost=False):
        """Store the outcome."""

        with self.changed:
            self.lost = lost
            self.results[index] = (image, error)
            self.changed.notify_all()

    def resume(self, index):
        """Hand out scenes again, starting with one that failed."""

        with self.changed:
            self.next = index
            self.lost = False
            self.results.clear()

    def wait(self, index, timeout):
        """Wait for the outcome of a scene, returning nothing if it never comes."""

        with self.changed:
            self.changed.wait_for(lambda: index in self.results, timeout)
            return self.results.pop(index, None)


class Handler(BaseHTTPRequestHandler):
    """Handle requests from the page."""

    protocol_version = 'HTTP/1.1'
    server: 'Server'

    def log_message(self, *args):
        """Keep quiet."""

    def respond(self, body, kind='application/json', status=200):
        """Send a response."""

        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind if '/octet' in kind or '/json' in kind else f'{kind}; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        """Only answer this machine, and not other sites that happen to be open in the same browser."""

        port = self.server.server_address[1]
        if self.headers.get('Host') not in (f'127.0.0.1:{port}', f'localhost:{port}'):
            return False
        # Other sites cannot set this without permission, which is never given
        return self.command == 'GET' or self.headers.get('X-Explorer') == '1'

    def do_GET(self):
        """Serve the page."""

        path = urlsplit(self.path).path
        if not self.trusted():
            self.close_connection = True
            self.respond({'error': 'Not allowed'}, status=403)
        elif path in PAGE:
            name, kind = PAGE[path]
            self.respond((HERE / 'page' / name).read_bytes(), kind)
        elif path == '/info':
            files = self.server.files
            self.respond({
                **scenes.info(), 'files': files.list(), 'first': files.first, 'folder': str(files.folder),
                'version': __version__
            })
        else:
            self.respond({'error': 'Not found'}, status=404)

    def do_POST(self):
        """Answer the page."""

        length = int(self.headers.get('Content-Length') or 0)
        if not self.trusted() or length > LIMIT:
            self.close_connection = True
            self.respond({'error': 'Not allowed'}, status=403)
            return
        body = self.rfile.read(length)
        path = urlsplit(self.path).path
        try:
            if path.startswith('/image/') and self.server.jobs:
                self.server.jobs.finish(int(path.rpartition('/')[2]), image=body)
                self.respond({})
                return
            self.answer(path, json.loads(body or b'null'))
        except SceneError as e:
            self.respond({'error': str(e)}, status=400)
        except (BrokenPipeError, ConnectionResetError):
            # The page moved on
            self.close_connection = True
        except Exception as e:
            self.respond({'error': f'{type(e).__name__}: {e}'}, status=500)

    def answer(self, path, data):
        """Answer a request that came with data."""

        server = self.server
        if path == '/plot':
            self.respond(scenes.plot(scenes.normalize(data)))
        elif path == '/complete':
            self.respond(scenes.normalize(data))
        elif path == '/model':
            scene = scenes.normalize(data['scene'])
            layer = scene['layers'][data['layer']]
            surfaces = LAYERS[layer['type']].surfaces
            if surfaces:
                options = surfaces(layer, scene)
                count = options['grid'][0] * len(options['surfaces'])
                body = server.models.get(options, geometry.sample_surfaces, count) if count else b''
                self.respond(body, 'application/octet-stream')
                return
            options = {k: scene[k] for k in (*geometry.SHOWN, 'detail')}
            options.update(
                gamut=layer['gamut'], within=layer['within'], peak=layer.get('peak'), full=bool(data['full'])
            )
            if scene['view'] == '2d':
                options['lay'] = geometry.laid(scene)
            self.respond(server.models.get(options), 'application/octet-stream')
        elif path == '/mapped':
            scene = scenes.normalize(data['scene'])
            if data.get('quick'):
                scene['detail'] = 'draft'
            options = geometry.lattice(scene['layers'][data['layer']], scene)
            self.respond(
                server.models.get(options, geometry.sample_mapped, options['grid'][1] + 1), 'application/octet-stream'
            )
        elif path == '/probe':
            if data.get('light'):
                white = chromaticity.WHITES[data['white']]
                most = max(data['light'])
                c = Color(chromaticity.LINEAR[data['display']], [max(0, v / most) for v in data['light']])
                rgb = c.convert(data['display']).coords(nans=False)
                self.respond({
                    'text': chromaticity.describe(data['light'], white, data['display']),
                    'rgb': filters.look(rgb, data['display'], data['filter'])
                })
            else:
                self.respond({'text': geometry.probe(data['space'], data['point'], data.get('layout'))})
        elif path == '/preview':
            self.respond(scenes.preview(data['colors'], data['scene']))
        elif path == '/pick':
            self.respond(scenes.pick(data))
        elif path == '/open':
            self.respond(server.files.open(data['name'], data['current']))
        elif path == '/describe':
            self.respond(server.files.describe())
        elif path == '/save':
            self.respond(server.files.save(
                data['scene'], data['name'], data['current'], data['overwrite'], data.get('create', False)
            ))
        elif path == '/job' and server.jobs:
            self.respond(server.jobs.take())
        elif path == '/failed' and server.jobs:
            server.jobs.finish(data['id'], error=data['error'], lost=data.get('lost', False))
            self.respond({})
        else:
            self.respond({'error': 'Not found'}, status=404)


class Server(ThreadingHTTPServer):
    """The server."""

    daemon_threads = True

    def __init__(self, port=0, first=None, jobs=None, folder=None):
        """Initialize with the file of the scene to start with and the folder for scenes, or with scenes to draw."""

        super().__init__(('127.0.0.1', port), Handler)
        self.models = Models()
        self.files = Files(first, folder)
        self.jobs = Jobs(jobs) if jobs else None
        self.url = f'http://127.0.0.1:{self.server_address[1]}/'

    def handle_error(self, request, client_address):
        """Ignore the page hanging up."""

    def server_close(self):
        """Close everything."""

        self.models.close()
        super().server_close()
