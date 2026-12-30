"""第六课：通过通信类型 17（0x11）只读获取 RS01 的电压、位置、速度与电流滤波值。

安全说明：
- 全程只发送通信类型 17（单个参数读取，只读），绝不改变电机状态。
- 固件 0.0.1.1 不支持类型 24（主动上报），因此采用逐条查询方式。
"""

from __future__ import annotations

import serial

import sys as _sys
from pathlib import Path as _Path
_APP_DIR = _Path(__file__).resolve().parent.parent / 'app'
if str(_APP_DIR) not in _sys.path:
    _sys.path.insert(0, str(_APP_DIR))
from robstride_protocol import (
    AT_FOOTER,
    AT_FRAME_LEN,
    AT_HEADER,
    DEFAULT_HOST_ID,
    DEFAULT_MOTOR_ID,
    PARAM_IQF,
    PARAM_MECH_POS,
    PARAM_MECH_VEL,
    PARAM_VBUS,
    build_read_param_frame,
    parse_read_param_response,
)

PORT = "/dev/ttyUSB0"
BAUDRATE = 921600  # 第五课已实机验证通过
TIMEOUT_S = 0.5

# (参数索引, 显示名称, 单位)
READONLY_PARAMS = [
    (PARAM_VBUS, "母线电压 VBUS", "V"),
    (PARAM_MECH_POS, "负载端机械角度 mechPos", "rad"),
    (PARAM_MECH_VEL, "负载端转速 mechVel", "rad/s"),
    (PARAM_IQF, "电流滤波值 iqf", "A"),
]


def find_at_frames(buf: bytes) -> list[bytes]:
    """从原始字节流中提取所有 17 字节 AT ... \\r\\n 帧。"""
    frames: list[bytes] = []
    start = 0
    while True:
        idx = buf.find(AT_HEADER, start)
        if idx == -1 or idx + AT_FRAME_LEN > len(buf):
            break
        candidate = buf[idx : idx + AT_FRAME_LEN]
        if candidate[-2:] == AT_FOOTER:
            frames.append(candidate)
            start = idx + AT_FRAME_LEN
        else:
            start = idx + 1
    return frames


def main() -> None:
    print(f"打开串口: {PORT}，波特率: {BAUDRATE}，开始只读参数查询...\n")
    with serial.Serial(port=PORT, baudrate=BAUDRATE, timeout=TIMEOUT_S) as ser:
        for index, name, unit in READONLY_PARAMS:
            tx_frame = build_read_param_frame(
                index=index,
                motor_id=DEFAULT_MOTOR_ID,
                host_id=DEFAULT_HOST_ID,
            )
            ser.reset_input_buffer()
            ser.write(tx_frame)
            ser.flush()

            rx = ser.read(AT_FRAME_LEN)
            print(f"[{name} | index=0x{index:04X}]")
            print(f"  TX: {tx_frame.hex(' ').upper()}")
            print(f"  RX: {rx.hex(' ').upper() if rx else '(无应答)'}")

            frames = find_at_frames(rx)
            if not frames:
                print("  结果：未收到完整的 17 字节 AT 应答帧\n")
                continue

            try:
                resp = parse_read_param_response(frames[0])
            except ValueError as exc:
                print(f"  结果：解析失败 ({exc})\n")
                continue

            if not resp.ok:
                print(f"  结果：电机返回读取失败 (status=0x{resp.status:02X})\n")
                continue

            value = resp.as_float()
            print(
                f"  结果：{value:.4f} {unit} "
                f"(status=0x{resp.status:02X}, raw_float={resp.raw_value.hex(' ').upper()})\n"
            )


if __name__ == "__main__":
    main()
