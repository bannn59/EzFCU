"""6502 常量定义。

标志位和中断向量地址，供 CPU 各模块共用。
"""

# 6502 标志位
FLAG_C = 0x01  # Carry
FLAG_Z = 0x02  # Zero
FLAG_I = 0x04  # Interrupt Disable
FLAG_D = 0x08  # Decimal Mode (NES 不使用)
FLAG_B = 0x10  # Break
FLAG_U = 0x20  # Unused
FLAG_V = 0x40  # Overflow
FLAG_N = 0x80  # Negative

# 中断向量
VECTOR_NMI = 0xFFFA
VECTOR_RESET = 0xFFFC
VECTOR_IRQ = 0xFFFE
