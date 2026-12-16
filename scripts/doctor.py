"""Read-only installation check; no API calls and no credential inspection."""
import ctypes
import ctypes.util
import importlib
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    checks = []
    print('Logo Print Studio dependency check (no API requests)')
    print('Python:', sys.version.split()[0])
    for module in ['numpy', 'cv2', 'trimesh', 'shapely', 'PIL', 'scipy', 'cairosvg', 'openai']:
        try:
            loaded = importlib.import_module(module)
            version = getattr(loaded, '__version__', 'installed')
            print(module + ': OK ' + version)
            checks.append(True)
        except Exception:
            print(module + ': MISSING / cannot load (run pip install -r requirements.txt)')
            checks.append(False)
    try:
        path = os.getenv('POTRACE_LIBRARY') or ctypes.util.find_library('potrace') or ('potrace.dll' if os.name == 'nt' else 'libpotrace.so.0')
        lib = ctypes.CDLL(path)
        getattr(lib, 'potrace_trace')
        print('Potrace shared library: OK')
        checks.append(True)
    except Exception:
        print('Potrace shared library: MISSING (see README for Docker or platform installation)')
        checks.append(False)
    for filename in ['template.3mf', 'standard171.3mf', 'reference.3mf', 'assets/catalog.sqlite', 'index.html', 'static/app.js']:
        ok = (ROOT / filename).is_file()
        print(filename + (': OK' if ok else ': MISSING'))
        checks.append(ok)
    print('API Key is entered by each colleague in the website; it is not needed for this check.')
    return 0 if all(checks) else 1


if __name__ == '__main__':
    raise SystemExit(main())
