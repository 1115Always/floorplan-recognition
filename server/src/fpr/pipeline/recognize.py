"""识别管线（M0 占位，M1 实现 OpenCV 基线）。"""

from __future__ import annotations

import logging
import math
import time
import uuid
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from fpr.config import Settings, settings
from fpr.schemas.recognize import (
    ImageSize,
    RecognizeOptions,
    RecognizeResponse,
    ScaleSource,
)

logger = logging.getLogger(__name__)

SUPPORTED_FORMATS = {"PNG", "JPEG", "BMP", "WEBP"}


class ApiError(Exception):
    """业务错误，统一映射为 {"error": {"code", "message"}} 响应。"""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def calc_scale_from_line(p1: tuple[float, float], p2: tuple[float, float], actual_length_m: float) -> float:
    """标注线换算比例尺：返回 mm/px。"""
    if actual_length_m <= 0:
        raise ApiError(422, "INVALID_SCALE_LINE", "scaleLine actualLengthM must be > 0")
    distance_px = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if distance_px <= 0:
        raise ApiError(422, "INVALID_SCALE_LINE", "scaleLine p1 and p2 must not be the same point")
    return actual_length_m * 1000.0 / distance_px


def read_image_size(image_bytes: bytes, cfg: Settings) -> ImageSize:
    """读取图片尺寸并执行限额校验。"""
    try:
        with Image.open(BytesIO(image_bytes)) as img:
            if img.format not in SUPPORTED_FORMATS:
                raise ApiError(
                    422,
                    "INVALID_IMAGE",
                    f"Unsupported image format: {img.format}",
                )
            width, height = ImageOps.exif_transpose(img).size
            if width > cfg.max_image_side_px or height > cfg.max_image_side_px:
                raise ApiError(
                    422,
                    "IMAGE_TOO_LARGE",
                    f"Image is {width}x{height}, exceeds max side {cfg.max_image_side_px}px",
                )
            return ImageSize(width=width, height=height)
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ApiError(
            422,
            "INVALID_IMAGE",
            f"Invalid or corrupted image: {exc}",
        ) from exc


def compute_working_size(size: ImageSize, max_side_px: int) -> ImageSize:
    """按最长边限制计算工作尺寸（等比缩小，不放大）。"""
    longest = max(size.width, size.height)
    if longest <= max_side_px:
        return size
    ratio = max_side_px / longest
    return ImageSize(
        width=max(1, round(size.width * ratio)),
        height=max(1, round(size.height * ratio)),
    )


def resolve_scale(options: RecognizeOptions) -> tuple[float | None, ScaleSource | None]:
    """返回 (scale mm/px, scaleSource)。"""
    if options.scale is not None:
        return options.scale, "provided"
    if options.scaleLine is not None:
        line = options.scaleLine
        return calc_scale_from_line(line.p1, line.p2, line.actualLengthM), "scaleLine"
    return None, None


def recognize(
    image_bytes: bytes,
    options: RecognizeOptions | None = None,
    cfg: Settings | None = None,
) -> RecognizeResponse:
    """同步识别入口：校验 → 比例尺 → 识别（M0 占位返回空结果）。"""
    cfg = cfg or settings
    options = options or RecognizeOptions()
    started = time.perf_counter()
    request_id = uuid.uuid4().hex

    image_size = read_image_size(image_bytes, cfg)
    scale, scale_source = resolve_scale(options)
    working_size = compute_working_size(image_size, cfg.working_max_side_px)

    # M1：在这里执行 预处理 → 墙体提取 → 矢量化 → 外轮廓
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "recognize done | requestId=%s size=%sx%s working=%sx%s scale=%s elapsedMs=%s",
        request_id,
        image_size.width,
        image_size.height,
        working_size.width,
        working_size.height,
        scale,
        elapsed_ms,
    )
    return RecognizeResponse(
        requestId=request_id,
        imageSize=image_size,
        workingSize=working_size,
        scale=scale,
        scaleSource=scale_source,
        elapsedMs=elapsed_ms,
        warnings=["recognition pipeline is not implemented yet (M0 placeholder)"],
    )
