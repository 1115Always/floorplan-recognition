"""M1 矢量化：从粗墙区分出水平/垂直墙段中心线，并求外轮廓多边形。"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from fpr.pipeline.preprocess import DIR_OPEN_LEN

# 长宽比低于此值的连通块视为柱子/拐角方块，不当墙段
PILLAR_ASPECT = 1.8
# 自适应方向核长 = DIR_KERNEL_FACTOR * 估计墙厚（取够长才能滤掉垂直墙肢），下限 DIR_OPEN_LEN
DIR_KERNEL_FACTOR = 1.5
# 估计厚度时只用“墙样”连通块：包围盒最长边 >= 此倍数 * 厚度（排除柱子/方块）
WALL_LIKE_ASPECT = 3.0
# 取厚度的 75 分位（抗拐角处距离变换偏高）
THICKNESS_PERCENTILE = 75
# 共线墙段合并：允许的间隙 = MERGE_GAP_FACTOR * 厚度
MERGE_GAP_FACTOR = 2.0
# 外轮廓桥接同一直线间隙的上限（占 working 最长边比例）——跨越窗洞缺口
GAP_BRIDGE_RATIO = 0.30
# 轮廓简化系数（approxPolyDP epsilon 占周长比例）
POLY_EPS_RATIO = 0.005


@dataclass
class WallSeg:
    x1: float
    y1: float
    x2: float
    y2: float
    thickness: float

    @property
    def horizontal(self) -> bool:
        return self.y1 == self.y2


def _boxes(mask: np.ndarray) -> list[tuple[int, int, int, int]]:
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    return [tuple(int(v) for v in stats[i][:4]) for i in range(1, n)]


def _extract_axis(mask: np.ndarray, horizontal: bool) -> list[WallSeg]:
    segs: list[WallSeg] = []
    for x, y, w, h in _boxes(mask):
        length, thick = (w, h) if horizontal else (h, w)
        if length < PILLAR_ASPECT * thick:
            continue
        if horizontal:
            cy = y + (h - 1) / 2
            segs.append(WallSeg(x, cy, x + w - 1, cy, float(thick)))
        else:
            cx = x + (w - 1) / 2
            segs.append(WallSeg(cx, y, cx, y + h - 1, float(thick)))
    return segs


def _merge_collinear(segs: list[WallSeg], horizontal: bool) -> list[WallSeg]:
    """把同一条线上被噪点断开的墙段按小间隙合并（门窗洞间隙远大于合并阈值，不会被合并）。"""
    if not segs:
        return []
    items = sorted(
        segs,
        key=lambda s: (round(s.y1 if horizontal else s.x1), s.x1 if horizontal else s.y1),
    )
    merged: list[WallSeg] = []
    for seg in items:
        pos = seg.y1 if horizontal else seg.x1
        for prev in merged:
            prev_pos = prev.y1 if horizontal else prev.x1
            tol = max(prev.thickness, seg.thickness)
            if abs(prev_pos - pos) > tol:
                continue
            prev_end = prev.x2 if horizontal else prev.y2
            seg_start, seg_end = (seg.x1, seg.x2) if horizontal else (seg.y1, seg.y2)
            gap = seg_start - prev_end
            if -tol <= gap <= MERGE_GAP_FACTOR * tol:
                end = max(prev_end, seg_end)
                if horizontal:
                    prev.x2 = end
                else:
                    prev.y2 = end
                prev.thickness = (prev.thickness + seg.thickness) / 2
                break
        else:
            merged.append(seg)
    return merged


def _snap_to_perpendicular(primary: list[WallSeg], others: list[WallSeg]) -> None:
    """端点落在垂直墙中心线容差内时，把端点吸附到该中心线，保证 T/L 交接闭合。"""
    for seg in primary:
        for other in others:
            tol = max(seg.thickness, other.thickness)
            if seg.horizontal:
                lo, hi, line = other.y1, other.y2, other.x1
                start, end, pos = seg.x1, seg.x2, seg.y1
            else:
                lo, hi, line = other.x1, other.x2, other.y1
                start, end, pos = seg.y1, seg.y2, seg.x1
            if not (lo - tol <= pos <= hi + tol):
                continue
            if abs(start - line) <= tol and start != line:
                if seg.horizontal:
                    seg.x1 = line
                else:
                    seg.y1 = line
            if abs(end - line) <= tol and end != line:
                if seg.horizontal:
                    seg.x2 = line
                else:
                    seg.y2 = line


def estimate_dir_kernel(thick: np.ndarray) -> int:
    """按墙体实际厚度估算方向开运算核长（working 像素），薄厚墙/不同分辨率都适用。"""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(thick, connectivity=8)
    if n < 2:
        return DIR_OPEN_LEN
    dt = cv2.distanceTransform(thick, cv2.DIST_L2, 5)
    # 按标签聚合最大距离（O(像素数)，不逐组件扫全图）
    max_dt = np.zeros(n, np.float64)
    np.maximum.at(max_dt, labels.ravel(), dt.ravel())
    est: list[float] = []
    for i in range(1, n):
        thickness = 2.0 * float(max_dt[i])
        if max(stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]) >= (
            WALL_LIKE_ASPECT * thickness
        ):
            est.append(thickness)
    if not est:
        return DIR_OPEN_LEN
    typical = float(np.percentile(est, THICKNESS_PERCENTILE))
    return max(DIR_OPEN_LEN, round(DIR_KERNEL_FACTOR * typical))


def extract_walls(thick: np.ndarray) -> list[WallSeg]:
    """从粗墙区提取水平/垂直墙段中心线（working 坐标）。"""
    dir_len = estimate_dir_kernel(thick)
    h_mask = cv2.morphologyEx(
        thick, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (dir_len, 1))
    )
    v_mask = cv2.morphologyEx(
        thick, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, dir_len))
    )
    h_segs = _merge_collinear(_extract_axis(h_mask, True), True)
    v_segs = _merge_collinear(_extract_axis(v_mask, False), False)
    _snap_to_perpendicular(h_segs, v_segs)
    _snap_to_perpendicular(v_segs, h_segs)
    # 稳定排序：先水平（按 y 再 x），后垂直（按 x 再 y）
    h_segs.sort(key=lambda s: (s.y1, s.x1))
    v_segs.sort(key=lambda s: (s.x1, s.y1))
    return h_segs + v_segs


def extract_contour(walls: list[WallSeg], shape: tuple[int, int]) -> list[tuple[float, float]] | None:
    """外轮廓：墙体带并集 + 同线桥接窗洞缺口，取最大连通域外边界并简化。"""
    if not walls:
        return None
    h, w = shape
    longest = max(h, w)
    canvas = np.zeros((h, w), np.uint8)
    for seg in walls:
        half = seg.thickness / 2
        if seg.horizontal:
            x1, x2 = sorted((seg.x1, seg.x2))
            cv2.rectangle(
                canvas,
                (round(x1 - half), round(seg.y1 - half)),
                (round(x2 + half), round(seg.y1 + half)),
                255,
                -1,
            )
        else:
            y1, y2 = sorted((seg.y1, seg.y2))
            cv2.rectangle(
                canvas,
                (round(seg.x1 - half), round(y1 - half)),
                (round(seg.x1 + half), round(y2 + half)),
                255,
                -1,
            )

    # 同一直线上的墙段按 x/y 排序，间隙不超过上限则桥接（窗洞处墙段断开）
    max_gap = GAP_BRIDGE_RATIO * longest
    for horizontal in (True, False):
        group = [s for s in walls if s.horizontal == horizontal]
        group.sort(key=lambda s: (round(s.y1 if horizontal else s.x1), s.x1 if horizontal else s.y1))
        prev: WallSeg | None = None
        for seg in group:
            if prev is not None:
                pos_a = prev.y1 if horizontal else prev.x1
                pos_b = seg.y1 if horizontal else seg.x1
                if abs(pos_a - pos_b) <= max(prev.thickness, seg.thickness):
                    gap = (seg.x1 - prev.x2) if horizontal else (seg.y1 - prev.y2)
                    if 0 < gap <= max_gap:
                        if horizontal:
                            y = round(seg.y1)
                            cv2.rectangle(canvas, (int(prev.x2), y - 1), (int(seg.x1), y + 1), 255, -1)
                        else:
                            x = round(seg.x1)
                            cv2.rectangle(canvas, (x - 1, int(prev.y2)), (x + 1, int(seg.y1)), 255, -1)
            prev = seg

    n, labels, stats, _ = cv2.connectedComponentsWithStats(canvas, connectivity=8)
    if n < 2:
        return None
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    building = (labels == largest).astype(np.uint8) * 255
    contours, _ = cv2.findContours(building, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    cnt = max(contours, key=cv2.contourArea)
    approx = cv2.approxPolyDP(cnt, POLY_EPS_RATIO * cv2.arcLength(cnt, True), True)
    pts = [(float(p[0][0]), float(p[0][1])) for p in approx]
    return pts if len(pts) >= 3 else None
