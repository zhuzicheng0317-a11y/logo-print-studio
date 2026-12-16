"""Server-side Blender interface: only the bundled trusted script is executable."""
import json, os, shutil, subprocess, tempfile
from pathlib import Path
from threading import BoundedSemaphore
ROOT=Path(__file__).resolve().parent
SLOTS=BoundedSemaphore(1)
def blender_available():
    return bool(shutil.which(os.getenv("BLENDER_BINARY","blender")))
def build_and_validate(meshes):
    binary=shutil.which(os.getenv("BLENDER_BINARY","blender"))
    if not binary:
        raise ValueError("服务器未配置 Blender，未导出 3MF。")
    if not SLOTS.acquire(blocking=False):
        raise ValueError("Blender 正在处理其他任务，请稍后重试。")
    try:
        data=[dict(name=n,color=c,vertices=m.vertices.tolist(),faces=m.faces.tolist()) for n,c,m in meshes]
        with tempfile.TemporaryDirectory(prefix="logo-blender-") as work:
            src=Path(work)/"geometry.json"; out=Path(work)/"result.json"
            src.write_text(json.dumps(data,separators=(",",":")),encoding="utf-8")
            try:
                p=subprocess.run([binary,"--background","--factory-startup","--disable-autoexec","--python-exit-code","2","--python",str(ROOT/"blender_build.py"),"--",str(src),str(out)],cwd=work,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=120)
            except subprocess.TimeoutExpired:
                raise ValueError("Blender 建模超时，请简化图形后重试。") from None
            if p.returncode!=0 or not out.is_file():
                raise ValueError("Blender 网格检查失败，未导出未经确认的 3MF。")
            result=json.loads(out.read_text(encoding="utf-8"))
            if result.get("mesh_count")!=len(meshes) or not result.get("all_manifold"):
                raise ValueError("Blender 返回的部件不完整，未导出。")
            return result
    finally:
        SLOTS.release()
