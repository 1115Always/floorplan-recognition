#!/usr/bin/env bash
# 启动识别服务（CPU 开发模式）
set -euo pipefail
cd "$(dirname "$0")/../server"
uv sync --extra cpu --extra dev
exec uv run uvicorn fpr.main:app --host 127.0.0.1 --port 8000 --reload
