#!/usr/bin/env bash
# 启动前端工作台
set -euo pipefail
cd "$(dirname "$0")/../web"
npm install
exec npm run dev
