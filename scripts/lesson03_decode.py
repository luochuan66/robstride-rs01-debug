"""第三课：离线读懂手册中的一条写参数请求。全程不访问串口。"""

# 1. 每两位十六进制数字组成一个字节。空格只用于方便阅读。
frame = bytes.fromhex("41 54 90 07 E8 0C 08 05 70 00 00 01 00 00 00 0D 0A")
my_motor_id = 127  # Windows 实测值，只用于比较

# 2. Python 从 0 开始编号。frame[2:6] 取下标 2、3、4、5。
if len(frame) != 17 or frame[:2] != b"AT" or frame[-2:] != b"\r\n":
    raise ValueError("请检查示例帧的长度、帧头和帧尾")

raw_id = int.from_bytes(frame[2:6], byteorder="big")  # 高字节在前
can_id = raw_id >> 3
length = frame[6]
data = frame[7:-2]  # 跳过前 7 字节和末尾 2 字节
if length != len(data):
    raise ValueError("长度字段与实际数据长度不一致")

# 3. 取出 29 位 CAN ID 的最高 5 位。后面的字段含义只适用于此类请求。
message_type = can_id >> 24
if message_type != 18:
    raise ValueError("本练习只解析类型 18 的写参数请求")

# 0xFF 的二进制是 11111111。与它做按位与运算，只保留最低 8 位。
host_id = (can_id >> 8) & 0xFF
target_id = can_id & 0xFF

print(f"CAN ID = 0x{can_id:08X}")
print(f"通信类型 = {message_type}（写参数请求）")
print(f"主机 ID = {host_id}（0x{host_id:02X}）")
print(f"目标电机 ID = {target_id}（0x{target_id:02X}）")
print(f"数据区（{length} 字节）= {data.hex(' ').upper()}")
print(f"示例目标与我的电机 ID 相同吗？{target_id == my_motor_id}")
test_id = 0x1200FD7F

print("练习电机ID：", test_id & 0xFF)
print("练习主机ID：", (test_id >> 8) & 0xFF)
print("练习通信类型：", test_id >> 24)
