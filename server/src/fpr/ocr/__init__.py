"""OCR 预留模块（首版不做，FPR_OCR_ENABLED 默认关闭）。"""

from __future__ import annotations

from fpr.config import settings


def is_enabled() -> bool:
    return settings.ocr_enabled
