"""第四课：检查 Python 环境和 USB 串口。只枚举，不打开串口。"""

import sys
from pathlib import Path

import serial
from serial.tools import list_ports

print("Python 路径：", sys.executable)
# Conda 的 Python 可以与 base_prefix 相同，按实际解释器目录判断。
prefix = Path(sys.prefix)
if (prefix / "conda-meta").is_dir():
    print("Conda 环境目录：", prefix)
elif sys.prefix != sys.base_prefix:
    print("当前使用 venv，请切换到 Conda 环境 duoji。")
else:
    print("未检测到 Conda 环境，请检查 Python 解释器。")
print("pySerial 版本：", serial.__version__)

# VID 和 PID 用于筛选 USB 设备，与电机 CAN ID 无关。
count = 0
for port in list_ports.comports():
    if port.vid == 0x1A86 and port.pid == 0x7523:
        count += 1
        print(f"匹配串口：{port.device}，USB 位置：{port.location}")

print("匹配数量：", count)
if count == 0:
    print("未找到匹配串口，请检查 USB 连接和驱动绑定。")
elif count > 1:
    print("多个设备使用相同的 VID/PID，请按 USB 位置区分。")
