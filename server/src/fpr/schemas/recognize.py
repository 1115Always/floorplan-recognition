"""Pydantic 契约：与 docs/api-contract.md 一一对应。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ScaleSource = Literal["provided", "scaleLine"]


class ScaleLine(BaseModel):
    """比例尺标注线：原图像素坐标两点 + 实际长度（米）。"""

    p1: tuple[float, float]
    p2: tuple[float, float]
    actualLengthM: float = Field(description="两点间实际长度，单位米；<= 0 由管线报 INVALID_SCALE_LINE")


class RecognizeOptions(BaseModel):
    """识别选项：scale 与 scaleLine 二选一，都不传则不计算比例尺。"""

    scale: float | None = Field(default=None, gt=0, description="比例尺 mm/px")
    scaleLine: ScaleLine | None = None


class ImageSize(BaseModel):
    width: int
    height: int


class Wall(BaseModel):
    id: str
    p1: tuple[float, float]
    p2: tuple[float, float]
    thicknessPx: float
    thicknessMm: float | None = None


class Contour(BaseModel):
    polygon: list[tuple[float, float]]


class RecognizeResponse(BaseModel):
    requestId: str
    imageSize: ImageSize
    workingSize: ImageSize
    scale: float | None = None
    scaleSource: ScaleSource | None = None
    walls: list[Wall] = Field(default_factory=list)
    contour: Contour | None = None
    elapsedMs: int
    warnings: list[str] = Field(default_factory=list)


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str

