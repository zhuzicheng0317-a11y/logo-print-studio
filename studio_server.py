"""Small local/team HTTP adapter. Provider credentials are request-scoped only."""
import argparse
import hmac
import ipaddress
import json
import os
import re
import threading
import uuid
import webbrowser
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from master_store import MasterStore, MasterNotFound

ROOT = Path(__file__).resolve().parent
VERSION = "11.0-online"
MAX_REQUEST = 20_000_000
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/static/styles.css": ("static/styles.css", "text/css; charset=utf-8"),
    "/static/app.js": ("static/app.js", "text/javascript; charset=utf-8"),
    "/static/viewer.js": ("static/viewer.js", "text/javascript; charset=utf-8"),
    "/static/online-link.mjs": ("static/online-link.mjs", "text/javascript; charset=utf-8"),
    "/static/project-contract.mjs": ("static/project-contract.mjs", "text/javascript; charset=utf-8"),
    "/static/site-config.mjs": ("static/site-config.mjs", "text/javascript; charset=utf-8"),

}


class RequestError(Exception):
    def __init__(self, message, status=400, code="invalid_request"):
        super().__init__(message)
        self.status, self.code = status, code


def local_hostname(hostname):
    if hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, *, token="", public_origin="", image_client_factory=None):
        self.token = token
        self.public_origin = public_origin.rstrip("/")
        self.image_client_factory = image_client_factory
        self.masters = MasterStore(capacity=int(os.getenv("STUDIO_MASTER_CAPACITY", "16")))
        self.require_blender = os.getenv("STUDIO_BLENDER_REQUIRED", "1") != "0"
        self._active = set()
        self._active_lock = threading.RLock()
        if self.public_origin:
            parsed = urlsplit(self.public_origin)
            if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.path
                    or parsed.query or parsed.fragment or parsed.username or parsed.password):
                raise ValueError("STUDIO_PUBLIC_ORIGIN 必须是完整站点来源（例如 https://logo.example.com），不能含路径。")
            self.team = not local_hostname(parsed.hostname)
            if self.team and (parsed.scheme != "https" or len(token) < 16):
                raise ValueError("团队站点需要 HTTPS 来源及至少 16 位 STUDIO_TOKEN。")
        else:
            self.team = False
            if not local_hostname(address[0]):
                raise ValueError("非本机监听必须设置 STUDIO_PUBLIC_ORIGIN；团队域名还需要 HTTPS 和访问令牌。")
        super().__init__(address, Handler)
        port = self.server_address[1]
        if self.public_origin:
            self.allowed_origins = {self.public_origin}
            self.allowed_hosts = {urlsplit(self.public_origin).netloc.lower()}
        else:
            self.allowed_hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
            self.allowed_origins = {"http://" + h for h in self.allowed_hosts}

    @contextmanager
    def operation(self, owner, kind):
        key = (owner, kind)
        with self._active_lock:
            if key in self._active:
                raise RequestError("本页面已有同类任务正在执行，请等待结果。", 409, "task_in_progress")
            if len(self._active) >= int(os.getenv("STUDIO_MAX_TASKS", "4")):
                raise RequestError("工作站正在处理其他任务，请稍后重试。", 503, "studio_busy")
            self._active.add(key)
        try:
            yield
        finally:
            with self._active_lock:
                self._active.discard(key)

    def handle_error(self, request, client_address):
        # No tracebacks: exception strings can include provider secrets or inputs.
        print("Request interrupted; no request headers or payload were logged.", flush=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "LogoPrintStudio/11.0"
    sys_version = ""

    def log_message(self, *args):
        # Avoid retaining request URLs, headers or user uploads in access logs.
        pass

    def _security_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")

    def _send(self, body, status=200, content_type="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _host(self):
        host = self.headers.get("Host", "").lower()
        if host not in self.server.allowed_hosts:
            raise RequestError("站点地址与服务器配置不一致，请使用工作站提供的地址。", 403, "invalid_host")
        return host

    def do_GET(self):
        try:
            self._host()
            if self.path == "/api/config":
                from ai_image import SUPPORTED_MODELS, DEFAULT_MODEL
                from blender_interface import blender_available
                from volcengine_image import VISION_MODEL, IMAGE_MODEL
                self._send({"version": VERSION, "release": "11.8", "backing_mode": "symmetric_solid_outer_envelope", "backing_reinforcement": True, "flat_assessment": True, "models": SUPPORTED_MODELS,
                            "default_model": DEFAULT_MODEL, "token_required": bool(self.server.token),
                            "mode": "team" if self.server.team else "local",
                            "blender_available": blender_available(), "blender_required": self.server.require_blender,
                            "api_key_storage": "request_only", "providers": ["openai", "aliyun", "volcengine"], "volcengine_models": {"vision": VISION_MODEL, "image": IMAGE_MODEL}, "master_ttl_seconds": self.server.masters.ttl})
            elif self.path == "/health":
                from blender_interface import blender_available
                available = blender_available()
                ready = available or not self.server.require_blender
                self._send({"status": "ok" if ready else "unavailable", "version": VERSION, "release": "11.8", "backing_mode": "symmetric_solid_outer_envelope", "blender_available": available, "blender_required": self.server.require_blender}, 200 if ready else 503)
            elif self.path in STATIC_FILES:
                path, mime = STATIC_FILES[self.path]
                self._send((ROOT / path).read_bytes(), content_type=mime)
            else:
                raise RequestError("未找到页面。", 404, "not_found")
        except RequestError as exc:
            self._send({"error": str(exc), "code": exc.code}, exc.status)
        except Exception:
            self._send({"error": "页面暂时不可用，请检查安装是否完整。", "code": "page_unavailable"}, 500)

    def _payload(self):
        self._host()
        origin = self.headers.get("Origin")
        if origin is not None and origin not in self.server.allowed_origins:
            raise RequestError("跨站请求被拒绝。", 403, "invalid_origin")
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise RequestError("跨站请求被拒绝。", 403, "invalid_origin")
        auth = self.headers.get("Authorization", "")
        if self.server.token and not hmac.compare_digest(auth.encode(), ("Bearer " + self.server.token).encode()):
            raise RequestError("工作站访问令牌不正确。", 401, "studio_unauthorized")
        if self.headers.get_content_type() != "application/json":
            raise RequestError("接口仅接受 JSON 请求。", 415, "invalid_content_type")
        if self.headers.get("Transfer-Encoding"):
            raise RequestError("不支持分块上传。")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise RequestError("请求长度无效。") from None
        if not 0 < length <= MAX_REQUEST:
            raise RequestError("请求为空或超过 20 MB。", 413, "request_too_large")
        try:
            session = str(uuid.UUID(self.headers.get("X-Studio-Session", "")))
        except (ValueError, AttributeError):
            raise RequestError("页面会话无效，请刷新页面后重试。", 400, "invalid_session") from None
        self.connection.settimeout(20)
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise RequestError("上传未完成，请重新上传。")
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeError):
            raise RequestError("JSON 请求无效。") from None
        if not isinstance(payload, dict):
            raise RequestError("请求必须是 JSON 对象。")
        if any(k.lower() in ("api_key", "openai_api_key", "ark_api_key", "dashscope_api_key", "key") for k in payload):
            raise RequestError("API Key 只能通过专用请求头传递。")
        return payload, session

    def do_POST(self):
        try:
            if self.path not in {"/ai/check", "/ai/redesign", "/ai/aliyun/check", "/ai/aliyun/redesign", "/ai/volcengine/check", "/ai/volcengine/redesign", "/recognize", "/heritage", "/generate", "/search", "/assess-flat"}:
                raise RequestError("未知接口。", 404, "not_found")
            d, owner = self._payload()
            if self.path.startswith("/ai/"):
                is_aliyun = self.path.startswith("/ai/aliyun/")
                is_ark = self.path.startswith("/ai/volcengine/")
                expected_key = "X-Ark-Key" if is_ark else "X-DashScope-Key" if is_aliyun else "X-OpenAI-Key"
                if any(self.headers.get(h) for h in ("X-OpenAI-Key", "X-DashScope-Key", "X-Ark-Key") if h != expected_key):
                    raise RequestError("API Key 与所选供应商不匹配。", 400, "unexpected_api_key")
                # Each provider key remains request-scoped; never persist it.
                with self.server.operation(owner, "ai"):
                    if is_ark:
                        from volcengine_image import redesign, check_connection
                        fn = redesign if self.path.endswith("/redesign") else check_connection
                        result = fn(d, api_key=self.headers.get("X-Ark-Key", ""))
                    elif is_aliyun:
                        from aliyun_image import redesign, check_connection
                        fn = redesign if self.path.endswith("/redesign") else check_connection
                        result = fn(d, api_key=self.headers.get("X-DashScope-Key", ""))
                    else:
                        from ai_image import redesign, check_connection
                        fn = redesign if self.path == "/ai/redesign" else check_connection
                        result = fn(d, api_key=self.headers.get("X-OpenAI-Key", ""),
                                    client_factory=self.server.image_client_factory)
            else:
                if any(self.headers.get(h) for h in ("X-OpenAI-Key", "X-DashScope-Key", "X-Ark-Key")):
                    raise RequestError("矢量和建模功能不需要 API Key，请刷新页面重试。", 400, "unexpected_api_key")
                if self.path == "/assess-flat":
                    from flat_assessment import assess_flat
                    with self.server.operation(owner, "geometry"):
                        result = assess_flat(d)
                elif self.path == "/search":
                    from assets9 import search
                    query = d.get("query", "")
                    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 120:
                        raise RequestError("请输入 1–120 字的检索词。")
                    with self.server.operation(owner, "search"):
                        result = search(query.strip())
                else:
                    from route9 import recognize_master, generate_master
                    with self.server.operation(owner, "geometry"):
                        if self.path == "/generate":
                            from blender_interface import build_and_validate
                            result = generate_master(d, owner, self.server.masters, mesh_inspector=build_and_validate if self.server.require_blender else None)
                        else:
                            result = recognize_master(d, owner, self.server.masters)
            self._send(result)
        except RequestError as exc:
            self._send({"error": str(exc), "code": exc.code}, exc.status)
        except MasterNotFound as exc:
            self._send({"error": str(exc), "code": "master_expired"}, 409)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            from ai_image import ImageServiceError
            from image_input import ImageInputError
            if isinstance(exc, (ImageServiceError, ImageInputError)):
                self._send({"error": str(exc), "code": exc.code}, exc.status)
            elif isinstance(exc, ValueError) and not self.path.startswith("/ai/"):
                # Geometry errors originate in local validation, never provider output.
                self._send({"error": str(exc), "code": "geometry_validation_failed"}, 422)
            else:
                self._send({"error": "任务未完成，请检查图片、参数和云端运行依赖后重试。", "code": "processing_failed"}, 500)


def create_server(host="127.0.0.1", port=8765, **options):
    return StudioServer((host, port), **options)


def main():
    parser = argparse.ArgumentParser(description="Logo Print Studio — own-key image API and local 3MF")
    render = os.getenv("RENDER") == "true"
    parser.add_argument("--host", default=os.getenv("STUDIO_HOST", "0.0.0.0" if render else "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("STUDIO_PORT", os.getenv("PORT", "10000") if render else "8765")))
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    server = create_server(args.host, args.port, token=os.getenv("STUDIO_TOKEN", ""),
                           public_origin=os.getenv("STUDIO_PUBLIC_ORIGIN") or (os.getenv("RENDER_EXTERNAL_URL", "") if render else ""))
    url = server.public_origin or f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Logo Print Studio {VERSION}: {url}/", flush=True)
    print("OpenAI Key: provided per request by each colleague; never loaded from environment.", flush=True)
    if not args.no_browser and not os.getenv("LOGO_NO_BROWSER") and not server.team:
        threading.Timer(.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

