# 架构与数据流

## 目标

自研位图户型图的**墙体识别 + 比例尺计算**，替代外部服务（酷家乐）的位图识墙链路；
输出不绑定酷家乐结构，几何契约见 [api-contract.md](api-contract.md)。

## 技术路线（调研结论）

业界把该问题称为 raster-to-vector floorplan。现有开源方案（如 `art-programmer/FloorplanTransformation`、
`VecFloorSeg` 等）均为研究代码或特定数据集上训练，无法直接用于生产；可靠的组合是：

1. **预处理**：OpenCV 做背景判断、灰度/二值化、去噪、线宽校正。
2. **墙体提取**：
   - 基线（M1）：形态学提取粗墙区 → 骨架化/中心线 → 霍夫或轮廓拟合直线 → 合并共线 → 端点吸附。
   - 增强（M4，可选）：语义分割模型（SegFormer / U-Net 级）在自有标注数据上微调，作为可插拔阶段。
3. **矢量化与几何修复**：线段合并、厚度估计、共线对齐、端点吸附、外轮廓闭合。
4. **比例尺**：用户标注线 + 实际长度计算 `mm/px`；OCR 识别图上尺寸数字作为后期增强（首版不做）。
5. **OCR**：PaddleOCR/RapidOCR 预留接口，首版关闭。

CPU 与 GPU：同一套模型/算法在 CPU 与 GPU 上结果一致，差的是速度（约 5～30 倍）。
`server` 依赖按 extra 拆分（`cpu` / `gpu`），办公室 CPU 环境可完整开发与单图调试，
家里 3060 12G 用于批量评测与模型微调。

## 目录职责

| 路径 | 职责 |
|---|---|
| `server/src/fpr/api/` | FastAPI 路由层：参数解析、错误映射、调用管线 |
| `server/src/fpr/schemas/` | Pydantic 请求/响应契约（与 docs/api-contract.md 一一对应） |
| `server/src/fpr/pipeline/` | 识别管线：预处理 → 墙体提取 → 矢量化 → 外轮廓 |
| `server/src/fpr/ocr/` | OCR 预留模块（默认关闭） |
| `web/` | 调试/标注工作台：查看识别结果、画比例尺、标注 ground truth、导出评测集 |
| `scripts/` | 启动脚本、样例复制、评测运行 |
| `data/` | 本地样例/标注/评测输出，**全部 gitignore** |

## 请求处理流程

```
客户端 (web 工作台)
  │ multipart: file + options(JSON)
  ▼
FastAPI 路由 ──► 校验参数（scale/scaleLine 互斥）
  │              校验图片尺寸（单边 ≤ FPR_MAX_IMAGE_SIDE_PX）
  ▼
pipeline.recognize()
  │ 1. 读取原图 → 记录 imageSize
  │ 2. 计算比例尺
  │ 3. 若最长边 > FPR_WORKING_MAX_SIDE_PX，降采样到 workingSize
  │ 4. 识别墙体/轮廓（M1 起）
  │ 5. 坐标换算回原图像素坐标
  ▼
响应 JSON（walls / contour / scale / elapsedMs / warnings）
```

## 坐标与缩放

- 对外一律使用**原图像素坐标**（原点左上，x 向右，y 向下）。
- 内部可降采样处理，缩放系数 `s = working / original`，输出坐标除以 `s` 还原。
- 比例尺与缩放无关：`scale` 始终是相对原图像素的 `mm/px`。

## 非目标（首版明确不做）

- DWG 渲染、CAD 导入、分图、房间/门窗分区、用户权限与数据库。
- 旋转图纸自动扶正、黑底反色（可作为 M1 之后启发式尝试，不承诺）。
- 公司代码与数据不得进入本仓库或 GitHub。
