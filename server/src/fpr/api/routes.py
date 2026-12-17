"""API 路由。"""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import ValidationError

from fpr import __version__
from fpr.pipeline.recognize import ApiError, recognize
from fpr.schemas.recognize import HealthResponse, RecognizeOptions, RecognizeResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", version=__version__)


def _parse_options(raw: str | None) -> RecognizeOptions:
    if raw is None or raw.strip() == "":
        return RecognizeOptions()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ApiError(400, "INVALID_OPTIONS", f"options is not valid JSON: {exc}") from exc
    try:
        options = RecognizeOptions.model_validate(data)
    except ValidationError as exc:
        raise ApiError(422, "INVALID_OPTIONS", str(exc)) from exc
    if options.scale is not None and options.scaleLine is not None:
        raise ApiError(400, "SCALE_AMBIGUOUS", "scale and scaleLine cannot be used together")
    return options


@router.post("/api/v1/recognize", response_model=RecognizeResponse)
def recognize_floorplan(
    file: Annotated[UploadFile, File(description="平面图图片")],
    options: Annotated[str | None, Form(description="识别参数 JSON 字符串")] = None,
) -> RecognizeResponse:
    parsed = _parse_options(options)
    image_bytes = file.file.read()
    if not image_bytes:
        raise ApiError(422, "INVALID_IMAGE", "Uploaded file is empty")
    try:
        return recognize(image_bytes, parsed)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(500, "RECOGNITION_FAILED", str(exc)) from exc
