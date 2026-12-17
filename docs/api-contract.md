# 接口契约

所有接口以 `/api/v1` 为前缀，默认服务地址 `http://127.0.0.1:8000`。

## 1. 健康检查

`GET /health`

```json
{ "status": "ok", "version": "0.1.0" }
```

## 2. 识别接口

`POST /api/v1/recognize`，`Content-Type: multipart/form-data`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `file` | file | 是 | 图片文件（PNG/JPG/JPEG/BMP/WEBP） |
| `options` | string(JSON) | 否 | 识别参数，结构见下 |

### options

```json
{
  "scale": null,
  "scaleLine": {
    "p1": [x1, y1],
    "p2": [x2, y2],
    "actualLengthM": 3.6
  }
}
```

- `scale` 与 `scaleLine` **二选一**，同时传返回 400 `SCALE_AMBIGUOUS`。
- `scale`：比例尺，单位 `mm/px`（每像素对应物理毫米数）。
- `scaleLine`：图上标注线两点（**原图像素坐标**）+ 实际长度（米）。
  服务端计算：`scale = actualLengthM * 1000 / hypot(x2 - x1, y2 - y1)`。
- 两者都不传：`scale = null`，墙体坐标只有像素值，`thicknessMm = null`。
- `scaleLine.actualLengthM <= 0` 或两点重合：422 `INVALID_SCALE_LINE`。

### 图片限额

- 图片单边（宽或高）超过 `FPR_MAX_IMAGE_SIDE_PX`（默认 **8000**）直接拒绝，返回 422 `IMAGE_TOO_LARGE`，
  message 中包含实际尺寸与上限。
- 文件损坏/非图片/不支持的格式：422 `INVALID_IMAGE`。

### 响应 200

```json
{
  "requestId": "c1f2...",
  "imageSize": { "width": 1512, "height": 772 },
  "workingSize": { "width": 1512, "height": 772 },
  "scale": 7.5,
  "scaleSource": "scaleLine",
  "walls": [
    {
      "id": "w-1",
      "p1": [120.0, 300.0],
      "p2": [600.0, 300.0],
      "thicknessPx": 14.0,
      "thicknessMm": 105.0
    }
  ],
  "contour": {
    "polygon": [[120.0, 200.0], [600.0, 200.0], [600.0, 500.0], [120.0, 500.0]]
  },
  "elapsedMs": 1234,
  "warnings": []
}
```

字段说明：

| 字段 | 说明 |
|---|---|
| `imageSize` | 原图尺寸（像素） |
| `workingSize` | 实际处理的尺寸（内部降采样后）；所有输出坐标均已换算回**原图像素坐标** |
| `scale` | 最终比例尺 `mm/px`，无法确定时为 `null` |
| `scaleSource` | `"provided"` / `"scaleLine"` / `null` |
| `walls` | 墙体列表；`p1`/`p2` 为墙中心线端点（原图像素坐标，原点左上，x 向右，y 向下） |
| `walls[].thicknessPx` | 墙厚（原图像素） |
| `walls[].thicknessMm` | 墙厚（毫米，`thicknessPx * scale`），`scale` 为 null 时为 `null` |
| `contour.polygon` | 外轮廓闭合多边形顶点（首尾点不重复），无轮廓时为 `null` |
| `elapsedMs` | 服务端处理耗时（毫秒） |
| `warnings` | 非致命告警（如管线占位、部分元素识别失败） |

### 错误响应

所有错误统一格式：

```json
{
  "error": {
    "code": "IMAGE_TOO_LARGE",
    "message": "Image is 10525x7442, exceeds max side 8000px"
  }
}
```

| HTTP | code | 场景 |
|---|---|---|
| 400 | `SCALE_AMBIGUOUS` | `scale` 与 `scaleLine` 同时传入 |
| 422 | `IMAGE_TOO_LARGE` | 单边超过上限 |
| 422 | `INVALID_IMAGE` | 非图片 / 损坏 / 不支持的格式 |
| 422 | `INVALID_SCALE_LINE` | 标注线非法 |
| 500 | `RECOGNITION_FAILED` | 识别过程异常 |

## 3. 坐标约定

- 所有坐标输出统一为**原图像素坐标**：原点 `(0,0)` 在左上角，x 向右，y 向下。
- 标注线 `scaleLine` 的输入坐标同样为原图像素坐标。
- 物理坐标换算由调用方按 `scale` 自行完成：`mm = px * scale`。
- 初始版本不支持：旋转图纸自动扶正、黑底反色（M1 可作为启发式尝试，不保证）。

## 4. 后续版本预留

- `POST /api/v1/recognize` 保持同步语义（M0 起）。
- OCR / 自动比例尺识别列入 M4 之后的候选，当前 `FPR_OCR_ENABLED` 默认关闭。
- 外轮廓、房间分区、门窗洞口为后续扩展字段，不破坏现有字段。
