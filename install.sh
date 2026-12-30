#!/usr/bin/env bash
# 灵足时代 RS01 只读网页调试面板 —— Ubuntu 一键安装脚本
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_NAME="duoji"
URL="http://127.0.0.1:8765"

echo "============================================================"
echo "  灵足时代 RS01 只读调试面板 —— 环境安装"
echo "  安装目录: $APP_DIR"
echo "============================================================"

# 1. 自动选择 Conda（优先）或 Python venv 备用方案
PYTHON_BIN=""
if command -v conda >/dev/null 2>&1; then
  echo "[1/4] 检测到 Conda，正在准备环境: $ENV_NAME ..."
  CONDA_BASE="$(conda info --base)"
  if [ -d "$CONDA_BASE/envs/$ENV_NAME" ]; then
    echo "      环境 $ENV_NAME 已存在，正在校验依赖..."
    conda env update -n "$ENV_NAME" -f "$APP_DIR/env/environment.yml" --prune
  else
    conda env create -f "$APP_DIR/env/environment.yml"
  fi
  PYTHON_BIN="$CONDA_BASE/envs/$ENV_NAME/bin/python"
else
  echo "[1/4] 未检测到 Conda，改用 Python3 venv 创建独立环境..."
  if ! command -v python3 >/dev/null 2>&1; then
    echo "错误：未找到 python3，请先执行: sudo apt update && sudo apt install -y python3 python3-venv python3-pip"
    exit 1
  fi
  python3 -m venv "$APP_DIR/.venv"
  "$APP_DIR/.venv/bin/pip" install --upgrade pip
  "$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/env/requirements.txt"
  PYTHON_BIN="$APP_DIR/.venv/bin/python"
fi

echo "      使用 Python: $PYTHON_BIN"

# 2. 生成可移植的一键启动脚本（不包含任何写死的个人路径）
echo "[2/4] 正在生成启动脚本 start_dashboard.sh ..."
cat > "$APP_DIR/start_dashboard.sh" <<EOF
#!/usr/bin/env bash
set -u

PROJECT_DIR="$APP_DIR"
PYTHON_BIN="$PYTHON_BIN"
URL="$URL"

open_browser() {
  if command -v firefox >/dev/null 2>&1; then
    setsid -f firefox "\$URL" >/dev/null 2>&1
  elif command -v google-chrome >/dev/null 2>&1; then
    setsid -f google-chrome "\$URL" >/dev/null 2>&1
  elif command -v xdg-open >/dev/null 2>&1; then
    setsid -f xdg-open "\$URL" >/dev/null 2>&1
  else
    echo "请手动在浏览器打开: \$URL"
  fi
}

cd "\$PROJECT_DIR/app" || {
  echo "无法进入程序目录: \$PROJECT_DIR/app"
  read -r -p "按回车键关闭窗口..."
  exit 1
}

if "\$PYTHON_BIN" -c "import socket; s=socket.socket(); exit(0 if s.connect_ex(('127.0.0.1', 8765))==0 else 1)"; then
  echo "检测到 RS01 调试面板已在运行，正在打开浏览器: \$URL"
  open_browser
  sleep 2
  exit 0
fi

(
  sleep 1
  open_browser
) &

echo "正在启动 RS01 只读本地调试面板..."
echo "浏览器将自动打开: \$URL"
echo "调试结束后按 Ctrl+C 安全退出。"
"\$PYTHON_BIN" "\$PROJECT_DIR/app/lesson08_web_debug.py"
code=\$?
if [ "\$code" -ne 0 ]; then
  echo ""
  echo "程序异常退出（退出码 \$code）。"
  read -r -p "按回车键关闭窗口..."
fi
exit "\$code"
EOF
chmod +x "$APP_DIR/start_dashboard.sh"

# 3. 如果有桌面目录，创建桌面快捷方式
echo "[3/4] 正在检查桌面快捷方式..."
if [ -d "$HOME/Desktop" ]; then
  DESKTOP_FILE="$HOME/Desktop/RS01-调试面板.desktop"
  cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=RS01 调试面板
Comment=启动灵足时代 RS01 只读本地网页调试面板
Exec=$APP_DIR/start_dashboard.sh
Path=$APP_DIR
Icon=utilities-system-monitor
Terminal=true
Categories=Development;
EOF
  chmod +x "$DESKTOP_FILE"
  if command -v gio >/dev/null 2>&1; then
    gio set "$DESKTOP_FILE" metadata::trusted true 2>/dev/null || true
  fi
  echo "      已创建桌面图标: $DESKTOP_FILE"
  echo "      （如双击无反应，请右键图标 -> 允许启动）"
else
  echo "      未检测到 ~/Desktop，跳过桌面快捷方式。"
fi

# 4. 串口权限与 brltty 检查（仅提示，不静默执行 sudo）
echo "[4/4] 正在检查串口权限与 brltty 冲突..."
if id -nG "$USER" | grep -qw "dialout"; then
  echo "      ✓ 当前用户 $USER 已在 dialout 组中。"
else
  echo "      ⚠ 当前用户 $USER 不在 dialout 组，请执行以下命令并重新登录："
  echo "        sudo usermod -aG dialout $USER"
fi

if command -v systemctl >/dev/null 2>&1; then
  BRLTTY_STATE="$(systemctl is-enabled brltty-udev.service 2>/dev/null || true)"
  if [ "$BRLTTY_STATE" = "enabled" ] || [ "$BRLTTY_STATE" = "static" ]; then
    echo "      ⚠ 检测到系统安装了 brltty，可能会抢占 CH340 串口 (/dev/ttyUSB0)。"
    echo "        若不使用盲文显示器，建议执行: sudo apt remove brltty"
  else
    echo "      ✓ 未发现活跃的 brltty-udev.service 抢占风险。"
  fi
fi

echo ""
echo "============================================================"
echo "  安装完成！快速验证命令："
echo "    $APP_DIR/start_dashboard.sh"
echo "  或直接双击桌面“RS01 调试面板”图标。"
echo "  浏览器访问地址: $URL"
echo "============================================================"
