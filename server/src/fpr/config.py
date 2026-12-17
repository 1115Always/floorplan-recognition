"""服务配置：全部支持环境变量覆盖。"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    # 输入图片单边上限（宽或高超过即拒绝）
    max_image_side_px: int = 8000
    # 处理时最长边降采样尺寸（M1 管线使用）
    working_max_side_px: int = 2000
    # OCR 预留开关，首版默认关闭
    ocr_enabled: bool = False
    # 调试中间图输出目录（空 = 不输出），写入 二值化/粗墙区/墙线叠加/外轮廓 图
    debug_dir: str = ""
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            host=os.getenv("FPR_HOST", cls.host),
            port=_int_env("FPR_PORT", cls.port),
            max_image_side_px=_int_env("FPR_MAX_IMAGE_SIDE_PX", cls.max_image_side_px),
            working_max_side_px=_int_env("FPR_WORKING_MAX_SIDE_PX", cls.working_max_side_px),
            ocr_enabled=_bool_env("FPR_OCR_ENABLED", cls.ocr_enabled),
            debug_dir=os.getenv("FPR_DEBUG_DIR", cls.debug_dir),
            log_level=os.getenv("FPR_LOG_LEVEL", cls.log_level),
        )


settings = Settings.from_env()
