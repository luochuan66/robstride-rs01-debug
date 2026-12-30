#!/usr/bin/env bash
set -u

PROJECT_DIR="/home/rm/Projects/duoji"
PYTHON_BIN="/home/rm/miniconda3/envs/duoji/bin/python"
URL="http://127.0.0.1:8765"

open_browser() {
  if command -v firefox >/dev/null 2>&1; then
    setsid -f firefox "$URL" >/dev/null 2>&1
  elif command -v xdg-open >/dev/null 2>&1; then
    setsid -f xdg-open "$URL" >/dev/null 2>&1
  else
    echo "未找到 firefox 或 xdg-open，请手动在浏览器打开: $URL"
  fi
}

cd "$PROJECT_DIR" || {
  echo "无法进入项目目录: $PROJECT_DIR"
  read -r -p "按回车键关闭窗口..."
  exit 1
}

# 如果 8765 端口已经在运行，直接在新会话里打开浏览器，不再重复启动后端
if "$PYTHON_BIN" -c "import socket; s=socket.socket(); exit(0 if s.connect_ex(('127.0.0.1', 8765))==0 else 1)"; then
  echo "检测到 RS01 调试面板已在运行，正在打开浏览器: $URL"
  open_browser
  sleep 2
  exit 0
fi

# 后台等 1 秒确认服务起来后再打开浏览器
(
  sleep 1
  open_browser
) &

echo "正在启动 RS01 只读本地调试面板..."
echo "浏览器将自动打开: $URL"
echo "调试结束后按 Ctrl+C 安全退出。"
"$PYTHON_BIN" "$PROJECT_DIR/lesson08_web_debug.py"
code=$?
if [ "$code" -ne 0 ]; then
  echo ""
  echo "程序异常退出（退出码 $code）。"
  read -r -p "按回车键关闭窗口..."
fi
exit "$code"
