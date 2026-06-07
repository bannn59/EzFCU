"""CPU 包 - 6502 处理器模拟。

对外保持向后兼容的导入路径:
    from fc_emu.cpu import CPU, Registers
    from fc_emu.cpu import FLAG_C, VECTOR_RESET, ...
"""

from fc_emu.cpu.const import (
    FLAG_B,
    FLAG_C,
    FLAG_D,
    FLAG_I,
    FLAG_N,
    FLAG_U,
    FLAG_V,
    FLAG_Z,
    VECTOR_IRQ,
    VECTOR_NMI,
    VECTOR_RESET,
)
from fc_emu.cpu.cpu import CPU, OPCODE_TABLE
from fc_emu.cpu.register import Registers

__all__ = [
    "CPU",
    "OPCODE_TABLE",
    "Registers",
    "FLAG_B",
    "FLAG_C",
    "FLAG_D",
    "FLAG_I",
    "FLAG_N",
    "FLAG_U",
    "FLAG_V",
    "FLAG_Z",
    "VECTOR_IRQ",
    "VECTOR_NMI",
    "VECTOR_RESET",
]
