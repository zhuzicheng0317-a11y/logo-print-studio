"""Build one cross-platform delivery ZIP and static hosting assets."""
import argparse, shutil, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser()
p.add_argument('--zip',type=Path,required=True)
p.add_argument('--site',type=Path,required=True)
a=p.parse_args()
a.zip.parent.mkdir(parents=True,exist_ok=True)
excluded={'.git','.venv','__pycache__','.pytest_cache','results','installers'}
with zipfile.ZipFile(a.zip,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in sorted(ROOT.rglob('*')):
        rel=f.relative_to(ROOT)
        if not f.is_file() or any(part in excluded for part in rel.parts) or f.suffix=='.pyc' or f.name.startswith('.env') or f.name.endswith('.log'): continue
        z.write(f,'LogoPrintStudio/workstation/'+rel.as_posix())
    for f in sorted((ROOT/'installers').rglob('*')):
        if f.is_file(): z.write(f,'LogoPrintStudio/'+f.relative_to(ROOT/'installers').as_posix())
    assert z.testzip() is None
a.site.mkdir(parents=True,exist_ok=True)
for f in (ROOT/'website').iterdir():
    if f.is_file():shutil.copy2(f,a.site/f.name)
(a.site/'static').mkdir(exist_ok=True)
shutil.copy2(ROOT/'static/project-contract.mjs',a.site/'static/project-contract.mjs')
(a.site/'downloads').mkdir(exist_ok=True)
shutil.copy2(a.zip,a.site/'downloads/logo-print-studio-windows-mac.zip')
print(a.zip, a.zip.stat().st_size)
