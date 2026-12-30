"""
Test the window, by having a browser work its controls. What it does is in `window.js`.

This needs a browser. Without one it is skipped, except where tests are automated, as nobody would notice there.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock
from coloraide_explorer import commands
from coloraide_explorer.layers import LAYERS
from coloraide_explorer.scene import SceneError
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

        if path in ('/progress', '/results', '/copied'):
            if path == '/results':
                self.server.results = data
            elif path == '/copied':
                self.server.copied.update(data)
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
        cls.copied = {}
        with ThreadPoolExecutor(1 if os.environ.get('CI') else len(cls.PARTS)) as pool:
            done = list(pool.map(lambda part: cls.work(Path(temp.name) / part, part, cls.copied), cls.PARTS))
        cls.results = {name: problem for results in done for name, problem in results.items()}

    @staticmethod
    def work(temp, part, copied):
        """Have a browser do a part of it, and get what was wrong with each test."""

        folder = temp / 'scenes'
        folder.mkdir(parents=True)
        (folder / 'taken.json').write_text('{"title": "taken"}', 'utf-8')

        server = Server(folder=folder)
        server.RequestHandlerClass = WindowHandler
        server.copied = copied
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

    def test_commands(self):
        """Test that what was copied hands over the scene as it is, in every shell that there is."""

        shells = [
            ('Bash, Zsh', name, [name, '-c']) for name in ('bash', 'zsh') if os.name != 'nt' and shutil.which(name)
        ]
        shells.extend(
            ('PowerShell', name, [name, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File'])
            for name in ('pwsh', 'powershell') if shutil.which(name)
        )
        if os.name == 'nt':
            shells.append(('Command Prompt', 'cmd', []))
        self.assertTrue(shells)

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            # It only has to tell what it was given
            told = folder / 'told.json'
            script = folder / 'tell.py'
            script.write_text(
                'import json, sys\n'
                f'with open({str(told)!r}, "w") as f:\n'
                '    json.dump([sys.argv[1:], sys.stdin.buffer.read().hex()], f)\n',
                'utf-8'
            )
            if os.name == 'nt':
                (folder / 'coloraide-explorer.bat').write_text(f'@"{sys.executable}" "{script}" %*\n', 'utf-8')
            else:
                program = folder / 'coloraide-explorer'
                program.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', 'utf-8')
                program.chmod(0o755)
            env = {**os.environ, 'PATH': f'{folder}{os.pathsep}{os.environ["PATH"]}'}

            for label, name, start in shells:
                with self.subTest(name):
                    told.unlink(missing_ok=True)
                    command = self.copied['copied'][label]
                    if label == 'PowerShell':
                        path = folder / 'command.ps1'
                        path.write_text(command, 'utf-8')
                        command = str(path)
                    done = subprocess.run(
                        [*start, command] if start else command.strip(),
                        shell=not start, env=env, cwd=folder, capture_output=True, timeout=60
                    )
                    self.assertTrue(told.exists(), done)
                    args, given = json.loads(told.read_text('utf-8'))
                    data = bytes.fromhex(given)
                    try:
                        with mock.patch('sys.stdin', io.TextIOWrapper(io.BytesIO(data))):
                            scene = commands.load('-')
                    except SceneError as e:
                        self.fail(f'{e}: {data[:60]!r}, {done}')
                    self.assertEqual(['render', '-', '-o'], args[:3])
                    self.assertTrue(args[3].endswith('.png'), args)
                    self.assertEqual(self.copied['title'], scene['title'])
                    self.assertIn('layers', scene)

    def test_files(self):
        """Test what was saved."""

        saved = {path.stem: json.loads(path.read_text('utf-8')) for path in self.folder.glob('*.json')}
        self.assertEqual({'first', 'second', 'taken', 'flat', 'keys', 'starter', 'lean', 'full', 'empty'}, set(saved))
        self.assertEqual(('oklab', 'srgb'), (saved['first']['space'], saved['second']['space']))
        self.assertTrue((self.folder / 'gamut' / 'deep.json').is_file())
        # It was not replaced, as nobody agreed to that
        self.assertEqual({'title': 'taken'}, saved['taken'])
