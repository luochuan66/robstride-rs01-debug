"""第五课（第二阶段）：通过串口发送“获取设备 ID”只读指令（通信类型 0）。

安全说明：
- 本脚本只发送 1 条只读查询帧（通信类型 0x00），绝不发送使能、运动、写参数、标零或升级指令。
- 实测波特率先从 921600 开始；如果无应答或出现乱码，请把原始 HEX 输出发给老师排查。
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
    COMM_TYPE_GET_ID,
    DEFAULT_HOST_ID,
    DEFAULT_MOTOR_ID,
    build_get_device_id_frame,
    decode_at_frame,
)

PORT = "/dev/ttyUSB0"
BAUDRATE = 921600  # 待实机验证的串口波特率
TIMEOUT_S = 1.0  # 最多等待 1 秒应答


def find_at_frames(buf: bytes) -> list[bytes]:
    """从原始串口字节流中切出所有形如 AT ... \\r\\n 的 17 字节帧。"""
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
    tx_frame = build_get_device_id_frame(
        motor_id=DEFAULT_MOTOR_ID,
        host_id=DEFAULT_HOST_ID,
    )
    print(f"准备打开串口: {PORT}，波特率: {BAUDRATE}，超时: {TIMEOUT_S}s")
    print(f"即将发送只读帧 ({len(tx_frame)} 字节): {tx_frame.hex(' ').upper()}")

    # with 语句保证即使中途报错，串口也会被自动安全关闭
    with serial.Serial(port=PORT, baudrate=BAUDRATE, timeout=TIMEOUT_S) as ser:
        # 清空之前可能残留在接收缓冲区里的旧字节
        ser.reset_input_buffer()

        written = ser.write(tx_frame)
        ser.flush()  # 确保数据真正推送到 USB-串口发送端
        print(f"已发送 {written} 字节，正在等待电机应答...")

        # read(128) 会一直等，直到收到 128 字节或达到 timeout=1.0 秒
        rx = ser.read(128)

    print(f"收到原始数据 ({len(rx)} 字节): {rx.hex(' ').upper() if rx else '(空)'}")
    if not rx:
        print("\n提示：没有收到任何字节。常见原因：")
        print("  1. 串口波特率不是 921600；")
        print("  2. 电机未上电，或 CAN_H/CAN_L 接反/接触不良；")
        print("  3. CH340 转接板需要额外初始化 AT 命令（如波特率设置帧）。")
        return

    frames = find_at_frames(rx)
    if not frames:
        print("\n提示：收到了字节，但没有匹配到标准 17 字节 AT ... \\r\\n 帧，可能是波特率不匹配或转接板协议不同。")
        return

    print(f"\n成功切出 {len(frames)} 帧 AT 数据：")
    for i, raw in enumerate(frames, start=1):
        print(f"  [{i}] RAW: {raw.hex(' ').upper()}")
        try:
            decoded = decode_at_frame(raw)
        except ValueError as exc:
            print(f"      解码失败: {exc}")
            continue

        print(
            f"      CAN ID=0x{decoded.can_id:08X} | "
            f"通信类型={decoded.comm_type} (0x{decoded.comm_type:02X}) | "
            f"data_area2=0x{decoded.data_area2:04X} | "
            f"target=0x{decoded.target_id:02X}"
        )
        print(f"      数据区={decoded.data.hex(' ').upper()}")
        # 按 RS01 手册第 32 页：类型 0 应答帧里 bit15~8 是电机 CAN_ID，bit7~0 是 0xFE，data 是 64 位 MCU UID
        if decoded.comm_type == COMM_TYPE_GET_ID and decoded.target_id == 0xFE:
            replied_motor_id = decoded.data_area2 & 0xFF
            print(
                f"      ✓ 这是获取设备 ID 的应答帧！"
                f"电机 CAN ID = {replied_motor_id} (0x{replied_motor_id:02X})，"
                f"64 位 MCU UID = {decoded.data.hex(' ').upper()}"
            )


if __name__ == "__main__":
    main()
