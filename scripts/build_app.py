'''Puts the application of `app/` and all that it needs in a folder that any web server can serve.

    python -m scripts.build_app            # writes build/app, and opens it in the browser
    python -m scripts.build_app --no-open  # only writes build/app

The simulation runs in the browser: Pyodide is Python compiled for it. Its files, and the ones of three.js that
draws the lap in 3D, are downloaded once, from the npm and PyPI registries, and checked. The application itself needs no internet afterwards, apart from its fonts.
'''
import hashlib
import io
import json
import shutil
import sys
import tarfile
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).parent.parent
BUILD = ROOT / 'build'
APP = BUILD / 'app'
PORT = 8000

PYODIDE = ('https://registry.npmjs.org/pyodide/-/pyodide-314.0.8.tgz', '9a52704e0ae5b07aaacb8e4fed9f1658e8024694a078695ea45ac79dee4cefcb')
# numpy made for the version of Python of Pyodide
NUMPY = ('https://files.pythonhosted.org/packages/03/bb/0b255999cbec85fd50dbfcbc231f2a4c2ad074e5684621e172ecb3740c42/'
         'numpy-2.6.0-cp314-cp314-pyemscripten_2026_0_wasm32.whl', '25d2d483a1f15de63ea4a840f2ba0995bcf6e752a51394d67d3460632022a7fc')
# Draws the lap in 3D
THREE = ('https://registry.npmjs.org/three/-/three-0.187.0.tgz', 'ff540832ded0cfe919764d24a3d88f3e2a05f23303f876423e4f893841e90728')
THREE_FILES = ('build/three.module.js', 'build/three.core.js', 'LICENSE')
PYODIDE_FILES = ('pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json')

def _download(address, expected):
    '''The content of a file, kept in `build/downloads` for the next time.'''
    path = BUILD / 'downloads' / address.rsplit('/', 1)[1]
    if not path.exists():
        print(f'Downloading {path.name}', flush=True)
        with urlopen(address) as response:
            content = response.read()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        path.unlink()
        raise ValueError(f'{path.name} is not the expected file')
    return content

def _extract(package, names, folder):
    '''Takes a few files of an npm package.'''
    folder.mkdir()
    with tarfile.open(fileobj=io.BytesIO(_download(*package))) as content:
        for name in names:
            (folder / Path(name).name).write_bytes(content.extractfile(f'package/{name}').read())

def model_files():
    '''The code and the data of the simulation, by path.'''
    names = ['app/__init__.py', 'app/workshop.py', 'data/drs_zones.csv']
    for pattern in ('sim_core/*.py', 'data/*line.csv', 'data/*-track.csv', 'data/telemetry/*.csv'):
        names += sorted(path.relative_to(ROOT).as_posix() for path in ROOT.glob(pattern))
    return {name: (ROOT / name).read_text(encoding='utf-8') for name in names}

def build():
    if APP.exists():
        shutil.rmtree(APP)
    APP.mkdir(parents=True)
    for path in (ROOT / 'app').iterdir():
        if path.suffix in ('.html', '.css', '.js'):
            shutil.copy(path, APP)
    _extract(PYODIDE, PYODIDE_FILES, APP / 'pyodide')
    _extract(THREE, THREE_FILES, APP / 'three')
    (APP / 'pyodide' / 'numpy.whl').write_bytes(_download(*NUMPY))
    (APP / 'model.json').write_text(json.dumps(model_files()), encoding='utf-8')

if __name__ == '__main__':
    build()
    print(f'The application is in {APP}')
    if '--no-open' not in sys.argv:
        SimpleHTTPRequestHandler.extensions_map.update({'.mjs': 'text/javascript', '.js': 'text/javascript', '.wasm': 'application/wasm'})
        server = ThreadingHTTPServer(('127.0.0.1', PORT), partial(SimpleHTTPRequestHandler, directory=APP))
        print(f'Open http://localhost:{PORT} (Ctrl+C to stop)', flush=True)
        webbrowser.open(f'http://localhost:{PORT}')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
