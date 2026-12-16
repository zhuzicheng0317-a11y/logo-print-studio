"""Actual offline geometry/export checks. These never call a generation API."""
import copy
import base64
import io
import json
import sys
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np
from shapely.geometry import Polygon, box

from native import resize_filament_settings
from master_store import MasterStore
from route9 import freeze_geometry, generate_master, recognize_master
from regression import FROZEN_ASSETS, asset_hashes, inspect_sample, samples, synthetic_samples
from whitefill import restore


class ProductionProfileTests(unittest.TestCase):
    def test_binary_standard_parts_and_templates_are_unchanged(self):
        self.assertEqual(asset_hashes(), FROZEN_ASSETS)

    def test_actual_seven_colour_template_resizes_filament_and_variant_fields(self):
        with zipfile.ZipFile(ROOT / "template.3mf") as z:
            original = json.loads(z.read("Metadata/project_settings.config"))
        for count in (4, 5, 7, 8):
            with self.subTest(count=count):
                d = copy.deepcopy(original)
                resize_filament_settings(d, count)
                for key in ("filament_density", "filament_type", "filament_settings_id",
                            "cool_plate_temp", "hot_plate_temp", "textured_plate_temp"):
                    self.assertEqual(len(d[key]), count, key)
                    self.assertEqual(d[key][:3], original[key][:3], key)
                    self.assertEqual(d[key][3:], [original[key][3]] * (count - 3), key)
                for key in ("filament_flow_ratio", "filament_extruder_variant",
                            "nozzle_temperature", "nozzle_temperature_initial_layer"):
                    self.assertEqual(len(d[key]), count * 2, key)
                    self.assertEqual(d[key][:6], original[key][:6], key)
                    self.assertEqual(d[key][6:], original[key][6:8] * (count - 3), key)
                self.assertEqual(d["filament_self_index"],
                                 [str(i + 1) for i in range(count) for _ in range(2)])
                for key in ("nozzle_diameter", "printable_area", "printer_model"):
                    self.assertEqual(d[key], original[key], key)
                for key in original:
                    if key.startswith("filament_dev_"):
                        self.assertEqual(d[key], original[key], key)

    def test_distinct_standard_materials_are_not_overwritten_by_logo_material(self):
        # Values deliberately differ between material slots and variant rows.
        settings = {
            "filament_colour": list("ABCDEFG"),
            "filament_extruder_variant": ["standard", "flow"] * 7,
            "filament_density": ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7"],
            "nozzle_temperature": ["201", "211", "202", "212", "203", "213", "204", "214"],
            "hot_plate_temp": ["51", "52", "53", "54"],
            "extruder_offset": [[0, 0], [10, 0]],
        }
        resize_filament_settings(settings, 5)
        self.assertEqual(settings["filament_density"], ["1.1", "1.2", "1.3", "1.4", "1.4"])
        self.assertEqual(settings["nozzle_temperature"],
                         ["201", "211", "202", "212", "203", "213", "204", "214", "204", "214"])
        self.assertEqual(settings["hot_plate_temp"], ["51", "52", "53", "54", "54"])
        self.assertEqual(settings["extruder_offset"], [[0, 0], [10, 0]])


class WhiteFillTests(unittest.TestCase):
    def test_auto_fills_enclosed_counter_but_keeps_external_channel(self):
        rgb = np.full((100, 180, 3), (30, 60, 110), dtype=np.uint8)
        mask = np.zeros((100, 180), dtype=bool)
        mask[10:90, 10:70] = True
        mask[25:75, 25:55] = False
        # U-shaped open region. Its central channel reaches the exterior.
        mask[10:90, 100:115] = True
        mask[10:90, 150:165] = True
        mask[75:90, 100:165] = True
        original = mask.copy()
        alpha = mask.astype(np.uint8) * 255
        filled = restore(rgb, mask, alpha, "auto")
        self.assertTrue(filled[50, 40])
        self.assertFalse(filled[40, 130])
        np.testing.assert_array_equal(rgb[50, 40], [242, 242, 232])
        np.testing.assert_array_equal(restore(rgb.copy(), original.copy(), alpha, "off"), original)


class ActualEngineRegressionTests(unittest.TestCase):
    def test_two_historical_and_four_generic_cases_export_valid_models(self):
        for name, im, colours, kind in samples():
            with self.subTest(name=name, kind=kind):
                result = inspect_sample(name, im, colours)
                self.assertEqual(result["status"], "passed")
                self.assertEqual(max(result["preview_size_px"]), 2048)
                self.assertLessEqual(result["coverage_error_mm2"], 1e-7)
                self.assertLessEqual(result["region_overlap_mm2"], 1e-7)
                for surface in result["surface_checks"]:
                    self.assertLessEqual(surface["mesh_master_difference_mm2"], 1e-7)
                    self.assertLessEqual(surface["mesh_serialized_svg_difference_mm2"], 1e-7)
                    self.assertLessEqual(surface["mesh_serialized_svg_hausdorff_mm"], 1e-8)
                self.assertTrue(result["model"]["zip_crc_passed"])
                self.assertEqual(result["model"]["embedded_master_sha256"], result["master_sha256"])


class MasterConsistencyTests(unittest.TestCase):
    def test_repeated_layer_changes_reuse_surface_without_mutating_master(self):
        _, im, colours = next(item for item in synthetic_samples() if item[0] == "border_contact")
        encoded = io.BytesIO()
        im.save(encoded, format="PNG")
        store = MasterStore()
        recognized = recognize_master({
            "image": "data:image/png;base64," + base64.b64encode(encoded.getvalue()).decode(),
            "design_approved": True, "colors": colours,
        }, "test-owner", store)
        master = store.get(recognized["master_id"], "test-owner")
        before = {i: mesh.vertices.copy() for i, mesh in master.surfaces.items()}
        # Recognition and contour extrusion must not run again when changing Z.
        with patch("route9.resolve", side_effect=AssertionError("Export reran recognition")), \
             patch("engine171.extrude", side_effect=AssertionError("Export reran surface extrusion")):
            for layers in (3, 8, 3):
                result = generate_master({"master_id": recognized["master_id"], "layers": layers},
                                         "test-owner", store)
                self.assertEqual(result["master_sha256"], recognized["master_sha256"])
                for part in result["meshes"]:
                    if part["name"].startswith("Logo color "):
                        i = int(part["name"].rsplit(" ", 1)[1])
                        vertices = np.asarray(part["vertices"])
                        np.testing.assert_array_equal(vertices[:, :2], before[i][:, :2])
                        self.assertAlmostEqual(vertices[:, 2].min(), 3.6)
                        self.assertAlmostEqual(vertices[:, 2].max(), 3.6 + layers * .1)
                for i, mesh in master.surfaces.items():
                    np.testing.assert_array_equal(mesh.vertices, before[i])


class TopologyRepairTests(unittest.TestCase):
    def test_tiny_point_contact_is_resolved_without_overlap_or_gap(self):
        support = box(0, 0, 10, 10)
        # GEOS permits this interior ring touching its exterior at one point,
        # but a direct extrusion has four faces on the same vertical edge.
        tiny = Polygon([(0, 5), (.02, 4.99), (.02, 5.01)])
        geometry = (support, {0: support.difference(tiny), 1: tiny},
                    [np.array([220, 20, 20]), np.array([240, 200, 0])], [])
        frozen, surfaces, report = freeze_geometry(geometry)
        self.assertLessEqual(support.symmetric_difference(frozen[0]).area, 1e-7)
        self.assertLessEqual(sum(region.area for region in frozen[1].values()) - frozen[0].area, 1e-7)
        self.assertTrue(all(mesh.is_volume and mesh.is_watertight for mesh in surfaces.values()))

    def test_large_point_contact_is_not_silently_filled(self):
        support = box(0, 0, 10, 10)
        intentional = Polygon([(0, 5), (2, 4), (2, 6)])
        geometry = (support, {0: support.difference(intentional), 1: intentional},
                    [np.array([220, 20, 20]), np.array([240, 200, 0])], [])
        with self.assertRaises(ValueError):
            freeze_geometry(geometry)


if __name__ == "__main__":
    unittest.main()
