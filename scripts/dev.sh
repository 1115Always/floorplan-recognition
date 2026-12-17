#!/usr/bin/env bash
# 一键启动 / 停止识别服务与前端工作台
# 用法: scripts/dev.sh {start|stop|restart|status}
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN_DIR="$ROOT/.run"
mkdir -p "$RUN_DIR"

SERVER_PID="$RUN_DIR/server.pid"
WEB_PID="$RUN_DIR/web.pid"
SERVER_LOG="$RUN_DIR/server.log"
WEB_LOG="$RUN_DIR/web.log"
SERVER_PORT="${FPR_PORT:-8000}"
WEB_PORT="${FPR_WEB_PORT:-5173}"

is_running() {
  local pidfile="$1"
  [ -f "$pidfile" ] || return 1
  local pid
  pid="$(cat "$pidfile" 2>/dev/null || true)"
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null
}

port_in_use() {
  ss -ltn 2>/dev/null | rg -q ":$1 "
}

start_one() {
  local name="$1" pidfile="$2" logfile="$3" script="$4" port="$5"
  if is_running "$pidfile"; then
    echo "[$name] 已在运行 (pid $(cat "$pidfile"))，跳过"
    return 0
  fi
  rm -f "$pidfile"
  if port_in_use "$port"; then
    echo "[$name] 端口 $port 已被其他进程占用，跳过启动（可先停止占用进程后重试）"
    return 1
  fi
  # setsid 让子进程独立成进程组，stop 时可整组终止
  setsid bash "$script" > "$logfile" 2>&1 &
  local pid=$!
  echo "$pid" > "$pidfile"
  echo "[$name] 启动中 (pid $pid)，日志: ${logfile#"$ROOT"/}"
}

stop_one() {
  local name="$1" pidfile="$2"
  if ! is_running "$pidfile"; then
    rm -f "$pidfile"
    echo "[$name] 未运行"
    return 0
  fi
  local pid
  pid="$(cat "$pidfile")"
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  for _ in $(seq 1 20); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.25
  done
  if kill -0 "$pid" 2>/dev/null; then
    kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true
  fi
  rm -f "$pidfile"
  echo "[$name] 已停止"
}

wait_http() {
  local name="$1" url="$2"
  for _ in $(seq 1 40); do
    if curl -fsS -m 1 "$url" >/dev/null 2>&1; then
      echo "[$name] 就绪: $url"
      return 0
    fi
    sleep 0.5
  done
  echo "[$name] 等待就绪超时: $url（查看 $RUN_DIR/${name}.log）"
  return 1
}

status_one() {
  local name="$1" pidfile="$2" url="$3"
  if is_running "$pidfile"; then
    echo "[$name] 运行中 (pid $(cat "$pidfile")) $url"
  else
    echo "[$name] 未运行"
  fi
}

do_start() {
  local failed=0
  start_one server "$SERVER_PID" "$SERVER_LOG" "$ROOT/scripts/run_server.sh" "$SERVER_PORT" || failed=1
  start_one web "$WEB_PID" "$WEB_LOG" "$ROOT/scripts/run_web.sh" "$WEB_PORT" || failed=1
  wait_http server "http://127.0.0.1:$SERVER_PORT/health" || failed=1
  wait_http web "http://localhost:$WEB_PORT/" || failed=1
  return "$failed"
}

do_stop() {
  stop_one web "$WEB_PID"
  stop_one server "$SERVER_PID"
}

do_status() {
  status_one server "$SERVER_PID" "http://127.0.0.1:$SERVER_PORT"
  status_one web "$WEB_PID" "http://localhost:$WEB_PORT"
}

case "${1:-}" in
  start) do_start ;;
  stop) do_stop ;;
  restart) do_stop; do_start ;;
  status) do_status ;;
  *)
    echo "用法: $0 {start|stop|restart|status}"
    exit 1
    ;;
esac
