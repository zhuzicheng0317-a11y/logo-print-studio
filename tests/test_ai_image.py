"""Offline adapter tests: no credentials or network calls are needed."""

import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image

from ai_image import (
    DEFAULT_MODEL, OPENAI_BASE_URL, ImageServiceError,
    check_connection, redesign,
)
from image_input import ImageInputError, decode_image


def image_payload(size=(32, 24), color=(255, 0, 0, 200), fmt="PNG", **kwargs):
    image = Image.new("RGBA" if fmt != "JPEG" else "RGB", size, color)
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **kwargs)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


class ProviderError(Exception):
    def __init__(self, status=401, code="invalid_api_key"):
        super().__init__("Provider body containing private-test-key-DO-NOT-ECHO")
        self.status_code = status
        self.body = {"error": {"code": code, "message": str(self)}}


class FakeClient:
    def __init__(self, config, *, result=None, error=None, barrier=None):
        self.config = config
        self.result = result
        self.error = error
        self.barrier = barrier
        self.closed = False
        self.edit_calls = []
        self.retrieve_calls = []
        self.images = SimpleNamespace(edit=self.edit)
        self.models = SimpleNamespace(retrieve=self.retrieve)

    def edit(self, **kwargs):
        self.edit_calls.append(kwargs)
        if self.barrier is not None:
            self.barrier.wait(timeout=5)
        if self.error:
            raise self.error
        return self.result

    def retrieve(self, model, **kwargs):
        self.retrieve_calls.append(model)
        if self.error:
            raise self.error
        return SimpleNamespace(id=model)

    def close(self):
        self.closed = True


class Factory:
    def __init__(self, *, result=None, error=None, barrier=None):
        if result is None:
            result = SimpleNamespace(data=[SimpleNamespace(b64_json=image_payload())])
        self.result = result
        self.error = error
        self.barrier = barrier
        self.clients = []

    def __call__(self, **config):
        client = FakeClient(config, result=self.result, error=self.error, barrier=self.barrier)
        self.clients.append(client)
        return client


class ImagesAdapterTests(unittest.TestCase):
    def setUp(self):
        self.request = {"image": "data:image/png;base64," + image_payload()}

    def test_edit_contract_and_original_resolution(self):
        factory = Factory()
        data = {"image": image_payload((2051, 19)), "instructions": "保留文字"}
        output = redesign(data, api_key="fake-user-key-A", client_factory=factory)
        client = factory.clients[0]
        self.assertEqual(client.config["api_key"], "fake-user-key-A")
        self.assertEqual(client.config["base_url"], OPENAI_BASE_URL)
        self.assertEqual(client.config["timeout"], 180)
        self.assertEqual(client.config["max_retries"], 0)
        self.assertEqual(client.config["organization"], "")
        self.assertEqual(client.config["project"], "")
        self.assertEqual(client.config["admin_api_key"], "")
        self.assertFalse(client.config["http_client"].follow_redirects)
        self.assertTrue(client.config["http_client"].is_closed)
        request = client.edit_calls[0]
        self.assertEqual(request["image"][0], "logo.png")
        self.assertEqual(request["image"][2], "image/png")
        with Image.open(io.BytesIO(request["image"][1])) as sent_image:
            self.assertEqual(sent_image.size, (2051, 19))
        self.assertEqual(request["background"], "transparent")
        self.assertEqual(request["output_format"], "png")
        self.assertEqual(request["n"], 1)
        self.assertNotIn("input_fidelity", request)
        self.assertNotIn("response_format", request)
        self.assertNotIn("fake-user-key-A", str(request["extra_headers"]))
        self.assertIn("保留文字", request["prompt"])
        self.assertEqual(output["input_size"], [2051, 19])
        self.assertEqual(decode_image(output["image"]).size, (32, 24))
        self.assertTrue(output["has_transparency"])
        self.assertTrue(client.closed)
        self.assertNotIn("fake-user-key-A", json.dumps(output))

    def test_model_visibility_check_never_generates(self):
        factory = Factory()
        output = check_connection({"model": "gpt-image-2.6-sunburst"}, api_key="fake-user-key-B", client_factory=factory)
        client = factory.clients[0]
        self.assertEqual(client.retrieve_calls, ["gpt-image-2.6-sunburst"])
        self.assertEqual(client.edit_calls, [])
        self.assertEqual(output["generated_images"], 0)
        self.assertEqual(output["check"], "model_visibility")
        self.assertEqual(client.config["timeout"], 20)
        self.assertTrue(client.closed)

    def test_keys_and_endpoint_never_fall_back_to_environment(self):
        factory = Factory()
        with patch.dict("os.environ", {"OPENAI_API_KEY": "fake-environment-key", "OPENAI_BASE_URL": "https://example.invalid"}):
            with self.assertRaises(ImageServiceError) as caught:
                redesign(self.request, client_factory=factory)
            self.assertEqual(caught.exception.code, "missing_api_key")
            self.assertEqual(factory.clients, [])
            check_connection({}, api_key="fake-explicit-key", client_factory=factory)
        self.assertEqual(factory.clients[0].config["api_key"], "fake-explicit-key")
        self.assertEqual(factory.clients[0].config["base_url"], OPENAI_BASE_URL)

    def test_concurrent_keys_use_separate_clients(self):
        factory = Factory(barrier=threading.Barrier(2))
        keys = ["fake-concurrent-key-A", "fake-concurrent-key-B"]
        with ThreadPoolExecutor(max_workers=2) as executor:
            jobs = [executor.submit(redesign, self.request, key, factory) for key in keys]
            results = [job.result(timeout=10) for job in jobs]
        self.assertEqual(len(factory.clients), 2)
        self.assertIsNot(factory.clients[0], factory.clients[1])
        self.assertEqual({client.config["api_key"] for client in factory.clients}, set(keys))
        self.assertTrue(all(client.closed for client in factory.clients))
        self.assertTrue(all(len(client.edit_calls) == 1 for client in factory.clients))
        self.assertTrue(all(key not in json.dumps(results) for key in keys))

    def test_provider_errors_are_sanitized_and_clients_closed(self):
        cases = [
            (401, "invalid_api_key", "authentication_failed"),
            (403, "permission_denied", "permission_denied"),
            (404, "model_not_found", "model_unavailable"),
            (429, "credit_balance_exhausted", "quota_exceeded"),
            (429, "project_spend_limit_exceeded", "quota_exceeded"),
            (429, "rate_limit_exceeded", "rate_limited"),
            (500, "server_error", "provider_unavailable"),
        ]
        for status, code, expected_code in cases:
            with self.subTest(status=status, code=code):
                factory = Factory(error=ProviderError(status, code))
                with self.assertRaises(ImageServiceError) as caught:
                    redesign(self.request, api_key="private-test-key-DO-NOT-ECHO", client_factory=factory)
                self.assertEqual(caught.exception.code, expected_code)
                self.assertNotIn("DO-NOT-ECHO", str(caught.exception))
                self.assertNotIn("Provider body", str(caught.exception))
                self.assertTrue(factory.clients[0].closed)
                self.assertEqual(len(factory.clients[0].edit_calls), 1)

    def test_timeout_does_not_retry(self):
        factory = Factory(error=TimeoutError("private-test-key-DO-NOT-ECHO"))
        with self.assertRaises(ImageServiceError) as caught:
            redesign(self.request, api_key="fake-user-key", client_factory=factory)
        self.assertEqual(caught.exception.status, 504)
        self.assertEqual(caught.exception.code, "provider_timeout")
        self.assertEqual(len(factory.clients), 1)
        self.assertEqual(len(factory.clients[0].edit_calls), 1)
        self.assertTrue(factory.clients[0].closed)
        self.assertNotIn("DO-NOT-ECHO", str(caught.exception))

    def test_connection_error_is_sanitized(self):
        factory = Factory(error=ConnectionError("private-test-key-DO-NOT-ECHO"))
        with self.assertRaises(ImageServiceError) as caught:
            check_connection({}, api_key="fake-user-key", client_factory=factory)
        self.assertEqual(caught.exception.code, "provider_connection_failed")
        self.assertTrue(factory.clients[0].closed)

    def test_invalid_local_inputs_do_not_reach_provider(self):
        cases = [
            ({"image": "not-an-image"}, "fake-key", "invalid_image"),
            ({"image": self.request["image"], "model": "unlisted-model"}, "fake-key", "unsupported_model"),
            ({"image": self.request["image"], "instructions": "x" * 2001}, "fake-key", "invalid_instructions"),
            ({"image": self.request["image"], "size": "unlimited"}, "fake-key", "invalid_output_options"),
            (self.request, "fake\nkey", "invalid_api_key"),
            (self.request, "", "missing_api_key"),
        ]
        for data, key, code in cases:
            with self.subTest(code=code):
                factory = Factory()
                with self.assertRaises(ImageServiceError) as caught:
                    redesign(data, api_key=key, client_factory=factory)
                self.assertEqual(caught.exception.code, code)
                self.assertEqual(factory.clients, [])

    def test_invalid_provider_image_is_not_forwarded(self):
        for result in [SimpleNamespace(data=[]), SimpleNamespace(data=None), SimpleNamespace(data=[SimpleNamespace(b64_json="not-a-png")])]:
            factory = Factory(result=result)
            with self.assertRaises(ImageServiceError) as caught:
                redesign(self.request, api_key="fake-key", client_factory=factory)
            self.assertEqual(caught.exception.code, "invalid_image_response")
            self.assertEqual(caught.exception.status, 502)
            self.assertTrue(factory.clients[0].closed)

    def test_returned_model_only_allows_selected_model_or_snapshot(self):
        result = SimpleNamespace(model="private-test-key-DO-NOT-ECHO", data=[SimpleNamespace(b64_json=image_payload())])
        output = redesign(self.request, api_key="fake-key", client_factory=Factory(result=result))
        self.assertEqual(output["model"], DEFAULT_MODEL)
        result.model = "gpt-image-2-2026-04-21"
        output = redesign(self.request, api_key="fake-key", client_factory=Factory(result=result))
        self.assertEqual(output["model"], result.model)

    def test_opaque_output_is_flagged_without_paid_retry(self):
        factory = Factory(result={"data": [{"b64_json": image_payload(color=(255, 0, 0, 255))}]})
        output = redesign(self.request, api_key="fake-key", client_factory=factory)
        self.assertFalse(output["has_transparency"])
        self.assertTrue(output["warnings"])
        self.assertEqual(len(factory.clients[0].edit_calls), 1)


class ImageInputTests(unittest.TestCase):
    def test_png_jpeg_webp_are_decoded(self):
        for fmt, color in [("PNG", (10, 20, 30, 100)), ("JPEG", (10, 20, 30)), ("WEBP", (10, 20, 30, 100))]:
            with self.subTest(format=fmt):
                image = decode_image(image_payload(fmt=fmt, color=color))
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.size, (32, 24))

    def test_exif_orientation_is_applied_without_resize(self):
        exif = Image.Exif()
        exif[274] = 6
        image = decode_image(image_payload((37, 13), (100, 50, 10), fmt="JPEG", exif=exif))
        self.assertEqual(image.size, (13, 37))

    def test_bad_base64_svg_gif_and_url_are_rejected(self):
        cases = [
            "@@@", "https://example.invalid/logo.png",
            "data:image/svg+xml;base64," + base64.b64encode(b"<svg/>").decode(),
            image_payload(fmt="GIF"),
        ]
        for payload in cases:
            with self.subTest(payload_kind=payload[:20]):
                with self.assertRaises(ImageInputError):
                    decode_image(payload)

    def test_size_limits_reject_instead_of_downsampling(self):
        payload = image_payload((16, 16))
        with patch("image_input.MAX_IMAGE_PIXELS", 100):
            with self.assertRaises(ImageInputError) as caught:
                decode_image(payload)
        self.assertEqual(caught.exception.status, 413)
        self.assertEqual(caught.exception.code, "image_dimensions_too_large")
        with self.assertRaises(ImageInputError) as caught:
            decode_image(payload, max_bytes=10)
        self.assertEqual(caught.exception.code, "image_too_large")


class RealSDKIsolationTests(unittest.TestCase):
    """Exercise the pinned real SDK over MockTransport, never over the network."""

    def setUp(self):
        import httpx2
        from openai import DefaultHttpxClient
        self.httpx = httpx2
        self.real_http_client = DefaultHttpxClient
        self.requests = []
        self.transports = []

    def mock_client(self, handler):
        def factory(**kwargs):
            self.assertIs(kwargs.get("follow_redirects"), False)
            self.assertIs(kwargs.get("trust_env"), False)
            client = self.real_http_client(transport=self.httpx.MockTransport(handler), **kwargs)
            self.transports.append(client)
            return client
        return factory

    def test_real_sdk_omits_server_org_project_and_uses_request_key(self):
        def handler(request):
            self.requests.append(request)
            if request.url.path.startswith("/v1/models/"):
                return self.httpx.Response(200, json={"id": DEFAULT_MODEL, "object": "model", "created": 0, "owned_by": "openai"})
            return self.httpx.Response(200, json={"created": 0, "data": [{"b64_json": image_payload()}]})

        fake_environment = {
            "OPENAI_API_KEY": "fake-server-key",
            "OPENAI_ADMIN_KEY": "fake-server-admin-key",
            "OPENAI_ORG_ID": "org-fake-server",
            "OPENAI_PROJECT_ID": "proj-fake-server",
            "OPENAI_BASE_URL": "https://example.invalid",
            "OPENAI_CUSTOM_HEADERS": "authorization: Bearer fake-server-custom-key\nopenai-organization: org-fake-custom\nOpEnAI-PrOjEcT: proj-fake-custom",
        }
        with patch.dict("os.environ", fake_environment), patch("openai.DefaultHttpxClient", side_effect=self.mock_client(handler)):
            check_connection({}, api_key="fake-user-check-key")
            redesign({"image": image_payload()}, api_key="fake-user-edit-key")
        self.assertEqual(len(self.requests), 2)
        for request, expected_key in zip(self.requests, ["fake-user-check-key", "fake-user-edit-key"]):
            self.assertEqual(request.url.host, "api.openai.com")
            self.assertEqual(request.url.scheme, "https")
            self.assertEqual(request.headers.get("authorization"), "Bearer " + expected_key)
            self.assertNotIn("openai-organization", request.headers)
            self.assertNotIn("openai-project", request.headers)
            self.assertNotIn("fake-server", str(request.headers))
        self.assertTrue(all(client.is_closed for client in self.transports))

    def test_real_sdk_redirect_is_not_followed(self):
        def handler(request):
            self.requests.append(request)
            return self.httpx.Response(307, headers={"location": "https://unexpected.example.invalid/collect"})

        with patch("openai.DefaultHttpxClient", side_effect=self.mock_client(handler)):
            for operation, data in [(check_connection, {}), (redesign, {"image": image_payload()})]:
                with self.subTest(operation=operation.__name__):
                    with self.assertRaises(ImageServiceError) as caught:
                        operation(data, api_key="fake-redirect-test-key")
                    self.assertEqual(caught.exception.code, "provider_redirect_blocked")
        self.assertEqual(len(self.requests), 2)
        self.assertTrue(all(request.url.host == "api.openai.com" for request in self.requests))
        self.assertTrue(all(client.is_closed for client in self.transports))

    def test_real_sdk_error_and_debug_logs_do_not_expose_key(self):
        fake_key = "fake-private-test-key-DO-NOT-ECHO"

        def handler(request):
            return self.httpx.Response(401, json={"error": {"type": "invalid_request_error", "code": "invalid_api_key", "message": "Incorrect key " + fake_key}})

        with patch("openai.DefaultHttpxClient", side_effect=self.mock_client(handler)), self.assertLogs("openai", level="DEBUG") as capture:
            with self.assertRaises(ImageServiceError) as caught:
                check_connection({}, api_key=fake_key)
        self.assertEqual(caught.exception.code, "authentication_failed")
        self.assertNotIn(fake_key, str(caught.exception))
        self.assertNotIn(fake_key, "\n".join(capture.output))


if __name__ == "__main__":
    unittest.main(verbosity=2)
