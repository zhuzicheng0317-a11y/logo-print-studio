"""End-to-end local HTTP tests. All image-provider responses are simulated."""
import base64
import contextlib
import hashlib
import http.client
import io
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
import uuid
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw
from studio_server import create_server


def sample_image():
    im = Image.new("RGBA", (180, 160))
    draw = ImageDraw.Draw(im)
    draw.ellipse((10, 10, 150, 150), fill=(20, 150, 90, 255))
    draw.rectangle((50, 55, 110, 105), fill=(255, 255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


class FakeFactory:
    def __init__(self):
        self.clients = []

    def __call__(self, **kwargs):
        client = SimpleNamespace(config=kwargs, calls=[], closed=False)
        def edit(**request):
            client.calls.append("edit")
            if kwargs["api_key"] == "fake-error-key":
                error = RuntimeError("fake-error-key MUST NOT APPEAR")
                error.status_code = 401
                raise error
            return SimpleNamespace(data=[SimpleNamespace(b64_json=sample_image().split(",")[1])])
        def retrieve(model, **options):
            client.calls.append("check")
            return SimpleNamespace(id=model)
        def close():
            client.closed = True
        client.images = SimpleNamespace(edit=edit)
        client.models = SimpleNamespace(retrieve=retrieve)
        client.close = close
        self.clients.append(client)
        return client


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.factory = FakeFactory()
        cls.server = create_server(port=0, token="fake-workstation-token", image_client_factory=cls.factory)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]
        cls.origin = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def setUp(self):
        self.session = str(uuid.uuid4())

    def request(self, path, data=None, extra=None, method=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        headers = {"Content-Type": "application/json", "Origin": self.origin,
                   "Authorization": "Bearer fake-workstation-token", "X-Studio-Session": self.session}
        if extra:
            headers.update(extra)
        body = json.dumps(data) if data is not None else None
        conn.request(method or ("POST" if data is not None else "GET"), path, body=body, headers=headers)
        response = conn.getresponse()
        raw, status, response_headers = response.read(), response.status, dict(response.getheaders())
        conn.close()
        if response_headers.get("Content-Type", "").startswith("application/json"):
            raw = json.loads(raw)
        return status, raw, response_headers

    def test_config_has_no_credentials(self):
        status, data, headers = self.request("/api/config")
        self.assertEqual(status, 200)
        self.assertTrue(data["token_required"])
        self.assertEqual(data["api_key_storage"], "request_only")
        self.assertNotIn("fake-workstation-token", json.dumps(data))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])

    def test_check_and_redesign_use_only_current_users_key(self):
        before = len(self.factory.clients)
        status, data, _ = self.request("/ai/check", {}, {"X-OpenAI-Key": "fake-colleague-A"})
        self.assertEqual(status, 200)
        self.assertEqual(data["generated_images"], 0)
        self.session = str(uuid.uuid4())
        status, data, _ = self.request("/ai/redesign", {"image": sample_image()}, {"X-OpenAI-Key": "fake-colleague-B"})
        self.assertEqual(status, 200)
        clients = self.factory.clients[before:]
        self.assertEqual([c.config["api_key"] for c in clients], ["fake-colleague-A", "fake-colleague-B"])
        self.assertEqual([c.calls for c in clients], [["check"], ["edit"]])
        self.assertTrue(all(c.closed for c in clients))
        self.assertNotIn("fake-colleague", json.dumps(data))

    def test_no_key_needed_for_local_master_and_export(self):
        before = len(self.factory.clients)
        status, recognized, _ = self.request("/recognize", {
            "image": sample_image(), "width": 30.83, "colors": 1,
            "design_approved": True, "fill_white": "auto",
        })
        self.assertEqual(status, 200, recognized)
        status, generated, _ = self.request("/generate", {"master_id": recognized["master_id"], "layers": 6})
        self.assertEqual(status, 200, generated)
        self.assertEqual(recognized["svg"], generated["svg"])
        self.assertEqual(recognized["preview"], generated["preview"])
        self.assertTrue(generated["report"]["all_meshes_positive_volume"])
        self.assertEqual(len(self.factory.clients), before)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(generated["file"]))) as archive:
            self.assertIsNone(archive.testzip())
            metadata = json.loads(archive.read("Metadata/logo_print_studio.json"))
            self.assertEqual(metadata["master_sha256"], hashlib.sha256(recognized["svg"].encode()).hexdigest())
        self.session = str(uuid.uuid4())
        status, rejected, _ = self.request("/generate", {"master_id": recognized["master_id"]})
        self.assertEqual(status, 409)
        self.assertEqual(rejected["code"], "master_expired")

    def test_missing_key_and_provider_errors_are_safe(self):
        status, data, _ = self.request("/ai/check", {})
        self.assertEqual(status, 400)
        self.assertEqual(data["code"], "missing_api_key")
        status, data, _ = self.request("/ai/redesign", {"image": sample_image()}, {"X-OpenAI-Key": "fake-error-key"})
        self.assertEqual(status, 401)
        self.assertNotIn("fake-error-key", json.dumps(data))
        self.assertNotIn("MUST NOT APPEAR", json.dumps(data))

    def test_workstation_auth_origin_host_and_content_type(self):
        for headers, expected in [
            ({"Authorization": "Bearer wrong"}, 401),
            ({"Origin": "https://untrusted.invalid"}, 403),
            ({"Host": "untrusted.invalid"}, 403),
            ({"Content-Type": "text/plain"}, 415),
            ({"X-Studio-Session": "bad-session"}, 400),
        ]:
            with self.subTest(headers=list(headers)):
                status, _, _ = self.request("/ai/check", {}, headers)
                self.assertEqual(status, expected)

    def test_local_endpoints_reject_keys_and_export_rejects_new_geometry(self):
        status, data, _ = self.request("/recognize", {}, {"X-OpenAI-Key": "fake-colleague-A"})
        self.assertEqual(status, 400)
        self.assertEqual(data["code"], "unexpected_api_key")
        status, data, _ = self.request("/generate", {"master_id": "missing", "image": sample_image()})
        self.assertEqual(status, 422)
        self.assertIn("master_id", data["error"])

    def test_only_explicit_static_files_are_served(self):
        for path in ["/.env", "/ai_image.py", "/static/../../ai_image.py", "/?api_key=FAKE"]:
            with self.subTest(path=path):
                status, data, _ = self.request(path)
                self.assertEqual(status, 404)
                self.assertNotIn("FAKE", json.dumps(data))

    def test_public_host_requires_https_and_workstation_token(self):
        for kwargs in [
            {"host": "0.0.0.0"},
            {"public_origin": "http://logo.example.com", "token": "fake-workstation-token"},
            {"public_origin": "https://logo.example.com"},
        ]:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    create_server(port=0, **kwargs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
