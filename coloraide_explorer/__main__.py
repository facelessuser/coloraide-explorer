"""
Explore color spaces.

    coloraide-explorer explore [scene.json]
    coloraide-explorer render scene.json -o image.png
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path
import coloraide
from .__meta__ import __version__
from .scene import SceneError, normalize, plot, set_defaults, takes_text
from .server import SCENES, Server

# Belongs to whoever is using this, so it is wherever they are working
DEFAULTS = Path('defaults.json')
COMMANDS = (
    'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome', 'msedge', 'brave-browser',
    'firefox', 'firefox-esr'
)
APPS = (
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
    '/Applications/Firefox.app/Contents/MacOS/firefox',
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Mozilla Firefox\firefox.exe',
)


def find_browser():
    """Find a browser to draw with."""

    given = os.environ.get('EXPLORER_BROWSER')
    if given:
        return given
    for path in APPS:
        if os.path.exists(path):
            return path
    for name in COMMANDS:
        found = shutil.which(name)
        if found:
            return found
    raise SceneError('Could not find Chrome, Chromium, Edge, Brave, or Firefox. Use --browser to say where one is.')


def is_firefox(browser):
    """Check whether a browser is Firefox. All others are based on Chromium."""

    return 'firefox' in Path(browser).name.lower()


def launch(browser, profile, url, software=False):
    """Start a browser that nobody sees, with a profile of its own, and if asked to, without using the graphics card."""

    os.makedirs(profile, exist_ok=True)
    if is_firefox(browser):
        options = ['--headless', '--no-remote', '--profile', profile]
    else:
        options = [
            '--headless=new', f'--user-data-dir={profile}', '--no-first-run', '--no-default-browser-check',
            '--disable-extensions', '--force-color-profile=srgb', '--enable-unsafe-swiftshader'
        ]
        if software:
            options.append('--use-angle=swiftshader')
    try:
        return subprocess.Popen([browser, *options, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        raise SceneError(f'Could not start {browser}: {e.strerror}') from e


def stop(process):
    """Stop a browser."""

    process.terminate()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def change(scene, setting):
    """Apply a change such as `camera.azimuth=30` or `layers.0.gamut=rec2020`."""

    path, separator, text = setting.partition('=')
    if not separator:
        raise SceneError(f"'{setting}' should look like name=value")
    try:
        value = json.loads(text)
    except ValueError:
        # Anything that isn't JSON is text
        value = text
    *parents, last = path.split('.')
    target = scene
    try:
        for name in parents:
            target = target[int(name)] if isinstance(target, list) else target.setdefault(name, {})
        if isinstance(target, list):
            target[int(last)] = value
        else:
            # Some text happens to be JSON as well
            target[last] = text if not isinstance(value, str) and takes_text(parents, target, last) else value
    except (ValueError, IndexError, TypeError, AttributeError) as e:
        raise SceneError(f"There is no '{path}' to set") from e


def load(source, settings=()):
    """Load a scene from a file, or from standard input."""

    try:
        scene = json.loads(sys.stdin.read() if str(source) == '-' else Path(source).read_text('utf-8'))
        for setting in settings:
            change(scene, setting)
        return normalize(scene)
    except OSError as e:
        raise SceneError(f'{source}: {e.strerror}') from e
    except ValueError as e:
        raise SceneError(f'{source}: {e}') from e


def get_folder(args):
    """Get the folder for scenes."""

    if args.folder and not os.path.isdir(args.folder):
        # Only the usual one is created when needed, as this is more likely to be a typing mistake
        raise SceneError(f'{args.folder} is not a folder')
    return Path(args.folder or SCENES)


def explore(args):
    """Open the window."""

    folder = get_folder(args)
    path = Path(args.scene) if args.scene else None
    if path and path.exists():
        load(path)
    elif path and path.suffix != '.json':
        raise SceneError(f'{path} should end with .json')
    try:
        server = Server(args.port, path, folder=folder)
    except OSError as e:
        raise SceneError(f'Port {args.port} is not available, use --port to pick another') from e
    # There can be more than one, and which it is depends on how this is run
    print(f'Using ColorAide {coloraide.__version__} from {Path(coloraide.__file__).parent}')
    print(f'Exploring at {server.url} (Ctrl+C to stop)', flush=True)
    if not args.no_open:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


def outputs(args, sources):
    """Decide where each image goes."""

    if len(sources) == 1 and not args.all and args.output and not os.path.isdir(args.output):
        path = Path(args.output)
        if path.suffix.lower() != '.png':
            raise SceneError('Images are always PNG, so the output should end with .png')
        return [path]
    folder = Path(args.output or '.')
    if folder.suffix.lower() == '.png':
        raise SceneError('The output needs to be a folder when there is more than one scene')
    paths = [folder / ('scene.png' if str(s) == '-' else f'{Path(s).stem}.png') for s in sources]
    if len(set(paths)) != len(paths):
        raise SceneError('Some of the scenes have the same name and would overwrite each other')
    return paths


def rename(paths, suffix):
    """Add something to the end of the name of all images."""

    if any(c in suffix for c in '/\\'):
        raise SceneError(f"'{suffix}' is added to the name of images, so it can't have a folder in it")
    return [path.with_name(f'{path.stem}{suffix}{path.suffix}') for path in paths]


def dress(theme, jobs, paths):
    """Give all scenes a theme. With both, there are two images of each, which are named after their theme."""

    if theme != 'both':
        return [{**job, 'theme': theme} for job in jobs] if theme else jobs, paths
    themes = ('dark', 'light')
    return (
        [{**job, 'theme': t} for job in jobs for t in themes],
        [path.with_name(f'{path.stem}-{t}{path.suffix}') for path in paths for t in themes]
    )


def render(args):
    """Draw scenes without opening a window."""

    folder = get_folder(args)
    sources = [*args.scenes, *(sorted(folder.glob('*.json')) if args.all else [])]
    if not sources:
        raise SceneError('There is nothing to render, give a scene or use --all')
    paths = rename(outputs(args, sources), args.suffix)
    jobs = [load(s, args.set) for s in sources]

    # Find out about bad colors and options before drawing anything
    for source, job in zip(sources, jobs):
        for i, result in enumerate(plot(job)['plots'], 1):
            if 'error' in result:
                raise SceneError(f"{source}: Layer {i} ({job['layers'][i - 1]['type']}): {result['error']}")

    jobs, paths = dress(args.theme, jobs, paths)
    return draw(args.browser or find_browser(), jobs, paths, args.timeout)


def draw(browser, jobs, paths, timeout):
    """Have a browser draw scenes, returning an exit code."""

    server = Server(jobs=jobs)
    waiting = server.jobs
    assert waiting is not None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f'{server.url}?render'
    software = False
    process = None
    failed = 0
    # The browser may still be tidying up when it is stopped
    with tempfile.TemporaryDirectory(prefix='explorer-', ignore_cleanup_errors=True) as profile:
        try:
            process = launch(browser, os.path.join(profile, 'first'), url)
            for i, path in enumerate(paths):
                result = wait(waiting, i, process, timeout)
                if waiting.lost and not software and not is_firefox(browser):
                    # Not every machine has graphics that work, but it can always be done slowly
                    print('The graphics card cannot be used, continuing without it', file=sys.stderr)
                    software = True
                    stop(process)
                    waiting.resume(i)
                    # What was just stopped may not be done with its profile
                    process = launch(browser, os.path.join(profile, 'second'), url, software)
                    result = wait(waiting, i, process, timeout)
                if result is None:
                    reason = f'{browser} stopped' if process.poll() else f'gave up after {timeout:g} seconds'
                    print(f'{path}: {reason}', file=sys.stderr)
                    failed += len(paths) - i
                    break
                image, error = result
                if error:
                    print(f'{path}: {error}', file=sys.stderr)
                    failed += 1
                    if waiting.lost:
                        failed += len(paths) - i - 1
                        break
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(image)
                print(path, flush=True)
        finally:
            if process:
                stop(process)
            server.shutdown()
            server.server_close()
    return 1 if failed else 0


def wait(waiting, index, process, timeout):
    """Wait for the outcome of a scene, there being none if it takes too long or if the browser stops."""

    result = None
    end = time.monotonic() + timeout
    while result is None and time.monotonic() < end and not process.poll():
        result = waiting.wait(index, 0.5)
    return result


def main(argv=None):
    """Main."""

    parser = argparse.ArgumentParser(prog='coloraide-explorer', description='Explore color spaces.')
    parser.add_argument('--version', '-V', action='version', version=f'%(prog)s {__version__}')
    commands = parser.add_subparsers(dest='command', required=True)

    window = commands.add_parser('explore', help='Open an interactive window.')
    window.add_argument('scene', nargs='?', help='Scene to open and save to. It will be created if needed.')
    window.add_argument('--port', '-p', type=int, default=8790, help='Port to use, 0 being any that is free.')
    window.add_argument('--no-open', '-n', action='store_true', help="Don't open a browser.")
    window.set_defaults(run=explore)

    image = commands.add_parser('render', help='Draw scenes to images without opening a window.')
    image.add_argument('scenes', nargs='*', help="Scenes to draw, '-' to read one from standard input.")
    image.add_argument('--all', '-a', action='store_true', help='Draw all the scenes in the folder for scenes.')
    image.add_argument('--output', '-o', help='Image to create, or a folder to put images in.')
    image.add_argument(
        '--set', '-s', action='append', default=[], metavar='NAME=VALUE',
        help="Change something in every scene: 'space=oklab', 'camera.azimuth=30', 'layers.0.gamut=rec2020'."
    )
    image.add_argument(
        '--theme', choices=['light', 'dark', 'both'],
        help='Theme to use instead of the one of the scene. Both adds the name of the theme to that of the images.'
    )
    image.add_argument(
        '--suffix', default='', metavar='TEXT',
        help="Add something to the name of every image. If it starts with a dash, use an equal sign: '--suffix=-light'."
    )
    image.add_argument(
        '--browser', '-b', help='Chromium based browser, or Firefox, to draw with. Also: EXPLORER_BROWSER.'
    )
    image.add_argument('--timeout', '-t', type=float, default=120, help='Seconds to wait on an image.')
    image.set_defaults(run=render)

    for command in (window, image):
        command.add_argument(
            '--scenes', '-f', dest='folder', metavar='FOLDER',
            help='Folder for scenes, `scenes` in the current folder being the default.'
        )

    args = parser.parse_args(argv)
    try:
        if DEFAULTS.exists():
            try:
                set_defaults(json.loads(DEFAULTS.read_text('utf-8')))
            except ValueError as e:
                raise SceneError(f'{DEFAULTS}: {e}') from e
        return args.run(args)
    except SceneError as e:
        print(f'Error: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
