"""第七课：发送安全停止帧（通信类型 4，data 全 0），解析通信类型 2 反馈帧中的温度、模式与故障。

安全说明：
- 通信类型 4（data 全 0）只会让电机保持在/回到停止状态，不会使能、不会运动、不会写参数、不会标零。
- 刻意不置 Byte0=1，避免误清故障，方便我们先观察真实故障位。
- 固件 0.0.1.1（<= 0.1.2.1）角度范围按 ±12.5 rad 解码。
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
    build_stop_frame,
    parse_feedback_frame,
)

PORT = "/dev/ttyUSB0"
BAUDRATE = 921600
TIMEOUT_S = 0.5


def find_at_frames(buf: bytes) -> list[bytes]:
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
    tx_frame = build_stop_frame(
        motor_id=DEFAULT_MOTOR_ID,
        host_id=DEFAULT_HOST_ID,
    )
    print(f"打开串口: {PORT}，波特率: {BAUDRATE}")
    print(f"发送安全停止查询帧（类型 4，data 全 0）: {tx_frame.hex(' ').upper()}")

    with serial.Serial(port=PORT, baudrate=BAUDRATE, timeout=TIMEOUT_S) as ser:
        ser.reset_input_buffer()
        ser.write(tx_frame)
        ser.flush()
        rx = ser.read(64)

    print(f"收到原始数据 ({len(rx)} 字节): {rx.hex(' ').upper() if rx else '(空)'}\n")
    frames = find_at_frames(rx)
    if not frames:
        print("未收到完整的 17 字节 AT 反馈帧，请把原始数据发给老师。")
        return

    for i, raw in enumerate(frames, start=1):
        print(f"--- 反馈帧 [{i}] ---")
        print(f"RAW : {raw.hex(' ').upper()}")
        try:
            fb = parse_feedback_frame(raw)
        except ValueError as exc:
            print(f"解析失败: {exc}")
            continue

        print(f"电机 ID   : {fb.motor_id} (0x{fb.motor_id:02X})")
        print(f"主机 ID   : {fb.host_id} (0x{fb.host_id:02X})")
        print(f"模式状态  : {fb.mode_state} -> {fb.mode_name}")
        print(f"温度      : {fb.temperature_c:.1f} ℃")
        print(f"反馈角度  : {fb.position_rad:.4f} rad  (按 0.0.1.1 固件 ±12.5 rad 解码)")
        print(f"反馈速度  : {fb.velocity_rad_s:.4f} rad/s")
        print(f"反馈力矩  : {fb.torque_nm:.4f} N·m")
        print(f"故障掩码  : 0b{fb.fault_bits:06b} (bit21..bit16)")
        if fb.active_faults:
            print("当前故障  : " + "，".join(fb.active_faults))
        else:
            print("当前故障  : 无故障 ✓")


if __name__ == "__main__":
    main()
