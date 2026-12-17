"""M1 预处理：统一白底灰度 → 降采样到 working 尺寸 → 二值化 → 粗墙区。

像素常量按 working 最长边 2000 校准（FPR_WORKING_MAX_SIDE_PX 默认值）。
shortcut: 分辨率变化时阈值未自适应，换 working 尺寸需重调；候选图纸均降采样到 2000 内故暂可接受。
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps

from fpr.schemas.recognize import ImageSize

# 开运算核：滤掉家具线、门弧、标注文字等细线，只留厚度 >= 此核的粗黑区
THICK_OPEN_KERNEL = 5
# 方向开运算核长：提取水平/垂直墙段，避免互相干扰
DIR_OPEN_LEN = 25


@dataclass(frozen=True)
class Preprocessed:
    gray: np.ndarray  # working 尺寸灰度图
    binary: np.ndarray  # 0/255，暗像素=255
    thick: np.ndarray  # 只保留粗黑区（墙体候选）


def load_working_gray(image_bytes: bytes, working_size: ImageSize) -> np.ndarray:
    """读取图片，RGBA 合成白底、黑底反色，再等比缩放到 working 尺寸。"""
    with Image.open(BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, "white")
            bg.paste(rgba, mask=rgba.split()[-1])
            gray_img = bg.convert("L")
        else:
            gray_img = img.convert("L")
    arr = cv2.resize(
        np.asarray(gray_img),
        (working_size.width, working_size.height),
        interpolation=cv2.INTER_AREA,
    )
    # 用降采样后全图中位数判背景色：抗扫描黑边与大面积深色填充；反色必须在 working 尺寸上做
    if float(np.median(arr)) < 128:
        arr = 255 - arr
    return arr


def binarize(gray: np.ndarray) -> np.ndarray:
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return binary


def thick_mask(binary: np.ndarray) -> np.ndarray:
    kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (THICK_OPEN_KERNEL, THICK_OPEN_KERNEL)
    )
    return cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)


def preprocess(image_bytes: bytes, working_size: ImageSize) -> Preprocessed:
    gray = load_working_gray(image_bytes, working_size)
    binary = binarize(gray)
    return Preprocessed(gray=gray, binary=binary, thick=thick_mask(binary))
