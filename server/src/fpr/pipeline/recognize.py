"""识别管线（M1：OpenCV 形态学基线）。"""

from __future__ import annotations

import logging
import math
import os
import time
import uuid
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from fpr.config import Settings, settings
from fpr.pipeline.preprocess import Preprocessed, preprocess
from fpr.pipeline.vectorize import WallSeg, extract_contour, extract_walls
from fpr.schemas.recognize import (
    Contour,
    ImageSize,
    RecognizeOptions,
    RecognizeResponse,
    ScaleSource,
    Wall,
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
            # 直接用头信息算尺寸，orientation 5-8 时宽高互换；不用 exif_transpose 避免校验前整图解码
            width, height = img.size
            if img.getexif().get(274, 1) in (5, 6, 7, 8):
                width, height = height, width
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


def _dump_debug(
    cfg: Settings,
    pre: Preprocessed,
    walls: list[WallSeg],
    polygon: list[tuple[float, float]] | None,
) -> None:
    """把中间结果写到 debug_dir（仅本地调试用，不参与识别逻辑）。

    文件名固定，并发请求会互相覆盖；只用于本地单人调试。
    """
    if not cfg.debug_dir:
        return
    os.makedirs(cfg.debug_dir, exist_ok=True)
    cv2.imwrite(os.path.join(cfg.debug_dir, "01-binary.png"), pre.binary)
    cv2.imwrite(os.path.join(cfg.debug_dir, "02-thick.png"), pre.thick)

    overlay = cv2.cvtColor(pre.gray, cv2.COLOR_GRAY2BGR)
    for seg in walls:
        color = (0, 0, 255) if seg.horizontal else (255, 0, 0)
        half = max(1, round(seg.thickness / 2))
        if seg.horizontal:
            x1, x2 = sorted((seg.x1, seg.x2))
            cv2.rectangle(overlay, (int(x1), int(seg.y1 - half)), (int(x2), int(seg.y1 + half)), color, 2)
            cv2.line(overlay, (int(x1), int(seg.y1)), (int(x2), int(seg.y1)), color, 1)
        else:
            y1, y2 = sorted((seg.y1, seg.y2))
            cv2.rectangle(overlay, (int(seg.x1 - half), int(y1)), (int(seg.x1 + half), int(y2)), color, 2)
            cv2.line(overlay, (int(seg.x1), int(y1)), (int(seg.x1), int(y2)), color, 1)
    cv2.imwrite(os.path.join(cfg.debug_dir, "03-walls.png"), overlay)

    contour_vis = cv2.cvtColor(pre.gray, cv2.COLOR_GRAY2BGR)
    if polygon:
        pts = np.array(polygon, dtype=np.float32).reshape(-1, 1, 2)
        cv2.polylines(contour_vis, [np.int32(pts)], True, (0, 165, 255), 3)
    cv2.imwrite(os.path.join(cfg.debug_dir, "04-contour.png"), contour_vis)


def recognize(
    image_bytes: bytes,
    options: RecognizeOptions | None = None,
    cfg: Settings | None = None,
) -> RecognizeResponse:
    """同步识别入口：校验 → 比例尺 → 预处理 → 墙体/外轮廓 → 坐标还原。"""
    cfg = cfg or settings
    options = options or RecognizeOptions()
    started = time.perf_counter()
    request_id = uuid.uuid4().hex

    image_size = read_image_size(image_bytes, cfg)
    scale, scale_source = resolve_scale(options)
    working_size = compute_working_size(image_size, cfg.working_max_side_px)

    pre = preprocess(image_bytes, working_size)
    segments = extract_walls(pre.thick)
    polygon_work = extract_contour(segments, pre.binary.shape)

    # working 坐标还原到原图像素坐标
    sx = image_size.width / working_size.width
    sy = image_size.height / working_size.height
    sxy = (sx + sy) / 2
    walls: list[Wall] = []
    for i, seg in enumerate(segments, start=1):
        thickness_px = round(seg.thickness * sxy, 1)
        walls.append(
            Wall(
                id=f"w-{i}",
                p1=(round(seg.x1 * sx, 1), round(seg.y1 * sy, 1)),
                p2=(round(seg.x2 * sx, 1), round(seg.y2 * sy, 1)),
                thicknessPx=thickness_px,
                thicknessMm=round(thickness_px * scale, 1) if scale is not None else None,
            )
        )
    contour = (
        Contour(polygon=[(round(x * sx, 1), round(y * sy, 1)) for x, y in polygon_work])
        if polygon_work
        else None
    )
    warnings: list[str] = []
    if not walls:
        warnings.append("No walls detected")
    elif contour is None:
        warnings.append("No outer contour detected")

    try:
        _dump_debug(cfg, pre, segments, polygon_work)
    except OSError as exc:
        logger.warning("debug dump failed: %s", exc)

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "recognize done | requestId=%s size=%sx%s working=%sx%s scale=%s walls=%s contourPts=%s elapsedMs=%s",
        request_id,
        image_size.width,
        image_size.height,
        working_size.width,
        working_size.height,
        scale,
        len(walls),
        len(polygon_work) if polygon_work else 0,
        elapsed_ms,
    )
    return RecognizeResponse(
        requestId=request_id,
        imageSize=image_size,
        workingSize=working_size,
        scale=scale,
        scaleSource=scale_source,
        walls=walls,
        contour=contour,
        elapsedMs=elapsed_ms,
        warnings=warnings,
    )
