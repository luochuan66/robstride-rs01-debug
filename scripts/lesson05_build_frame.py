"""第五课（第一阶段）：离线构造“读取电机 ID”的 AT 数据帧并交叉验证。

本脚本全程不访问串口，只验证协议封装逻辑是否正确。
"""

import sys as _sys
from pathlib import Path as _Path
_APP_DIR = _Path(__file__).resolve().parent.parent / 'app'
if str(_APP_DIR) not in _sys.path:
    _sys.path.insert(0, str(_APP_DIR))
from robstride_protocol import (
    DEFAULT_HOST_ID,
    DEFAULT_MOTOR_ID,
    build_can_id,
    build_get_device_id_frame,
    decode_at_frame,
    encode_at_frame,
)


def main() -> None:
    print("=== 1. 与第三课示例帧交叉核对（证明封装逻辑与手册一致） ===")
    # 第三课中的写参数示例帧（仅用于离线比对，绝不发送！）
    lesson03_hex = "41 54 90 07 E8 0C 08 05 70 00 00 01 00 00 00 0D 0A"
    expected_frame = bytes.fromhex(lesson03_hex)
    rebuilt_can_id = build_can_id(comm_type=18, data_area2=0x00FD, target_id=0x01)
    rebuilt_frame = encode_at_frame(
        rebuilt_can_id,
        bytes.fromhex("05 70 00 00 01 00 00 00"),
    )
    print("手册示例：", expected_frame.hex(" ").upper())
    print("程序构造：", rebuilt_frame.hex(" ").upper())
    assert rebuilt_frame == expected_frame, "交叉核对失败！请检查位运算或字节序。"
    print("核对结果：完全一致 ✓\n")

    print("=== 2. 离线构造：获取设备 ID（通信类型 0，只读安全指令） ===")
    get_id_frame = build_get_device_id_frame(
        motor_id=DEFAULT_MOTOR_ID,
        host_id=DEFAULT_HOST_ID,
    )
    print(f"目标电机 ID：{DEFAULT_MOTOR_ID} (0x{DEFAULT_MOTOR_ID:02X})")
    print(f"主机 ID    ：{DEFAULT_HOST_ID} (0x{DEFAULT_HOST_ID:02X})")
    print(f"帧总长度   ：{len(get_id_frame)} 字节")
    print(f"完整 HEX   ：{get_id_frame.hex(' ').upper()}")
    print("分段拆解   ：")
    print(f"  帧头 (0..1)  : {get_id_frame[0:2].hex(' ').upper()}  (ASCII: {get_id_frame[0:2]!r})")
    print(f"  ID区 (2..5)  : {get_id_frame[2:6].hex(' ').upper()}")
    print(f"  长度 (6)     : {get_id_frame[6:7].hex(' ').upper()}  ({get_id_frame[6]} 字节)")
    print(f"  数据 (7..14) : {get_id_frame[7:15].hex(' ').upper()}")
    print(f"  帧尾 (15..16): {get_id_frame[15:17].hex(' ').upper()}  (ASCII: {get_id_frame[15:17]!r})\n")

    print("=== 3. 往返验证：把刚构造的帧再解码回来 ===")
    decoded = decode_at_frame(get_id_frame)
    print(f"raw_id    = 0x{decoded.raw_id:08X}  (最低 3 位 = 0b{decoded.raw_id & 0x7:03b})")
    print(f"can_id    = 0x{decoded.can_id:08X}")
    print(f"comm_type = {decoded.comm_type} (0x{decoded.comm_type:02X})")
    print(f"host_id   = {decoded.host_id} (0x{decoded.host_id:02X})")
    print(f"target_id = {decoded.target_id} (0x{decoded.target_id:02X})")
    print(f"data      = {decoded.data.hex(' ').upper()}")
    assert decoded.comm_type == 0
    assert decoded.host_id == DEFAULT_HOST_ID
    assert decoded.target_id == DEFAULT_MOTOR_ID
    assert decoded.data == b"\x00" * 8
    print("往返验证：全部通过 ✓")


if __name__ == "__main__":
    main()
