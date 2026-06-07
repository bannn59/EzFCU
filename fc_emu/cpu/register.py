"""6502 寄存器集。

提供 Registers 类，管理 CPU 的 A/X/Y/SP/PC/Status 寄存器及标志位操作。
"""

from __future__ import annotations

from fc_emu.cpu.const import (
    FLAG_B,
    FLAG_C,
    FLAG_D,
    FLAG_I,
    FLAG_N,
    FLAG_U,
    FLAG_V,
    FLAG_Z,
)


class Registers:
    """6502 寄存器组。

    Attributes:
        a: 累加器 (Accumulator)
        x: X 索引寄存器
        y: Y 索引寄存器
        sp: 栈指针 (Stack Pointer), 复位值 0xFD
        pc: 程序计数器 (Program Counter)
        status: 状态寄存器 (Processor Status)
    """

    def __init__(self) -> None:
        self.a: int = 0
        self.x: int = 0
        self.y: int = 0
        self.sp: int = 0xFD
        self.pc: int = 0
        self.status: int = FLAG_U | FLAG_I

    def reset(self) -> None:
        """将所有寄存器恢复为初始值。

        与 __init__ 等价，但不创建新对象，方便 CPU 复位时复用。
        """
        self.a = 0
        self.x = 0
        self.y = 0
        self.sp = 0xFD
        self.pc = 0
        self.status = FLAG_U | FLAG_I

    def get_flag(self, flag: int) -> bool:
        """读取指定标志位。"""
        return bool(self.status & flag)

    def set_flag(self, flag: int, value: bool) -> None:
        """设置指定标志位。"""
        if value:
            self.status |= flag
        else:
            self.status &= ~flag

    def status_to_string(self) -> str:
        """返回状态寄存器的可读字符串表示，用于调试。

        格式示例: "N=0 V=1 U=1 B=0 D=0 I=1 Z=0 C=1"
        """
        flags = [
            ("N", FLAG_N),
            ("V", FLAG_V),
            ("U", FLAG_U),
            ("B", FLAG_B),
            ("D", FLAG_D),
            ("I", FLAG_I),
            ("Z", FLAG_Z),
            ("C", FLAG_C),
        ]
        return " ".join(
            f"{name}={1 if self.status & mask else 0}" for name, mask in flags
        )

    def __repr__(self) -> str:
        return (
            f"Registers(A={self.a:#04x}, X={self.x:#04x}, Y={self.y:#04x}, "
            f"SP={self.sp:#04x}, PC={self.pc:#06x}, "
            f"status={self.status:#04x} [{self.status_to_string()}])"
        )
