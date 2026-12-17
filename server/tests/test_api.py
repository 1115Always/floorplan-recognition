from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from fpr.config import Settings
from fpr.main import app
from fpr.pipeline.recognize import recognize

client = TestClient(app)


def make_image(width: int, height: int, fmt: str = "PNG") -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color="white").save(buf, format=fmt)
    return buf.getvalue()


def post_recognize(image_bytes: bytes, options: str | None = None, filename: str = "plan.png", content_type: str = "image/png"):
    data = {}
    if options is not None:
        data["options"] = options
    return client.post(
        "/api/v1/recognize",
        files={"file": (filename, image_bytes, content_type)},
        data=data,
    )


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_recognize_blank_image_no_walls():
    resp = post_recognize(make_image(200, 100))
    assert resp.status_code == 200
    body = resp.json()
    assert body["imageSize"] == {"width": 200, "height": 100}
    assert body["workingSize"] == {"width": 200, "height": 100}
    assert body["scale"] is None
    assert body["scaleSource"] is None
    assert body["walls"] == []
    assert body["contour"] is None
    assert body["warnings"]
    assert body["elapsedMs"] >= 0


def test_recognize_scale_provided():
    resp = post_recognize(make_image(100, 100), options='{"scale": 7.5}')
    assert resp.status_code == 200
    body = resp.json()
    assert body["scale"] == pytest.approx(7.5)
    assert body["scaleSource"] == "provided"


def test_recognize_scale_from_line():
    options = (
        '{"scaleLine": {"p1": [0, 0], "p2": [0, 1000], "actualLengthM": 2.0}}'
    )
    resp = post_recognize(make_image(100, 100), options=options)
    assert resp.status_code == 200
    body = resp.json()
    assert body["scale"] == pytest.approx(2.0)
    assert body["scaleSource"] == "scaleLine"


def test_recognize_scale_and_line_ambiguous():
    options = (
        '{"scale": 5.0, "scaleLine": {"p1": [0, 0], "p2": [0, 1000], "actualLengthM": 2.0}}'
    )
    resp = post_recognize(make_image(100, 100), options=options)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "SCALE_AMBIGUOUS"


def test_recognize_scale_line_zero_length():
    options = '{"scaleLine": {"p1": [0, 0], "p2": [0, 100], "actualLengthM": 0}}'
    resp = post_recognize(make_image(100, 100), options=options)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_SCALE_LINE"


def test_recognize_scale_line_same_points():
    options = '{"scaleLine": {"p1": [5, 5], "p2": [5, 5], "actualLengthM": 1.0}}'
    resp = post_recognize(make_image(100, 100), options=options)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_SCALE_LINE"


def test_recognize_too_large():
    # 默认上限 8000，单边 8001 直接拒绝
    resp = post_recognize(make_image(8001, 10))
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "IMAGE_TOO_LARGE"
    assert "8001" in err["message"]


def test_recognize_invalid_image():
    resp = post_recognize(b"not an image", filename="bad.png")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_IMAGE"


def test_recognize_invalid_options_json():
    resp = post_recognize(make_image(100, 100), options="{bad json")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_OPTIONS"


def test_working_size_downsampled():
    cfg = Settings(max_image_side_px=8000, working_max_side_px=2000)
    result = recognize(make_image(4000, 1000), cfg=cfg)
    assert result.imageSize.model_dump() == {"width": 4000, "height": 1000}
    assert result.workingSize.model_dump() == {"width": 2000, "height": 500}
