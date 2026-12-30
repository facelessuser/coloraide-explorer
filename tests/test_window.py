"""
Test the window, by having a browser work its controls. What it does is in `window.js`.

This needs a browser. Without one it is skipped, except where tests are automated, as nobody would notice there.
"""
import json
import os
import re
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock
from coloraide_explorer import commands
from coloraide_explorer.layers import LAYERS
from coloraide_explorer.server import Handler, Server
from . import util

SCRIPT = Path(__file__).with_name('window.js')
# How long there can be no progress
PATIENCE = 90


class WindowHandler(Handler):
    """Serve the window as usual, along with what works its controls."""

    def do_GET(self):
        """Serve the page."""

        if self.path == '/window.js':
            self.respond(SCRIPT.read_bytes(), 'text/javascript')
        else:
            super().do_GET()

    def respond(self, body, kind='application/json', status=200):
        """Add the script to the page, ahead of the window so that it sees everything."""

        if kind == 'text/html':
            first = b'<script type="module" src="/app.js">'
            assert first in body
            body = body.replace(first, b'<script type="module" src="/window.js"></script>' + first)
        super().respond(body, kind, status)

    def answer(self, path, data):
        """Answer a request."""

        if path in ('/progress', '/results'):
            if path == '/results':
                self.server.results = data
            else:
                self.server.reached = data
            self.server.heard.set()
            self.respond({})
        else:
            super().answer(path, data)


@unittest.skipUnless(os.environ.get('CI') or util.has_browser(), 'There is no browser to test with')
class TestWindow(unittest.TestCase):
    """
    Test the window. It is done in a few parts, each with a browser and files of its own.

    They are done at the same time, except where tests are automated. Without a graphics card, several browsers are too
    much, and are so slow that nothing is done in time.
    """

    PARTS = ('first', 'second', 'files')

    # What is wrong with a scene can be anywhere in it
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        """Have a browser do everything."""

        # The window doesn't know about this one, other than by what it is told
        layers = mock.patch.dict(LAYERS, {'made-up': util.made_up()})
        layers.start()
        cls.addClassCleanup(layers.stop)
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name) / 'files' / 'scenes'
        with ThreadPoolExecutor(1 if os.environ.get('CI') else len(cls.PARTS)) as pool:
            done = list(pool.map(lambda part: cls.work(Path(temp.name) / part, part), cls.PARTS))
        cls.results = {name: problem for results in done for name, problem in results.items()}

    @staticmethod
    def work(temp, part):
        """Have a browser do a part of it, and get what was wrong with each test."""

        folder = temp / 'scenes'
        folder.mkdir(parents=True)
        (folder / 'taken.json').write_text('{"title": "taken"}', 'utf-8')

        server = Server(folder=folder)
        server.RequestHandlerClass = WindowHandler
        server.results, server.reached, server.heard = None, 'the start', threading.Event()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        # Large enough to not have the controls below the scene
        browser, profile = commands.find_browser(), str(temp / 'profile')
        process = commands.launch(browser, profile, f'{server.url}?part={part}', size=(1000, 700))
        try:
            while server.results is None:
                if not server.heard.wait(PATIENCE):
                    raise AssertionError(f'Nothing happened after: {server.reached}')
                server.heard.clear()
        finally:
            commands.stop(process)
            server.shutdown()
            server.server_close()
        return server.results

    def test_controls(self):
        """Test everything that the script tries."""

        names = re.findall(r"^  async '(.+?)'\(\)", SCRIPT.read_text('utf-8'), re.M)
        self.assertGreater(len(names), 10)
        self.assertEqual({*names, 'prepare a reload', 'carry on after a reload'}, set(self.results))
        for name, problem in self.results.items():
            with self.subTest(name):
                self.assertEqual(problem, '')

    def test_files(self):
        """Test what was saved."""

        saved = {path.stem: json.loads(path.read_text('utf-8')) for path in self.folder.glob('*.json')}
        self.assertEqual({'first', 'second', 'taken', 'flat', 'keys', 'starter', 'lean', 'full', 'empty'}, set(saved))
        self.assertEqual(('oklab', 'srgb'), (saved['first']['space'], saved['second']['space']))
        self.assertTrue((self.folder / 'gamut' / 'deep.json').is_file())
        # It was not replaced, as nobody agreed to that
        self.assertEqual({'title': 'taken'}, saved['taken'])
