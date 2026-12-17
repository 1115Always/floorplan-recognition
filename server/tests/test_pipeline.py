from io import BytesIO
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from fpr.config import Settings
from fpr.pipeline.recognize import recognize

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"
TEMPLATE = SAMPLES / "template.jpg"


def make_room_png(thickness: int = 20, width: int = 600, height: int = 400) -> bytes:
    """白底 + thickness 黑框的矩形房间（外沿 x∈[100,width-100], y∈[80,height-80]）。"""
    img = np.full((height, width, 3), 255, np.uint8)
    left, top, right, bottom = 100, 80, width - 100, height - 80
    cv2.rectangle(img, (left, top), (right, top + thickness), (0, 0, 0), -1)
    cv2.rectangle(img, (left, bottom - thickness), (right, bottom), (0, 0, 0), -1)
    cv2.rectangle(img, (left, top), (left + thickness, bottom), (0, 0, 0), -1)
    cv2.rectangle(img, (right - thickness, top), (right, bottom), (0, 0, 0), -1)
    buf = BytesIO()
    Image.fromarray(img).save(buf, format="PNG")
    return buf.getvalue()


def test_rectangle_room_walls_and_contour():
    result = recognize(make_room_png())
    assert len(result.walls) == 4
    assert result.warnings == []

    # 四条墙中心线：上下 y=90/310，左右 x=110/490，厚度 20
    ys = sorted({round(w.p1[1], 1) for w in result.walls if w.p1[1] == w.p2[1]})
    xs = sorted({round(w.p1[0], 1) for w in result.walls if w.p1[0] == w.p2[0]})
    assert ys == [90.0, 310.0]
    assert xs == [110.0, 490.0]
    assert all(w.thicknessPx == pytest.approx(20.0, abs=1.0) for w in result.walls)
    assert all(w.thicknessMm is None for w in result.walls)

    # 外轮廓为墙体带的最外沿矩形
    poly = result.contour.polygon
    assert len(poly) == 4
    xs = sorted(p[0] for p in poly)
    ys = sorted(p[1] for p in poly)
    assert xs == pytest.approx([100.0, 100.0, 500.0, 500.0], abs=2.0)
    assert ys == pytest.approx([80.0, 80.0, 320.0, 320.0], abs=2.0)


@pytest.mark.parametrize("thickness", [30, 60])
def test_thick_walls_detected(thickness: int):
    """墙厚超过固定方向核长时，必须自适应厚度，不能拆不出四条墙。"""
    result = recognize(make_room_png(thickness=thickness))
    assert len(result.walls) == 4
    assert all(w.thicknessPx == pytest.approx(thickness, abs=2.0) for w in result.walls)


def test_thickness_restored_after_downsample():
    """4000 宽图降到 2000 处理，厚度要还原回原图像素（真值 80px）。"""
    png = make_room_png(thickness=80, width=4000, height=2000)
    result = recognize(png)
    assert result.workingSize.width == 2000
    assert len(result.walls) == 4
    assert all(w.thicknessPx == pytest.approx(80.0, abs=3.0) for w in result.walls)


def test_scan_border_not_misread_as_dark_background():
    """白底 + 黑色扫描边（如 094.jpg）不能被反色成黑底。"""
    img = np.full((400, 600), 255, np.uint8)
    cv2.rectangle(img, (100, 80), (500, 100), 0, -1)
    cv2.rectangle(img, (100, 300), (500, 320), 0, -1)
    cv2.rectangle(img, (100, 80), (120, 320), 0, -1)
    cv2.rectangle(img, (480, 80), (500, 320), 0, -1)
    img[0, :] = 0
    img[-1, :] = 0
    buf = BytesIO()
    Image.fromarray(img).save(buf, format="PNG")

    result = recognize(buf.getvalue())
    assert len(result.walls) == 4
    assert all(w.thicknessPx == pytest.approx(20.0, abs=1.0) for w in result.walls)


def test_debug_dir_writes_and_bad_dir_tolerated(tmp_path):
    png = make_room_png()
    result = recognize(png, cfg=Settings(debug_dir=str(tmp_path / "dbg")))
    assert result.warnings == []
    names = {p.name for p in (tmp_path / "dbg").iterdir()}
    assert {"01-binary.png", "02-thick.png", "03-walls.png", "04-contour.png"} <= names

    # 不可写目录不能拖垮识别请求
    result = recognize(png, cfg=Settings(debug_dir="/proc/forbidden/x"))
    assert len(result.walls) == 4


@pytest.mark.skipif(not TEMPLATE.exists(), reason="data/samples 不进 git，本地样本缺失")
def test_template_smoke():
    result = recognize(TEMPLATE.read_bytes())
    assert result.imageSize.model_dump() == {"width": 4800, "height": 3600}
    assert len(result.walls) >= 20
    assert result.warnings == []

    for wall in result.walls:
        for x, y in (wall.p1, wall.p2):
            assert 0 <= x <= 4800
            assert 0 <= y <= 3600
        assert wall.thicknessPx > 0

    polygon = result.contour.polygon
    assert len(polygon) >= 3
    assert polygon[0] != polygon[-1]  # 首尾点不重复
    assert all(a != b for a, b in pairwise(polygon))
    xs = [p[0] for p in polygon]
    ys = [p[1] for p in polygon]
    # 外轮廓应覆盖图纸主体（矩形外墙）
    assert (max(xs) - min(xs)) >= 0.75 * 4800
    assert (max(ys) - min(ys)) >= 0.75 * 3600
