"""
Explore color spaces.

    coloraide-explorer explore [scene.json]
    coloraide-explorer render scene.json -o image.png
"""
import argparse
import os
import sys
from .__meta__ import __version__

EXTRAS = 'coloraide_extras.everything:ColorAll'


def main(argv=None):
    """Main."""

    parser = argparse.ArgumentParser(prog='coloraide-explorer', description='Explore color spaces.')
    parser.add_argument('--version', '-V', action='version', version=f'%(prog)s {__version__}')
    commands = parser.add_subparsers(dest='command', required=True)

    window = commands.add_parser('explore', help='Open an interactive window.')
    window.add_argument('scene', nargs='?', help='Scene to open and save to. It will be created if needed.')
    window.add_argument('--port', '-p', type=int, default=8790, help='Port to use, 0 being any that is free.')
    window.add_argument('--no-open', '-n', action='store_true', help="Don't open a browser.")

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

    for command in (window, image):
        command.add_argument(
            '--scenes', '-f', dest='folder', metavar='FOLDER',
            help='Folder for scenes, `scenes` in the current folder being the default.'
        )
        which = command.add_mutually_exclusive_group()
        which.add_argument(
            '--color', metavar='MODULE:NAME',
            help="Color object to use, such as 'project.colors:Color', to have what it registers. Also: EXPLORER_COLOR."
        )
        which.add_argument(
            '--extras', dest='color', action='store_const', const=EXTRAS,
            help='Use the Color object of ColorAide Extras.'
        )

    args = parser.parse_args(argv)
    if args.color:
        # Processes that are started to do some of the math need it as well
        os.environ['EXPLORER_COLOR'] = args.color
    try:
        # Everything after this depends on which one it is
        from . import color  # noqa: F401
    except ImportError as e:
        print(f'Error: {e}', file=sys.stderr)
        return 1
    from .commands import run
    return run(args)


if __name__ == '__main__':
    sys.exit(main())
