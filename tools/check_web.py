"""
Check that the version without a server starts, and draws the first scene.

It is built with `build_web.py` first. All that it has in common with the other one is tested there, so this is only
about whether everything is there, Python starts in the browser, and the page gets along with it. Pyodide is downloaded.
"""
import json
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coloraide_explorer import commands  # noqa: E402

BUILD = ROOT / 'build'
PATIENCE = 120

# This is ahead of everything else in the page, so that nothing that goes wrong is missed
SCRIPT = """
<script>
{
  const tell = found => fetch('/done', {method: 'POST', body: JSON.stringify(found)})
  const fail = problem => tell({problem: String(problem)})
  // Files that are missing only tell what they were for, and only while it is on its way down
  addEventListener('error', e => fail(e.message || `${e.target.src || e.target.href} did not load`), true)
  addEventListener('unhandledrejection', e => fail(e.reason))
  addEventListener('load', async () => {
    const {Renderer} = await import('./renderer.js')
    const {draw} = Renderer.prototype
    Renderer.prototype.draw = function(...args) {
      const result = draw.apply(this, args)
      const {solids} = this
      if (solids.length) {
        const sizes = solids.map(s => s.size)
        tell({sizes, starts: window.explorerTimes.filter(t => t.path === 'start').map(t => Math.round(t.total))})
      }
      return result
    }
    const box = document.getElementById('status')
    const look = () => {
      const text = box.textContent
      return !text || ['Loading…', 'Working…'].includes(text) || fail(text)
    }
    new MutationObserver(look).observe(box, {childList: true})
    look()
  })
}
</script>
"""


class Handler(SimpleHTTPRequestHandler):
    """Serve what was built, from a folder as it may not be at the root of a site, and hear how it went."""

    server: 'Server'

    def log_message(self, *args):
        """Keep quiet."""

    def send_error(self, code, message=None, explain=None):
        """Remember what is missing."""

        self.server.tell({'problem': f'{self.path}: {code}'})
        super().send_error(code, message, explain)

    def do_GET(self):
        """Serve a file."""

        if self.path != '/web/':
            super().do_GET()
            return
        body = (BUILD / 'web' / 'index.html').read_text('utf-8').replace('<head>', f'<head>{SCRIPT}').encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        """Hear how it went."""

        self.server.tell(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        self.send_response(204)
        self.end_headers()


class Server(ThreadingHTTPServer):
    """The server."""

    daemon_threads = True
    # Everything is asked for at once
    request_queue_size = 128

    def __init__(self):
        """Initialize."""

        super().__init__(('127.0.0.1', 0), partial(Handler, directory=str(BUILD)))
        self.found = {'problem': f'Nothing was drawn within {PATIENCE} seconds'}
        self.heard = threading.Event()

    def tell(self, found):
        """Keep what is known first, as anything else is likely to follow from it."""

        if not self.heard.is_set():
            self.found = found
            self.heard.set()

    def handle_error(self, request, client_address):
        """Ignore the page hanging up."""


def main():
    """Main."""

    if not (BUILD / 'web' / 'index.html').exists():
        return 'There is nothing to check, use build_web.py first'
    server = Server()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        url = f'http://127.0.0.1:{server.server_address[1]}/web/'
        process = commands.launch(commands.find_browser(), profile, url, size=(1000, 700))
        try:
            server.heard.wait(PATIENCE)
        finally:
            commands.stop(process)
            server.shutdown()
    found = server.found
    if 'problem' in found:
        return f"The page does not work: {found['problem']}"
    # The first scene has two gamuts, and the one of Display P3 is larger
    if len(found['sizes']) != 2 or not 0 < min(found['sizes']) < max(found['sizes']):
        return f"The first scene is not what it should be: {found['sizes']}"
    print(f"The first scene was drawn, Python started in {found['starts']} ms")
    return 0


if __name__ == '__main__':
    sys.exit(main())
