"""Legacy recognition routes with an immutable, session-scoped vector master."""
import base64
import hashlib
import io
import math
import threading
import zipfile
import json

import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.ops import unary_union, polygonize

from assets9 import match, geometry
from flatten import flatten
from engine171 import prepare, build_geometry
from run171 import standard
from native import export
from unified import svg
from run import render
from master_store import Master, MasterStore

ENGINE_LOCK = threading.RLock()  # OpenCV's legacy RNG is process-global.
DEFAULT_STORE = MasterStore()
from image_input import decode_image


def settings(d):
    try:
        width = float(d.get("width", 30.83))
        colors = int(d.get("colors", 3))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("尺寸或颜色数无效。") from None
    if not math.isfinite(width) or not 15 <= width <= 80:
        raise ValueError("最大边长应为 15–80 mm。")
    if colors not in (1, 2, 3):
        raise ValueError("主体颜色数应为 1–3（白色另计）。")
    fill_white = d.get("fill_white", "auto")
    if fill_white not in ("auto", "force", "off"):
        raise ValueError("白色填充模式无效。")
    if not isinstance(d.get("remove", True), bool) or not isinstance(d.get("design_approved", False), bool):
        raise ValueError("识别选项无效。")
    return width, colors, fill_white


def resolve(d):
    width, colors, fill_white = settings(d)
    im = decode_image(d.get("image"))
    approved = d.get("design_approved", False)
    hits = [] if approved else match(im)
    hit = next((h for h in hits if h["exact"] and
                (h["accepted"] or d.get("asset_id") == h["id"])), None)
    if approved:
        geo = prepare(im, width, colors, d.get("remove", True), fill_white)
        route = "已确认平面设计 → Heritage / Potrace"
    elif hit:
        geo = geometry(hit["svg"], width)
        route = "本地历史资产：" + hit["id"]
    else:
        im, _ = flatten(im)
        geo = prepare(im, width, colors, d.get("remove", True), fill_white)
        route = "历史 Flat V7 / V6 本地识别"
    return geo, {
        "selected": route,
        "candidates": [{k: v for k, v in h.items() if k != "svg"} for h in hits[:5]],
        "fill_white": fill_white,
        "input_resolution": list(im.size),
        "design_approved": approved,
    }


def _partition(support, regions):
    """Node a complete, single-owner planar subdivision in double precision."""
    linework = unary_union([support.boundary, *[q.boundary for q in regions.values()]])
    owned = {i: [] for i in regions}
    for face in polygonize(linework):
        point = face.representative_point()
        if not support.covers(point):
            continue
        candidates = [i for i, q in regions.items() if q.covers(point)]
        owner = min(candidates) if candidates else min(
            regions, key=lambda j: (regions[j].distance(point), j))
        owned[owner].append(face)
    return {i: unary_union(faces) for i, faces in owned.items() if faces}


def _repair_point_contacts(support, regions):
    """Resolve microscopic tangent holes as one shared colour-boundary edit.

    A hole touching its exterior at one point is valid in GEOS, but extrudes
    into a non-manifold vertical edge. Only sub-print-scale holes qualify;
    larger intentional geometry must be revised, never silently rounded off.
    """
    operations = []
    for i in list(regions):
        for part in shapely.get_parts(regions[i]):
            if part.geom_type != "Polygon":
                continue
            exterior = Polygon(part.exterior).boundary
            for ring in part.interiors:
                hole = Polygon(ring)
                contact = exterior.intersection(hole.boundary)
                if contact.is_empty:
                    continue
                if (contact.geom_type not in {"Point", "MultiPoint"}
                        or hole.area > min(.02, part.area * .005)):
                    raise ValueError("色块存在较大的点接触孔洞，已阻止导出以保护原始形状。请修改设计或分色。")
                # A true hole in the complete support is never filled here.
                if hole.difference(support).area > 1e-9:
                    raise ValueError("主体真实孔洞与外轮廓点接触，请修改设计后再导出。")
                moved = []
                for j in list(regions):
                    if j == i:
                        continue
                    area = regions[j].intersection(hole).area
                    if area > 1e-12:
                        moved.append({"from_region": int(j), "area_mm2": round(area, 12)})
                    regions[j] = regions[j].difference(hole)
                regions[i] = regions[i].union(hole)
                operations.append({"to_region": int(i), "area_mm2": round(hole.area, 12),
                                   "reason": "microscopic_point_contact", "transfers": moved})
    regions = {i: q for i, q in regions.items() if not q.is_empty}
    return _partition(support, regions), operations


def freeze_geometry(geo):
    """Freeze one shared planar partition and its real extrusion footprint.

    Preview is constructed from these same meshes' top faces. Export changes
    only their Z scale/translation, never X/Y, segmentation or contour fitting.
    """
    from app import _extrude
    g, regions, colors, widths = geo
    if g.is_empty or not g.is_valid or not math.isfinite(g.area):
        raise ValueError("未得到有效主体轮廓。")
    # All boundaries are noded together in double precision. Assign each planar
    # face to exactly one colour before triangulation. This removes the tiny
    # overlaps that separate fixed-grid boolean operations can introduce.
    support = shapely.set_precision(g, 0)
    source_regions = {i: shapely.set_precision(q, 0) for i, q in regions.items() if not q.is_empty}
    if not source_regions:
        raise ValueError("没有可打印的色块。")
    regions = _partition(support, source_regions)
    regions, repairs = _repair_point_contacts(support, regions)
    topology_change = sum(source_regions[i].symmetric_difference(regions.get(i, Polygon())).area
                          for i in source_regions)
    if topology_change > min(.08, support.area * .005 + 1e-7):
        raise ValueError("共享边界修复幅度过大，已阻止导出。")
    surfaces, final_regions, changes = {}, {}, []
    for i, region in regions.items():
        if region.is_empty or region.area < 1e-8:
            continue
        try:
            mesh = _extrude(region, 0, 1, precision=None)
            if mesh is None or not mesh.is_volume:
                raise ValueError("精确轮廓不能成体")
        except ValueError:
            # Independent snapping/rounding here would break the shared master.
            # Legacy extrusion remains available in the legacy engine only.
            raise ValueError("共享边界无法生成水密色块，已阻止导出。请检查设计或调整分色。") from None
        if not mesh.is_volume:
            raise ValueError("色块网格未通过水密检查。")
        top = mesh.triangles[np.all(np.isclose(mesh.triangles[:, :, 2], 1, atol=1e-9), axis=1)]
        footprint = unary_union([Polygon(t[:, :2]) for t in top]).buffer(0)
        delta = region.symmetric_difference(footprint).area
        if delta > min(.02001, region.area * .005 + 1e-7):
            raise ValueError("轮廓修复幅度过大，已阻止生成不一致的预览。")
        changes.append({"region": int(i), "area_mm2": round(
            source_regions[i].symmetric_difference(footprint).area, 12)})
        surfaces[i], final_regions[i] = mesh, footprint
    if not final_regions:
        raise ValueError("没有可打印的色块。")
    final_g = unary_union(list(final_regions.values()))
    overlap = max(0., sum(q.area for q in final_regions.values()) - final_g.area)
    coverage_error = support.symmetric_difference(final_g).area
    if overlap > 1e-7 or coverage_error > 1e-7:
        raise ValueError("共享色块出现重叠或缝隙，已阻止导出。")
    info = {
        "master_adjustment_mm2": round(support.symmetric_difference(final_g).area, 12),
        "shared_topology_adjustment_mm2": round(topology_change, 12),
        "repaired_regions": [c for c in changes if c["area_mm2"] > 1e-7],
        "point_contact_repairs": repairs,
        "shared_overlap_mm2": round(overlap, 9),
        "coverage_error_mm2": round(coverage_error, 12),
        "geometry_source": "frozen_surface_meshes",
        "contour_tolerance_mm": .008,
        "preview_long_edge_px": 2048,
        "widths": widths,
    }
    return (final_g, final_regions, colors, widths), surfaces, info


def recognize_master(d, owner, store=DEFAULT_STORE):
    with ENGINE_LOCK:
        geo, report = resolve(d)
        geo, surfaces, extra = freeze_geometry(geo)
        report.update(extra)
        g, regions, colors, _ = geo
        master_svg = svg(g, regions, colors, full_precision=True)
        digest = hashlib.sha256(master_svg.encode()).hexdigest()
        x, y, X, Y = g.bounds
        scale = 2048 / max(X - x, Y - y)
        buf = io.BytesIO()
        render(master_svg, max(1, round((X-x)*scale)), max(1, round((Y-y)*scale))).save(buf, format="PNG")
        output = {
            "preview": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            "svg": master_svg, "report": report, "master_sha256": digest,
            "width": float(d.get("width", 30.83)), "height": Y-y,
        }
        master = Master(owner, geo, surfaces, output, output["width"])
        master_id = store.put(master)
        return {**output, "master_id": master_id}


def generate_master(d, owner, store=DEFAULT_STORE, mesh_inspector=None):
    if set(d) - {"master_id", "layers"}:
        raise ValueError("导出仅接受已预览的 master_id 和层数；修改图像或分色参数后请重新识别。")
    master_id = d.get("master_id")
    if not isinstance(master_id, str) or not master_id:
        raise ValueError("请先进行二维识别，再生成 3MF。")
    try:
        layers = int(d.get("layers", 6))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("表层层数应为 3–8。") from None
    if layers not in range(3, 9):
        raise ValueError("表层层数应为 3–8。")
    master = store.get(master_id, owner)
    from parametric_route import is_parametric
    if is_parametric(master):
        from parametric_route import generate
        return generate(master, master_id, layers, mesh_inspector)
    with ENGINE_LOCK:
        meshes, report, *_ = build_geometry(*master.geometry, width=master.width,
                                             thickness=layers * .1, surface_meshes=master.surfaces)
        meshes += list(standard())
        if not all(m.is_volume for _, _, m in meshes):
            raise ValueError("模型未通过水密和正体积检查。")
        blender_report = mesh_inspector(meshes) if mesh_inspector else None
        preview = [dict(name=name, color=color, vertices=m.vertices.tolist(), faces=m.faces.tolist())
                   for name, color, m in meshes]
        model = io.BytesIO(export(preview))
        with zipfile.ZipFile(model, "a", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("Metadata/logo_print_studio.json", json.dumps({
                "version": "10.1-byok", "master_sha256": master.output["master_sha256"],
                "width_mm": master.width, "surface_layers": layers,
                "surface_thickness_mm": layers * .1,
                "xy_geometry": "identical to the preview master; only Z is transformed",
                "blender": blender_report,
            }, ensure_ascii=False))
        report = {**master.output["report"], **report, "mesh_count": len(meshes),
                  "all_meshes_watertight": True, "all_meshes_positive_volume": True,
                  "master_sha256": master.output["master_sha256"]}
        if blender_report is not None:
            report["blender"] = blender_report
        return {**master.output, "master_id": master_id, "report": report,
                "file": base64.b64encode(model.getvalue()).decode(), "meshes": preview,
                "colors": report["colors"]}


def response(d, model=False):
    """Compatibility for existing local Python test scripts (not HTTP exports)."""
    if model and "master_id" in d:
        return generate_master(d, "local-script")
    recognized = recognize_master(d, "local-script")
    if model:
        return generate_master({"master_id": recognized["master_id"], "layers": d.get("layers", 6)}, "local-script")
    return recognized

