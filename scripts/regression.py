"""Offline regression of the preserved vector/3MF engine; no API calls.

Run: python scripts/regression.py --output results/regression
The two historical fixtures are approved flat images, not new AI generations.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import re
import sys
import time
import traceback
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import shapely
import trimesh
from PIL import Image, ImageDraw
from shapely.geometry import Polygon

from native import FILAMENT_VALUE_KEYS, FILAMENT_VARIANT_KEYS
from master_store import MasterStore
from route9 import generate_master, recognize_master

FROZEN_ASSETS = {
    "standard171.3mf": "3b0eb731e6df5cdca771c7d502d0dd3b4ab79f8559384d741abb00c1fbb319e9",
    "template.3mf": "bca40bb4cc3102fff2f50f0cc9a4357547f3417625e593d6448bfdcf4186c635",
    "reference.3mf": "71e06328c239852cbce0ffd19dbd48bca5853ec7953dc393c182506c127b2369",
    "standard.stl": "b4f4228695ff325e07f0d8fbb2a2881df822442ec771961e7dbd7619520f1447",
    "stem156.stl": "060062507cb9c4397bd47c1b2f5fb2a1636adb93dabb2da73ad5d2d77be1e00e",
}
NS = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"


def asset_hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in FROZEN_ASSETS}


def synthetic_samples():
    disk = Image.new("RGBA", (320, 320))
    d = ImageDraw.Draw(disk)
    for start, colour in [(0, "#E33937"), (90, "#EFBC32"),
                          (180, "#2D9E73"), (270, "#FFFFFF")]:
        d.pieslice((16, 16, 304, 304), start, start + 90, fill=colour)
    yield "shared_colour_circle", disk, 3

    holes = Image.new("RGBA", (512, 256))
    d = ImageDraw.Draw(holes)
    d.ellipse((20, 20, 220, 220), fill="#254B92")
    d.ellipse((65, 65, 175, 175), fill=(0, 0, 0, 0))
    d.rectangle((290, 20, 330, 220), fill="#254B92")
    d.rectangle((430, 20, 470, 220), fill="#254B92")
    d.rectangle((290, 180, 470, 220), fill="#254B92")
    yield "closed_and_open_space", holes, 1

    edge = Image.new("RGBA", (512, 384))
    ImageDraw.Draw(edge).polygon(
        [(0, 0), (400, 0), (511, 250), (280, 383), (0, 383)], fill="#252525")
    yield "border_contact", edge, 1

    strokes = Image.new("RGBA", (512, 220))
    d = ImageDraw.Draw(strokes)
    # Generic letter-like bars and counters, unrelated to any brand.
    d.rectangle((20, 20, 140, 200), fill="#252525")
    d.rectangle((30, 30, 130, 190), fill=(0, 0, 0, 0))
    d.rectangle((175, 20, 185, 200), fill="#252525")
    d.rectangle((175, 190, 280, 200), fill="#252525")
    d.line([(320, 200), (320, 20), (385, 110), (450, 20), (450, 200)],
           fill="#252525", width=10, joint="curve")
    yield "letter_like_strokes", strokes, 1


def samples():
    for name, filename in [("heart", "heart_flat.png"), ("green_chat", "green_flat.png")]:
        with Image.open(ROOT / "tests" / "fixtures" / filename) as im:
            yield name, im.convert("RGBA"), 1, "historical_approved_flat"
    for name, im, colours in synthetic_samples():
        yield name, im, colours, "synthetic_generic_geometry"


def top_footprint(mesh):
    triangles = mesh.triangles
    top = np.all(np.isclose(triangles[:, :, 2], mesh.bounds[1, 2], atol=1e-8), axis=1)
    return shapely.union_all([Polygon(t[:, :2]) for t in triangles[top]]).buffer(0)


def parse_svg_regions(master):
    """Read serialized M/L paths independently, including even-odd counters."""
    document = ET.fromstring(master)
    out = []
    number = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
    for path in document.findall("{http://www.w3.org/2000/svg}path"):
        geometry = Polygon()
        commands = path.attrib["d"]
        assert not re.search(r"[A-KN-Ya-kn-y]", re.sub(number, "", commands)), "Unexpected SVG path command"
        for ring in re.findall(r"M(.*?)Z", commands):
            values = [float(value) for value in re.findall(number, ring)]
            assert len(values) >= 6 and len(values) % 2 == 0, "Invalid SVG ring"
            geometry = geometry.symmetric_difference(Polygon(list(zip(values[::2], [-v for v in values[1::2]]))))
        out.append(geometry)
    return out


def inspect_3mf(data, source_meshes, master_digest):
    """Read actual exported XML, independent of the writer's internal objects."""
    expected = {name: m for name, _, m in source_meshes}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None, "3MF ZIP CRC failure"
        for member in ("[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"):
            ET.fromstring(z.read(member))
        settings = json.loads(z.read("Metadata/project_settings.config"))
        provenance = json.loads(z.read("Metadata/logo_print_studio.json"))
        assert provenance["master_sha256"] == master_digest, "3MF master hash differs from preview"
        assert provenance["surface_layers"] == 6
        assert abs(provenance["surface_thickness_mm"] - .6) < 1e-12
        cfg = ET.fromstring(z.read("Metadata/model_settings.config"))
        names = {part.attrib["id"]: next(m.attrib["value"] for m in part.findall("metadata")
                 if m.attrib.get("key") == "name") for part in cfg.iter("part")}
        roundtrip = []
        for filename in z.namelist():
            if not filename.startswith("3D/Objects/") or not filename.endswith(".model"):
                continue
            model = ET.fromstring(z.read(filename))
            for obj in model.iter(NS + "object"):
                mesh = obj.find(NS + "mesh")
                if mesh is None:
                    continue
                vertices = np.asarray([[float(v.attrib[a]) for a in "xyz"]
                                       for v in mesh.iter(NS + "vertex")])
                faces = np.asarray([[int(f.attrib[a]) for a in ("v1", "v2", "v3")]
                                    for f in mesh.iter(NS + "triangle")])
                m = trimesh.Trimesh(vertices, faces, process=False)
                name = names[obj.attrib["id"]]
                assert m.is_watertight and m.is_volume and m.volume > 0, name
                original = expected[name]
                np.testing.assert_array_equal(faces, original.faces)
                # Export may translate a group, but must not change its geometry.
                np.testing.assert_allclose(vertices - vertices[0],
                                           original.vertices - original.vertices[0], atol=1e-8)
                roundtrip.append({"name": name, "triangles": len(faces),
                                  "volume_mm3": round(float(m.volume), 8),
                                  "watertight": bool(m.is_watertight)})
        assert set(names.values()) == set(expected), "Missing exported components"
        assert len(roundtrip) == len(expected)
        plates = cfg.findall("plate")
        assert len(plates) == 2
        sequences = [next(v.attrib["value"] for v in p.findall("metadata")
                          if v.attrib.get("key") == "print_sequence") for p in plates]
        assert sequences == ["by object", "by layer"]
        assert all(settings[k] == "0.2" for k in settings if k.endswith("line_width"))
        assert settings["layer_height"] == "0.1"
        assert settings["nozzle_diameter"] == ["0.2"]
        assert settings["wall_generator"] == "arachne"
        count = len(settings["filament_colour"])
        assert len(settings["filament_diameter"]) == count
        rows = len(settings["filament_extruder_variant"])
        for key in FILAMENT_VARIANT_KEYS:
            if isinstance(settings.get(key), list):
                assert len(settings[key]) == rows, key
        for key in FILAMENT_VALUE_KEYS:
            if isinstance(settings.get(key), list):
                assert len(settings[key]) == count, key
        assert settings["filament_self_index"] == [str(i + 1)
                for i in range(count) for _ in range(rows // count)]
        assert len(settings["flush_volumes_matrix"]) == count * count
        assert len(settings["flush_volumes_vector"]) == 2 * count
        assert max(int(meta.attrib["value"]) for part in cfg.iter("part")
                   for meta in part.findall("metadata")
                   if meta.attrib.get("key") == "extruder") <= count
        return {"zip_crc_passed": True, "parts": roundtrip, "plate_sequences": sequences,
                "embedded_master_sha256": provenance["master_sha256"],
                "filament_slots": count, "filament_variant_rows": rows,
                "printer_model_in_preserved_template": settings["printer_model"],
                "nozzle_mm": settings["nozzle_diameter"], "line_width_mm": settings["line_width"],
                "layer_height_mm": settings["layer_height"],
                "drying_device_vectors": "preserved; legacy per-filament grouping not verified"}


def inspect_sample(name, im, colours, output=None):
    started = time.monotonic()
    store = MasterStore()
    owner = "offline-regression"
    image_bytes = io.BytesIO()
    im.save(image_bytes, format="PNG")
    recognized = recognize_master({
        "image": "data:image/png;base64," + base64.b64encode(image_bytes.getvalue()).decode(),
        "width": 30.83, "colors": colours, "remove": True,
        "fill_white": "auto", "design_approved": True,
    }, owner, store)
    frozen = store.get(recognized["master_id"], owner)
    g, regions, palette, widths = frozen.geometry
    assert not g.is_empty and g.is_valid, "Frozen silhouette must be valid and nonempty"
    assert all(q.is_valid for q in regions.values()), "Frozen regions must be valid"
    region_union = shapely.union_all(list(regions.values()))
    coverage = float(g.symmetric_difference(region_union).area)
    overlap = max(0.0, float(sum(q.area for q in regions.values()) - region_union.area))
    assert coverage <= 1e-7, f"Coverage gap: {coverage:.12g} mm2"
    assert overlap <= 1e-7, f"Region overlap: {overlap:.12g} mm2"
    generated = generate_master({"master_id": recognized["master_id"], "layers": 6}, owner, store)
    assert generated["master_sha256"] == recognized["master_sha256"], "Master changed on export"
    assert generated["svg"] == recognized["svg"], "SVG changed on export"
    meshes = [(part["name"], part["color"], trimesh.Trimesh(part["vertices"], part["faces"], process=False))
              for part in generated["meshes"]]
    assert all(m.is_volume and m.is_watertight and m.volume > 0 for _, _, m in meshes), "Non-volume mesh"
    surface_checks = []
    serialized_regions = dict(zip(regions, parse_svg_regions(recognized["svg"])))
    assert len(serialized_regions) == len(regions), "SVG region count differs from master"
    for mesh_name, _, mesh in meshes:
        if mesh_name.startswith("Logo color "):
            i = int(mesh_name.rsplit(" ", 1)[1])
            np.testing.assert_array_equal(mesh.vertices[:, :2], frozen.surfaces[i].vertices[:, :2],
                                          err_msg="Export changed frozen X/Y coordinates")
            np.testing.assert_array_equal(mesh.faces, frozen.surfaces[i].faces,
                                          err_msg="Export retriangulated frozen surface")
            footprint = top_footprint(mesh)
            surface_checks.append({"region": i,
                "mesh_master_difference_mm2": float(footprint.symmetric_difference(regions[i]).area),
                "mesh_master_hausdorff_mm": float(footprint.hausdorff_distance(regions[i])),
                "mesh_serialized_svg_difference_mm2": float(footprint.symmetric_difference(serialized_regions[i]).area),
                "mesh_serialized_svg_hausdorff_mm": float(footprint.hausdorff_distance(serialized_regions[i]))})
    for check in surface_checks:
        assert check["mesh_master_difference_mm2"] <= 1e-7, f"Frozen mesh/master mismatch: {check}"
        assert check["mesh_serialized_svg_difference_mm2"] <= 1e-7, f"Serialized SVG mismatch: {check}"
        assert check["mesh_master_hausdorff_mm"] <= 1e-8, f"Frozen boundary mismatch: {check}"
        assert check["mesh_serialized_svg_hausdorff_mm"] <= 1e-8, f"Serialized SVG boundary mismatch: {check}"
    master = recognized["svg"]
    assert hashlib.sha256(master.encode()).hexdigest() == recognized["master_sha256"]
    preview = Image.open(io.BytesIO(base64.b64decode(recognized["preview"].split(",", 1)[1])))
    assert max(preview.size) == 2048, "Preview long edge is not 2048 pixels"
    model_data = base64.b64decode(generated["file"])
    model_check = inspect_3mf(model_data, meshes, recognized["master_sha256"])
    if output is not None:
        output = Path(output)
        output.mkdir(parents=True, exist_ok=True)
        preview.save(output / f"{name}-preview.png")
        (output / f"{name}.svg").write_text(master, encoding="utf-8")
        (output / f"{name}.3mf").write_bytes(model_data)
    return {"sample": name, "status": "passed", "input_size_px": list(im.size),
            "preview_size_px": list(preview.size), "silhouette_area_mm2": round(float(g.area), 8),
            "coverage_error_mm2": coverage, "region_overlap_mm2": overlap,
            "master_sha256": recognized["master_sha256"],
            "surface_checks": surface_checks, "engine_report": generated["report"],
            "model": model_check, "seconds": round(time.monotonic() - started, 3)}


def markdown_report(report):
    lines = [
        "# Logo Print Studio 本地几何回归检测报告", "",
        f"执行时间：{report['generated_at']}（Asia/Shanghai）", "",
        f"本轮结果：**{report['passed']} / {len(report['cases'])} 通过**。",
        "本轮输入为 2 张上一版已确认的平面设计和 4 个程序构造的通用几何样本。",
        "没有调用真实 GPT Image API，没有执行切片器或实物打印；不代表全部历史 13 张原图回归。", "",
        "## 实际运行结果", "",
        "| 样本 | 结果 | 预览像素 | 表层色块 | 3MF 零件 | 运行秒数 |",
        "| --- | --- | --- | ---: | ---: | ---: |",
    ]
    for case in report["cases"]:
        if case["status"] == "passed":
            dimensions = " × ".join(str(n) for n in case["preview_size_px"])
            lines.append(f"| {case['sample']} | 通过 | {dimensions} | {len(case['surface_checks'])} | "
                         f"{len(case['model']['parts'])} | {case['seconds']} |")
        else:
            lines.append(f"| {case['sample']} | 失败 | — | — | — | — |")
    lines += ["", "## 共享边界修复记录", "",
              "只有与外环在 Point/MultiPoint 处接触、面积不超过 `min(0.02 mm², 宿主色块面积 × 0.005)` 的微孔可以自动修复。",
              "修复将微孔归入宿主色块，并从邻色精确扣除同一区域，再重建共享分区；较大点接触孔和主体真实孔洞均阻止导出。",
              "最终重叠和覆盖误差仍使用 1e-7 mm² 门限，未通过放宽门限跳过问题。", ""]
    found_repairs = False
    for case in report["cases"]:
        for repair in case.get("engine_report", {}).get("point_contact_repairs", []):
            found_repairs = True
            sources = ", ".join(str(item["from_region"]) for item in repair["transfers"]) or "无"
            lines.append(f"- `{case['sample']}`：从色块 {sources} 转入色块 {repair['to_region']}，"
                         f"面积 **{repair['area_mm2']:.12g} mm²**。")
    if not found_repairs:
        lines.append("本轮通过样本未触发点接触微孔修复。")
    lines += ["", "## 检测依据", "",
              "- 通过真实 `recognize_master → generate_master` 路径运行；使用本地 Potrace 和历史建模代码。",
              "- 预览长边为 2048 像素；SVG 能独立解析，SVG 哈希写入 3MF 的 `Metadata/logo_print_studio.json`。",
              "- 导出表层的 X/Y 顶点和三角形索引与缓存母版逐项相等；生成过程只改变 Z。",
              "- 独立解析 SVG 后再与网格顶面投影比较，面积误差门限 1e-7 mm²，边界 Hausdorff 距离门限 1e-8 mm。",
              "- 所有导出网格必须水密、正体积；重新读取 3MF XML 后逐个核验零件、三角形和相对顶点坐标。",
              "- 核验 3MF ZIP CRC、两盘顺序、耗材色槽数、温度/风扇参数行数和换色矩阵。",
              "- 封闭孔洞自动填白，外界连通的开放区域保持开放，由独立单元测试检查。", "",
              "上述数值是矢量母版与网格之间的一致性门限，不是声称识别相对原始品牌设计具有该精度。",
              "历史 Potrace 曲线离散容差为 0.008 mm；原始分辨率和已确认设计本身也会影响最终轮廓。", "",
              "## 保留的生产配置", "",
              "原模板中记录设备为 `Bambu Lab P2S`，喷嘴及线宽为 0.2 mm，层高为 0.1 mm；",
              "Logo 使用 Arachne，标准件保留既有设置。以上描述模板内容，没有假定用户当前设备型号。", "",
              "耗材数组按前三个标准件槽和第四个 Logo 模板槽扩展；喷头温度等按耗材变体行扩展。",
              "旧模板的 8 个 `filament_dev_*` 干燥设置字段缺少分组计数元数据，保留原值，未宣称已验证这些设备分组。", "",
              "参数分类依据 Bambu Studio 官方源码：",
              "[Preset.cpp](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/Preset.cpp)、",
              "[PrintConfig.cpp](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PrintConfig.cpp)、",
              "[PresetBundle.cpp](https://github.com/bambulab/BambuStudio/blob/master/src/libslic3r/PresetBundle.cpp)。", "",
              "## 冻结资产 SHA-256", "", "| 文件 | SHA-256 |", "| --- | --- |"]
    lines += [f"| {filename} | `{digest}` |" for filename, digest in report["asset_sha256"].items()]
    lines += ["", f"执行前后资产保持一致：**{report['production_assets_unchanged']}**。", ""]
    for case in report["cases"]:
        if case["status"] == "failed":
            lines += [f"## 失败项：{case['sample']}", "", "```text", case["error"], "```", "",
                      "完整调用位置记录在同目录 geometry-regression.json。", ""]
    return "\n".join(lines)


def run(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    before = asset_hashes()
    assert before == FROZEN_ASSETS, "A frozen production asset has changed"
    report = {"generated_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
              "scope": "2 historical approved flat images + 4 synthetic generic cases; offline engine regression",
              "live_image_api_called": False, "slicer_executed": False, "physical_print_executed": False,
              "asset_sha256": before, "cases": []}
    for name, im, colours, kind in samples():
        try:
            result = inspect_sample(name, im, colours, output)
        except Exception as exc:
            result = {"sample": name, "status": "failed", "error": f"{type(exc).__name__}: {exc}",
                      "traceback": traceback.format_exc()}
        result["fixture_kind"] = kind
        report["cases"].append(result)
        print(name + ": " + result["status"], flush=True)
    report["production_assets_unchanged"] = asset_hashes() == before
    report["passed"] = sum(x["status"] == "passed" for x in report["cases"])
    report["failed"] = len(report["cases"]) - report["passed"]
    (output / "geometry-regression.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "geometry-regression.md").write_text(markdown_report(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "regression")
    args = parser.parse_args()
    summary = run(args.output)
    print(f"Passed {summary['passed']}/{len(summary['cases'])}; API calls: 0")
    raise SystemExit(1 if summary["failed"] or not summary["production_assets_unchanged"] else 0)
