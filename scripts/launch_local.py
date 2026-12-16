"""Platform bootstrap for native library loading, local-only server."""
import ctypes.util
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_DLL_HANDLES = []
if os.name == 'nt':
    dll_dir = Path(os.environ.get('LOGO_NATIVE_BIN', r'C:\msys64\ucrt64\bin'))
    if not dll_dir.is_dir():
        sys.exit('MSYS2 UCRT64 libraries missing. See Windows/README.txt.')
    _DLL_HANDLES.append(os.add_dll_directory(str(dll_dir)))
    os.environ['PATH'] = str(dll_dir) + os.pathsep + os.environ.get('PATH', '')
    for filename in ('libpotrace-0.dll', 'libpotrace.dll', 'potrace.dll'):
        candidate = dll_dir / filename
        if candidate.is_file():
            os.environ['POTRACE_LIBRARY'] = str(candidate)
            break
    else:
        sys.exit('Potrace DLL missing. Install the MSYS2 UCRT64 Potrace package.')
    # CairoSVG uses cffi dlopen; preload the native Cairo library using an
    # absolute name so its dependencies resolve through the added directory.
    import ctypes
    _CAIRO = ctypes.CDLL(str(dll_dir / 'libcairo-2.dll'))
from scripts.doctor import main as check
if check():
    sys.exit('Dependency check failed. See platform installation guide.')
from studio_server import main
main()
