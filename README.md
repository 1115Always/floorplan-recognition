# floorplan-recognition

自研户型图（位图）墙体 + 比例尺识别项目，用于替代外部服务（酷家乐）的位图识墙链路。

## 范围

- **输入**：一张平面图图片（PNG/JPG），可选比例尺信息（直接给 `mm/px`，或给一条标注线 + 实际长度）。
- **输出**：墙体线段（像素坐标 + 厚度）、外轮廓多边形、最终比例尺。
- **不做**：DWG 渲染 / CAD 导入 / 分图、OCR（预留接口，首版关闭）、房间分区、门窗识别、用户与权限。

## 目录结构

```
floorplan-recognition/
├── docs/                  # 接口契约、架构说明、里程碑
├── server/                # Python 识别服务 (FastAPI + uv)
│   ├── src/fpr/           # 服务代码
│   │   ├── api/           # 路由
│   │   ├── schemas/       # Pydantic 契约
│   │   ├── pipeline/      # 识别管线（M1 实现）
│   │   ├── ocr/           # OCR 预留（首版关闭）
│   │   └── config.py      # 配置（环境变量可覆盖）
│   ├── tests/
│   └── docker/            # CPU / GPU 镜像（GPU 后续加）
├── web/                   # Vue 3 + Ant Design Vue + Konva 调试/标注工作台
├── scripts/               # 启动脚本（dev.sh 一键启停）
└── data/                  # 本地数据，全部 gitignore
    ├── samples/           # 测试图片（不放 git）
    ├── annotations/       # 标注 ground truth JSON（不放 git）
    └── eval/              # 评测输出（不放 git）
```

## 环境要求

- Python 3.12 + [uv](https://docs.astral.sh/uv/)
- Node 20+（当前开发机是 24）

## 快速开始（CPU，无需显卡）

```bash
# 1. 安装服务端依赖（CPU）
cd server && uv sync --extra cpu

# 2. 启动服务（默认 http://127.0.0.1:8000，文档 /docs）
cd server && uv run uvicorn fpr.main:app --host 127.0.0.1 --port 8000 --reload

# 3. 启动前端工作台（http://127.0.0.1:5173）
cd web && npm install && npm run dev

# 4. 跑测试
cd server && uv run pytest
```

### 一键启停

```bash
scripts/dev.sh start    # 后台启动 server + web，等待就绪
scripts/dev.sh status   # 查看运行状态与地址
scripts/dev.sh stop     # 停止两个服务
scripts/dev.sh restart  # 重启
```

PID 与日志位于 `.run/`（已 gitignore）。

家里有 GPU 时（后续 M4）：

```bash
cd server && uv sync --extra gpu   # 安装 CUDA 版 PyTorch（按需，当前预留）
```

## 文档

- [接口契约](docs/api-contract.md)
- [架构与数据流](docs/architecture.md)
- [里程碑与路线图](docs/roadmap.md)
