"""Bounded raster decoding without silently reducing the source resolution."""

from __future__ import annotations

import base64
import binascii
import io

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGE_EDGE = 8192
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}
ALLOWED_MIMES = {"image/png", "image/jpeg", "image/jpg", "image/webp"}


class ImageInputError(ValueError):
    def __init__(self, message, status=400, code="invalid_image"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def decode_image(value, *, max_bytes=MAX_IMAGE_BYTES):
    """Accept a base64 raster or data URL; return verified, oriented RGBA pixels.

    Bounds reject oversized inputs with an explicit error. There is no thumbnail,
    resample, resize, global Pillow-limit change, or file-system write here.
    """
    if not isinstance(value, str) or not value:
        raise ImageInputError("请上传 PNG、JPEG 或 WebP 格式的 Logo 图片。")
    if value.startswith("data:"):
        header, separator, payload = value.partition(",")
        if not separator or not header.endswith(";base64") or header[5:-7].lower() not in ALLOWED_MIMES:
            raise ImageInputError("图片数据格式无效，仅支持 PNG、JPEG 或 WebP。")
    else:
        payload = value
    if len(payload) > ((max_bytes + 2) // 3) * 4:
        raise ImageInputError("图片文件过大，请裁剪无关背景后上传；工作站不会自动降低原图分辨率。", 413, "image_too_large")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (ValueError, binascii.Error):
        raise ImageInputError("图片 Base64 编码无效，请重新上传原始图片。") from None
    if not raw or len(raw) > max_bytes:
        raise ImageInputError("图片为空或文件过大，请重新上传。", 413, "image_too_large")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            width, height = image.size
            if image.format not in ALLOWED_FORMATS:
                raise ImageInputError("仅支持 PNG、JPEG 或 WebP 图片，不能将 SVG 等文件伪装为图片。")
            if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS or max(width, height) > MAX_IMAGE_EDGE:
                raise ImageInputError("图片像素过大，请先裁剪无关区域；工作站不会静默缩小图片。", 413, "image_dimensions_too_large")
            if getattr(image, "n_frames", 1) != 1:
                raise ImageInputError("请上传单帧 Logo 图片，不支持动画。")
            image.verify()
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            return ImageOps.exif_transpose(image).convert("RGBA")
    except ImageInputError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ImageInputError("图片无法完整解码，请重新上传未损坏的原始图片。") from None


def encode_png(image, *, max_bytes=MAX_IMAGE_BYTES):
    """Normalize losslessly to PNG while retaining dimensions and alpha."""
    buffer = io.BytesIO()
    # Copy pixels into a fresh image so EXIF and arbitrary text chunks are not
    # forwarded to the provider or returned to other application components.
    normalized = Image.frombytes("RGBA", image.size, image.convert("RGBA").tobytes())
    normalized.save(buffer, format="PNG")
    raw = buffer.getvalue()
    if len(raw) > max_bytes:
        raise ImageInputError("图片转换为 PNG 后过大，请先裁剪无关背景。", 413, "normalized_image_too_large")
    return raw
