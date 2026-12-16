"""Request-scoped OpenAI Images adapter. Never reads or persists API credentials.

The web server supplies the current user's key explicitly. ``client_factory``
is an injection seam for offline tests; production calls use the official SDK.
"""

from __future__ import annotations

from collections.abc import Mapping
import re

from image_input import ImageInputError, decode_image, encode_png


OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-image-2"
SUPPORTED_MODELS = [
    {"id": "gpt-image-2", "label": "GPT Image 2"},
    {"id": "gpt-image-2.5-sunburst", "label": "GPT Image 2.5 Sunburst"},
    {"id": "gpt-image-2.5-flare", "label": "GPT Image 2.5 Flare"},
    {"id": "gpt-image-2.6-sunburst", "label": "GPT Image 2.6 Sunburst"},
    {"id": "gpt-image-2.6-flare", "label": "GPT Image 2.6 Flare"},
]
SUPPORTED_SIZES = ("1024x1024", "1536x1024", "1024x1536")
SUPPORTED_QUALITIES = ("low", "medium", "high")

PROMPT = """Reconstruct the supplied logo as a faithful flat, front-facing design.
Preserve its identity, silhouette, lettering, proportions, real distinct color
regions, circular forms, arcs, straight edges and sharp corners. Do not invent,
rewrite or omit letters or small design elements. Remove perspective, cast
shadows, lighting highlights, reflections, textures and 3D thickness. Replace
non-design gradients and lighting variations within each region with that
region's uniform intrinsic solid color. Keep genuinely different design colors
separate. Use smooth continuous boundaries shared by adjacent color regions,
with no accidental slivers, gaps or added decoration. Preserve internal white
design elements and the original negative spaces. Make the background outside
the logo transparent. Center the complete logo with margin; do not crop it.
This image will be reviewed before local vectorization and multicolor FDM
modeling; do not add a physical backing, mounting tab or presentation mockup.
""".strip()


class ImageServiceError(Exception):
    """A sanitized error safe for JSON responses (never contains provider text)."""

    def __init__(self, message: str, status: int = 400, code: str = "image_error"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def _field(value, name, default=None):
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _settings(d):
    if not isinstance(d, Mapping):
        raise ImageServiceError("请求必须是 JSON 对象。", 400, "invalid_request")
    model = d.get("model", DEFAULT_MODEL)
    if not isinstance(model, str) or model not in {m["id"] for m in SUPPORTED_MODELS}:
        raise ImageServiceError("请选择工作站支持的 GPT Image 模型。", 400, "unsupported_model")
    return model


def _validate_key(api_key):
    if not isinstance(api_key, str) or not api_key.strip():
        raise ImageServiceError(
            "请填写你自己的 OpenAI API Key；本地矢量化和 3MF 导出不需要 Key。",
            400, "missing_api_key",
        )
    key = api_key.strip()
    # Do not couple validation to a particular OpenAI key prefix or length.
    # Reject whitespace/control characters before putting the value in headers.
    if len(key) > 4096 or not key.isascii() or any(c.isspace() or ord(c) < 33 or ord(c) == 127 for c in key):
        raise ImageServiceError("API Key 格式无效，请检查是否包含空格或换行。", 400, "invalid_api_key")
    return key


def _request_headers():
    from openai import omit
    # Request-level headers are merged last and case-insensitively by the SDK.
    # In particular, OPENAI_CUSTOM_HEADERS must not override a user's identity.
    return {
        "OpenAI-Organization": omit,
        "OpenAI-Project": omit,
    }


def _new_client(key, factory, *, timeout):
    try:
        from openai import OpenAI, DefaultHttpxClient
    except ImportError:
        raise ImageServiceError(
            "服务器尚未安装 OpenAI SDK，请先安装项目依赖。", 503, "sdk_unavailable"
        ) from None
    if factory is None:
        factory = OpenAI
    # OpenAI's default transport follows redirects. Disable that explicitly so
    # no request (or uploaded image) can move away from the fixed official host.
    # Keep ambient proxy / CA environment settings out of this credentialed
    # transport too. The deployment needs an HTTPS route to api.openai.com.
    transport = DefaultHttpxClient(follow_redirects=False, trust_env=False)
    try:
        # Empty explicit org/project/admin values disable the SDK's automatic
        # server-environment defaults. Omit header sentinels remove the empty
        # headers from the outgoing request; no global environment is mutated.
        client = factory(
            api_key=key,
            admin_api_key="",
            organization="",
            project="",
            webhook_secret="",
            base_url=OPENAI_BASE_URL,
            timeout=timeout,
            max_retries=0,
            http_client=transport,
            # An explicit authorization header also makes SDK 3.71 discard
            # environment-provided Authorization headers case-insensitively.
            # Keep it out of per-request options and their diagnostic logs.
            default_headers={**_request_headers(), "Authorization": "Bearer " + key},
        )
    except BaseException:
        transport.close()
        raise
    return client, transport


def _close(client, transport=None):
    if client is not None:
        try:
            close = getattr(client, "close", None)
            if close is not None:
                close()
        except Exception:
            # Do not expose transport internals or replace a useful result with
            # an error from resource cleanup.
            pass
    if transport is not None:
        try:
            transport.close()
        except Exception:
            pass


def _provider_error(exc, operation):
    """Translate by structured status/code; never forward str(exc) or its body."""
    status = getattr(exc, "status_code", None)
    code = getattr(exc, "code", None)
    body = getattr(exc, "body", None)
    if isinstance(body, Mapping):
        error = body.get("error", body)
        if isinstance(error, Mapping):
            code = error.get("code", code)
    if not isinstance(code, str):
        code = None

    if isinstance(status, int) and 300 <= status < 400:
        return ImageServiceError("官方接口返回了意外重定向，工作站已停止该请求。", 502, "provider_redirect_blocked")
    if status == 401:
        return ImageServiceError("OpenAI 认证失败：请检查 Key 是否正确、有效并具有所需权限。", 401, "authentication_failed")
    if status == 403:
        message = "当前 Key 的账号、项目或访问地区无权使用此接口。"
        if operation == "check":
            message += "仅开放图片权限的受限 Key 也可能无法查询模型；此检查不等同于图片生成测试。"
        return ImageServiceError(message, 403, "permission_denied")
    if status == 404 or code == "model_not_found":
        return ImageServiceError("当前项目无法使用所选模型，请检查模型名称和项目权限。", 404, "model_unavailable")
    if status == 429:
        quota_codes = {
            "insufficient_quota", "credit_balance_exhausted",
            "organization_spend_limit_exceeded", "project_spend_limit_exceeded",
            "api_key_spend_limit_exceeded", "organization_usage_limit_exceeded",
            "billing_hard_limit_reached",
        }
        if code in quota_codes:
            return ImageServiceError("Key 所属项目的额度或消费上限不足，请在 OpenAI 平台检查后再试。", 429, "quota_exceeded")
        return ImageServiceError("OpenAI 请求限流，请稍后主动重试。", 429, "rate_limited")
    if status in (400, 422):
        if code in {"content_policy_violation", "moderation_blocked", "image_generation_user_error"}:
            return ImageServiceError("OpenAI 未接受本次图片请求，请检查输入图片和设计说明。", 400, "image_request_rejected")
        return ImageServiceError("OpenAI 未接受本次参数或图片，请检查所选模型与输入。", 400, "provider_invalid_request")
    if status == 413:
        return ImageServiceError("OpenAI 拒绝了过大的图片，请裁剪无关背景后再上传。", 413, "provider_image_too_large")
    if isinstance(exc, TimeoutError) or type(exc).__name__ in {"APITimeoutError", "ReadTimeout", "ConnectTimeout", "TimeoutException"}:
        return ImageServiceError(
            "请求超时，未收到完整结果；生成可能仍在上游进行，请先检查用量后决定是否重试。",
            504, "provider_timeout",
        )
    if isinstance(exc, ConnectionError) or type(exc).__name__ in {"APIConnectionError", "ConnectError", "NetworkError"}:
        return ImageServiceError("无法连接 OpenAI，请检查工作站服务器的网络连接。", 502, "provider_connection_failed")
    return ImageServiceError("OpenAI 服务暂时未能返回可用结果，请稍后重试。", 502, "provider_unavailable")


def check_connection(d, api_key=None, client_factory=None):
    """Check model visibility only. Does not generate/edit an image or retain key."""
    model = _settings(d)
    key = _validate_key(api_key)
    client = None
    transport = None
    try:
        client, transport = _new_client(key, client_factory, timeout=20)
        client.models.retrieve(model, extra_headers=_request_headers())
    except ImageServiceError:
        raise
    except Exception as exc:
        raise _provider_error(exc, "check") from None
    finally:
        _close(client, transport)
    return {
        "ok": True,
        "provider": "openai",
        "model": model,
        "check": "model_visibility",
        "generated_images": 0,
        "message": "模型可见性检查通过。未生成图片；图片编辑权限及可用额度以实际生成为准。",
    }


def redesign(d, api_key=None, client_factory=None):
    """Edit a user image with their request-scoped key; no automatic retries."""
    model = _settings(d)
    key = _validate_key(api_key)
    instructions = d.get("instructions", "")
    if not isinstance(instructions, str) or len(instructions) > 2000:
        raise ImageServiceError("设计说明必须是 2000 字符以内的文本。", 400, "invalid_instructions")
    size = d.get("size", "1024x1024")
    quality = d.get("quality", "high")
    if size not in SUPPORTED_SIZES or quality not in SUPPORTED_QUALITIES:
        raise ImageServiceError("图片尺寸或质量选项无效。", 400, "invalid_output_options")
    try:
        source = decode_image(d.get("image"))
        original_size = list(source.size)
        image_bytes = encode_png(source)
    except ImageInputError as exc:
        raise ImageServiceError(exc.message, exc.status, exc.code) from None

    prompt = PROMPT
    if instructions.strip():
        prompt += "\nUser design requirements:\n" + instructions.strip()

    client = None
    transport = None
    try:
        client, transport = _new_client(key, client_factory, timeout=180)
        result = client.images.edit(
            model=model,
            image=("logo.png", image_bytes, "image/png"),
            prompt=prompt,
            n=1,
            size=size,
            quality=quality,
            background="transparent",
            output_format="png",
            extra_headers=_request_headers(),
            # GPT Image 2 and newer do not use input_fidelity. GPT Image
            # responses already contain base64; do not send response_format.
        )
    except ImageServiceError:
        raise
    except Exception as exc:
        raise _provider_error(exc, "edit") from None
    finally:
        _close(client, transport)

    data = _field(result, "data")
    if not isinstance(data, (list, tuple)) or not data:
        raise ImageServiceError("OpenAI 未返回图片数据；未自动重复请求。", 502, "invalid_image_response")
    payload = _field(data[0], "b64_json")
    try:
        output = decode_image(payload, max_bytes=32 * 1024 * 1024)
        normalized_output = encode_png(output, max_bytes=32 * 1024 * 1024)
    except ImageInputError:
        raise ImageServiceError("OpenAI 返回的图片无法校验；未自动重复请求。", 502, "invalid_image_response") from None

    # Return a verified PNG, stripping optional metadata. Keep exact pixels;
    # resizing belongs only to the separately generated vector preview.
    import base64
    encoded = base64.b64encode(normalized_output).decode("ascii")
    returned_model = _field(result, "model")
    if not isinstance(returned_model, str) or not re.fullmatch(re.escape(model) + r"(?:-\d{4}-\d{2}-\d{2})?", returned_model):
        returned_model = model
    alpha_min, _ = output.getchannel("A").getextrema()
    warnings = []
    if alpha_min == 255:
        warnings.append("本次 AI 图片没有透明像素，请在确认设计前检查外部背景。")
    return {
        "image": "data:image/png;base64," + encoded,
        "provider": "openai",
        "model": returned_model,
        "requested_model": model,
        "input_size": original_size,
        "output_size": list(output.size),
        "has_transparency": alpha_min < 255,
        "warnings": warnings,
    }
