"""
Build a version of ColorAide Explorer that doesn't need a server, only something that serves its files.

Everything is the same, except for what the page asks: Python runs in the browser with Pyodide. This is a prototype.
"""
import argparse
import re
import shutil
import zipfile
from pathlib import Path
import coloraide

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / 'coloraide_explorer'
OUTPUT = ROOT / 'build' / 'web'
# These are only about the server, and running it
LEFT_OUT = {'server.py', 'commands.py', '__main__.py'}


def main():
    """Main."""

    parser = argparse.ArgumentParser(prog='build_web', description='Build the version without a server.')
    parser.parse_args()
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    shutil.copytree(PACKAGE / 'page', OUTPUT)
    for path in (ROOT / 'web').iterdir():
        shutil.copy(path, OUTPUT)

    # It may not be at the root of a site
    for path in OUTPUT.iterdir():
        if path.suffix in ('.js', '.html'):
            text = re.sub(r"""(from '|href="|src=")/(?=\w)""", r'\1./', path.read_text('utf-8'))
            if path.name == 'index.html':
                text = text.replace('</head>', '  <link rel="stylesheet" href="./web.css">\n</head>')
            path.write_text(text, 'utf-8')

    with zipfile.ZipFile(OUTPUT / 'python.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for package in (PACKAGE, Path(coloraide.__file__).parent):
            for path in sorted(package.rglob('*.py')):
                if package != PACKAGE or path.name not in LEFT_OUT:
                    archive.write(path, path.relative_to(package.parent))
    size = sum(p.stat().st_size for p in OUTPUT.iterdir())
    print(f'{OUTPUT}: {size / 1024:.0f} KB, not counting Pyodide')


if __name__ == '__main__':
    main()
