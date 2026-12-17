import pytest

from fpr.pipeline.recognize import ApiError, calc_scale_from_line


def test_calc_scale_from_line():
    # 1000px 对应 2m = 2000mm → 2.0 mm/px
    assert calc_scale_from_line((0, 0), (1000, 0), 2.0) == pytest.approx(2.0)
    # 斜线
    assert calc_scale_from_line((0, 0), (300, 400), 5.0) == pytest.approx(10.0)


def test_calc_scale_from_line_zero_distance():
    with pytest.raises(ApiError) as exc:
        calc_scale_from_line((10, 10), (10, 10), 1.0)
    assert exc.value.code == "INVALID_SCALE_LINE"
    assert exc.value.status_code == 422


def test_calc_scale_from_line_rejects_non_positive_length():
    with pytest.raises(ApiError):
        calc_scale_from_line((0, 0), (100, 0), 0)
