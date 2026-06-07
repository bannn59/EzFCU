"""6502 CPU 模拟器。

支持全部 56 条官方指令 + 常用非官方指令（LAX/SAX/DCP/ISB/SLO/SRE/RLA/RRA）。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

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
from fc_emu.cpu.register import Registers

if TYPE_CHECKING:
    from fc_emu.bus import Bus


# 地址模式类型
# "impl"  - 隐含/累加器（无操作数）
# "imm"   - 立即数
# "zp"    - 零页
# "zpx"   - 零页,X
# "zpy"   - 零页,Y
# "abs"   - 绝对
# "abx"   - 绝对,X
# "aby"   - 绝对,Y
# "ind"   - 间接 (JMP 专用)
# "izx"   - (间接,X)
# "izy"   - (间接),Y
# "rel"   - 相对（分支指令）
OPCODE_TABLE: list[tuple[str, str, int]] = [
    # 0x00-0x0F
    ("brk", "impl", 7),  # 0x00
    ("ora", "izx", 6),   # 0x01
    ("hlt", "impl", 2),  # 0x02 (非官方)
    ("slo", "izx", 8),   # 0x03 (非官方)
    ("nop", "zp", 3),    # 0x04 (非官方)
    ("ora", "zp", 3),    # 0x05
    ("asl", "zp", 5),    # 0x06
    ("slo", "zp", 5),    # 0x07 (非官方)
    ("php", "impl", 3),  # 0x08
    ("ora", "imm", 2),   # 0x09
    ("asl_a", "impl", 2),  # 0x0A
    ("anc", "imm", 2),   # 0x0B (非官方)
    ("nop", "abs", 4),   # 0x0C (非官方)
    ("ora", "abs", 4),   # 0x0D
    ("asl", "abs", 6),   # 0x0E
    ("slo", "abs", 6),   # 0x0F (非官方)
    # 0x10-0x1F
    ("bpl", "rel", 2),   # 0x10
    ("ora", "izy", 5),   # 0x11
    ("hlt", "impl", 2),  # 0x12 (非官方)
    ("slo", "izy", 8),   # 0x13 (非官方)
    ("nop", "zpx", 4),   # 0x14 (非官方)
    ("ora", "zpx", 4),   # 0x15
    ("asl", "zpx", 6),   # 0x16
    ("slo", "zpx", 6),   # 0x17 (非官方)
    ("clc", "impl", 2),  # 0x18
    ("ora", "aby", 4),   # 0x19
    ("nop", "impl", 2),  # 0x1A (非官方)
    ("slo", "aby", 7),   # 0x1B (非官方)
    ("nop", "abx", 4),   # 0x1C (非官方)
    ("ora", "abx", 4),   # 0x1D
    ("asl", "abx", 7),   # 0x1E
    ("slo", "abx", 7),   # 0x1F (非官方)
    # 0x20-0x2F
    ("jsr", "abs", 6),   # 0x20
    ("and", "izx", 6),   # 0x21
    ("hlt", "impl", 2),  # 0x22 (非官方)
    ("rla", "izx", 8),   # 0x23 (非官方)
    ("bit", "zp", 3),    # 0x24
    ("and", "zp", 3),    # 0x25
    ("rol", "zp", 5),    # 0x26
    ("rla", "zp", 5),    # 0x27 (非官方)
    ("plp", "impl", 4),  # 0x28
    ("and", "imm", 2),   # 0x29
    ("rol_a", "impl", 2),  # 0x2A
    ("anc", "imm", 2),   # 0x2B (非官方)
    ("bit", "abs", 4),   # 0x2C
    ("and", "abs", 4),   # 0x2D
    ("rol", "abs", 6),   # 0x2E
    ("rla", "abs", 6),   # 0x2F (非官方)
    # 0x30-0x3F
    ("bmi", "rel", 2),   # 0x30
    ("and", "izy", 5),   # 0x31
    ("hlt", "impl", 2),  # 0x32 (非官方)
    ("rla", "izy", 8),   # 0x33 (非官方)
    ("nop", "zpx", 4),   # 0x34 (非官方)
    ("and", "zpx", 4),   # 0x35
    ("rol", "zpx", 6),   # 0x36
    ("rla", "zpx", 6),   # 0x37 (非官方)
    ("sec", "impl", 2),  # 0x38
    ("and", "aby", 4),   # 0x39
    ("nop", "impl", 2),  # 0x3A (非官方)
    ("rla", "aby", 7),   # 0x3B (非官方)
    ("nop", "abx", 4),   # 0x3C (非官方)
    ("and", "abx", 4),   # 0x3D
    ("rol", "abx", 7),   # 0x3E
    ("rla", "abx", 7),   # 0x3F (非官方)
    # 0x40-0x4F
    ("rti", "impl", 6),  # 0x40
    ("eor", "izx", 6),   # 0x41
    ("hlt", "impl", 2),  # 0x42 (非官方)
    ("sre", "izx", 8),   # 0x43 (非官方)
    ("nop", "zp", 3),    # 0x44 (非官方)
    ("eor", "zp", 3),    # 0x45
    ("lsr", "zp", 5),    # 0x46
    ("sre", "zp", 5),    # 0x47 (非官方)
    ("pha", "impl", 3),  # 0x48
    ("eor", "imm", 2),   # 0x49
    ("lsr_a", "impl", 2),  # 0x4A
    ("alr", "imm", 2),   # 0x4B (非官方)
    ("jmp", "abs", 3),   # 0x4C
    ("eor", "abs", 4),   # 0x4D
    ("lsr", "abs", 6),   # 0x4E
    ("sre", "abs", 6),   # 0x4F (非官方)
    # 0x50-0x5F
    ("bvc", "rel", 2),   # 0x50
    ("eor", "izy", 5),   # 0x51
    ("hlt", "impl", 2),  # 0x52 (非官方)
    ("sre", "izy", 8),   # 0x53 (非官方)
    ("nop", "zpx", 4),   # 0x54 (非官方)
    ("eor", "zpx", 4),   # 0x55
    ("lsr", "zpx", 6),   # 0x56
    ("sre", "zpx", 6),   # 0x57 (非官方)
    ("cli", "impl", 2),  # 0x58
    ("eor", "aby", 4),   # 0x59
    ("nop", "impl", 2),  # 0x5A (非官方)
    ("sre", "aby", 7),   # 0x5B (非官方)
    ("nop", "abx", 4),   # 0x5C (非官方)
    ("eor", "abx", 4),   # 0x5D
    ("lsr", "abx", 7),   # 0x5E
    ("sre", "abx", 7),   # 0x5F (非官方)
    # 0x60-0x6F
    ("rts", "impl", 6),  # 0x60
    ("adc", "izx", 6),   # 0x61
    ("hlt", "impl", 2),  # 0x62 (非官方)
    ("rra", "izx", 8),   # 0x63 (非官方)
    ("nop", "zp", 3),    # 0x64 (非官方)
    ("adc", "zp", 3),    # 0x65
    ("ror", "zp", 5),    # 0x66
    ("rra", "zp", 5),    # 0x67 (非官方)
    ("pla", "impl", 4),  # 0x68
    ("adc", "imm", 2),   # 0x69
    ("ror_a", "impl", 2),  # 0x6A
    ("arr", "imm", 2),   # 0x6B (非官方)
    ("jmp", "ind", 5),   # 0x6C
    ("adc", "abs", 4),   # 0x6D
    ("ror", "abs", 6),   # 0x6E
    ("rra", "abs", 6),   # 0x6F (非官方)
    # 0x70-0x7F
    ("bvs", "rel", 2),   # 0x70
    ("adc", "izy", 5),   # 0x71
    ("hlt", "impl", 2),  # 0x72 (非官方)
    ("rra", "izy", 8),   # 0x73 (非官方)
    ("nop", "zpx", 4),   # 0x74 (非官方)
    ("adc", "zpx", 4),   # 0x75
    ("ror", "zpx", 6),   # 0x76
    ("rra", "zpx", 6),   # 0x77 (非官方)
    ("sei", "impl", 2),  # 0x78
    ("adc", "aby", 4),   # 0x79
    ("nop", "impl", 2),  # 0x7A (非官方)
    ("rra", "aby", 7),   # 0x7B (非官方)
    ("nop", "abx", 4),   # 0x7C (非官方)
    ("adc", "abx", 4),   # 0x7D
    ("ror", "abx", 7),   # 0x7E
    ("rra", "abx", 7),   # 0x7F (非官方)
    # 0x80-0x8F
    ("nop", "imm", 2),   # 0x80 (非官方)
    ("sta", "izx", 6),   # 0x81
    ("nop", "imm", 2),   # 0x82 (非官方)
    ("sax", "izx", 6),   # 0x83 (非官方)
    ("sty", "zp", 3),    # 0x84
    ("sta", "zp", 3),    # 0x85
    ("stx", "zp", 3),    # 0x86
    ("sax", "zp", 3),    # 0x87 (非官方)
    ("dey", "impl", 2),  # 0x88
    ("nop", "imm", 2),   # 0x89 (非官方)
    ("txa", "impl", 2),  # 0x8A
    ("xaa", "imm", 2),   # 0x8B (非官方)
    ("sty", "abs", 4),   # 0x8C
    ("sta", "abs", 4),   # 0x8D
    ("stx", "abs", 4),   # 0x8E
    ("sax", "abs", 4),   # 0x8F (非官方)
    # 0x90-0x9F
    ("bcc", "rel", 2),   # 0x90
    ("sta", "izy", 6),   # 0x91
    ("hlt", "impl", 2),  # 0x92 (非官方)
    ("ahx", "izy", 6),   # 0x93 (非官方)
    ("sty", "zpx", 4),   # 0x94
    ("sta", "zpx", 4),   # 0x95
    ("stx", "zpy", 4),   # 0x96
    ("sax", "zpy", 4),   # 0x97 (非官方)
    ("tya", "impl", 2),  # 0x98
    ("sta", "aby", 5),   # 0x99
    ("txs", "impl", 2),  # 0x9A
    ("tas", "aby", 5),   # 0x9B (非官方)
    ("shy", "abx", 5),   # 0x9C (非官方)
    ("sta", "abx", 5),   # 0x9D
    ("shx", "aby", 5),   # 0x9E (非官方)
    ("ahx", "aby", 5),   # 0x9F (非官方)
    # 0xA0-0xAF
    ("ldy", "imm", 2),   # 0xA0
    ("lda", "izx", 6),   # 0xA1
    ("ldx", "imm", 2),   # 0xA2
    ("lax", "izx", 6),   # 0xA3 (非官方)
    ("ldy", "zp", 3),    # 0xA4
    ("lda", "zp", 3),    # 0xA5
    ("ldx", "zp", 3),    # 0xA6
    ("lax", "zp", 3),    # 0xA7 (非官方)
    ("tay", "impl", 2),  # 0xA8
    ("lda", "imm", 2),   # 0xA9
    ("tax", "impl", 2),  # 0xAA
    ("lax", "imm", 2),   # 0xAB (非官方)
    ("ldy", "abs", 4),   # 0xAC
    ("lda", "abs", 4),   # 0xAD
    ("ldx", "abs", 4),   # 0xAE
    ("lax", "abs", 4),   # 0xAF (非官方)
    # 0xB0-0xBF
    ("bcs", "rel", 2),   # 0xB0
    ("lda", "izy", 5),   # 0xB1
    ("hlt", "impl", 2),  # 0xB2 (非官方)
    ("lax", "izy", 5),   # 0xB3 (非官方)
    ("ldy", "zpx", 4),   # 0xB4
    ("lda", "zpx", 4),   # 0xB5
    ("ldx", "zpy", 4),   # 0xB6
    ("lax", "zpy", 4),   # 0xB7 (非官方)
    ("clv", "impl", 2),  # 0xB8
    ("lda", "aby", 4),   # 0xB9
    ("tsx", "impl", 2),  # 0xBA
    ("las", "aby", 4),   # 0xBB (非官方)
    ("ldy", "abx", 4),   # 0xBC
    ("lda", "abx", 4),   # 0xBD
    ("ldx", "aby", 4),   # 0xBE
    ("lax", "aby", 4),   # 0xBF (非官方)
    # 0xC0-0xCF
    ("cpy", "imm", 2),   # 0xC0
    ("cmp", "izx", 6),   # 0xC1
    ("nop", "imm", 2),   # 0xC2 (非官方)
    ("dcp", "izx", 8),   # 0xC3 (非官方)
    ("cpy", "zp", 3),    # 0xC4
    ("cmp", "zp", 3),    # 0xC5
    ("dec", "zp", 5),    # 0xC6
    ("dcp", "zp", 5),    # 0xC7 (非官方)
    ("iny", "impl", 2),  # 0xC8
    ("cmp", "imm", 2),   # 0xC9
    ("dex", "impl", 2),  # 0xCA
    ("axs", "imm", 2),   # 0xCB (非官方)
    ("cpy", "abs", 4),   # 0xCC
    ("cmp", "abs", 4),   # 0xCD
    ("dec", "abs", 6),   # 0xCE
    ("dcp", "abs", 6),   # 0xCF (非官方)
    # 0xD0-0xDF
    ("bne", "rel", 2),   # 0xD0
    ("cmp", "izy", 5),   # 0xD1
    ("hlt", "impl", 2),  # 0xD2 (非官方)
    ("dcp", "izy", 8),   # 0xD3 (非官方)
    ("nop", "zpx", 4),   # 0xD4 (非官方)
    ("cmp", "zpx", 4),   # 0xD5
    ("dec", "zpx", 6),   # 0xD6
    ("dcp", "zpx", 6),   # 0xD7 (非官方)
    ("cld", "impl", 2),  # 0xD8
    ("cmp", "aby", 4),   # 0xD9
    ("nop", "impl", 2),  # 0xDA (非官方)
    ("dcp", "aby", 7),   # 0xDB (非官方)
    ("nop", "abx", 4),   # 0xDC (非官方)
    ("cmp", "abx", 4),   # 0xDD
    ("dec", "abx", 7),   # 0xDE
    ("dcp", "abx", 7),   # 0xDF (非官方)
    # 0xE0-0xEF
    ("cpx", "imm", 2),   # 0xE0
    ("sbc", "izx", 6),   # 0xE1
    ("nop", "imm", 2),   # 0xE2 (非官方)
    ("isb", "izx", 8),   # 0xE3 (非官方)
    ("cpx", "zp", 3),    # 0xE4
    ("sbc", "zp", 3),    # 0xE5
    ("inc", "zp", 5),    # 0xE6
    ("isb", "zp", 5),    # 0xE7 (非官方)
    ("inx", "impl", 2),  # 0xE8
    ("sbc", "imm", 2),   # 0xE9
    ("nop", "impl", 2),  # 0xEA
    ("sbc", "imm", 2),   # 0xEB (非官方，等同 0xE9)
    ("cpx", "abs", 4),   # 0xEC
    ("sbc", "abs", 4),   # 0xED
    ("inc", "abs", 6),   # 0xEE
    ("isb", "abs", 6),   # 0xEF (非官方)
    # 0xF0-0xFF
    ("beq", "rel", 2),   # 0xF0
    ("sbc", "izy", 5),   # 0xF1
    ("hlt", "impl", 2),  # 0xF2 (非官方)
    ("isb", "izy", 8),   # 0xF3 (非官方)
    ("nop", "zpx", 4),   # 0xF4 (非官方)
    ("sbc", "zpx", 4),   # 0xF5
    ("inc", "zpx", 6),   # 0xF6
    ("isb", "zpx", 6),   # 0xF7 (非官方)
    ("sed", "impl", 2),  # 0xF8
    ("sbc", "aby", 4),   # 0xF9
    ("nop", "impl", 2),  # 0xFA (非官方)
    ("isb", "aby", 7),   # 0xFB (非官方)
    ("nop", "abx", 4),   # 0xFC (非官方)
    ("sbc", "abx", 4),   # 0xFD
    ("inc", "abx", 7),   # 0xFE
    ("isb", "abx", 7),   # 0xFF (非官方)
]


class CPU:
    """6502 CPU 模拟器。"""

    def __init__(self) -> None:
        self.reg = Registers()
        self.bus: Bus | None = None
        self.cycles: int = 0
        self.halted: bool = False

        # 中断状态
        self.pending_nmi: bool = False
        self.pending_irq: bool = False

        # 构建指令分发表
        self._build_dispatch()

    def _build_dispatch(self) -> None:
        """构建指令分发函数表。"""
        dispatch = {
            "brk": self._op_brk, "ora": self._op_ora, "and": self._op_and,
            "eor": self._op_eor, "adc": self._op_adc, "sbc": self._op_sbc,
            "cmp": self._op_cmp, "cpx": self._op_cpx, "cpy": self._op_cpy,
            "lda": self._op_lda, "ldx": self._op_ldx, "ldy": self._op_ldy,
            "sta": self._op_sta, "stx": self._op_stx, "sty": self._op_sty,
            "tax": self._op_tax, "tay": self._op_tay, "txa": self._op_txa,
            "tya": self._op_tya, "txs": self._op_txs, "tsx": self._op_tsx,
            "pha": self._op_pha, "php": self._op_php, "pla": self._op_pla,
            "plp": self._op_plp,
            "asl_a": self._op_asl_a, "asl": self._op_asl,
            "lsr_a": self._op_lsr_a, "lsr": self._op_lsr,
            "rol_a": self._op_rol_a, "rol": self._op_rol,
            "ror_a": self._op_ror_a, "ror": self._op_ror,
            "inc": self._op_inc, "dec": self._op_dec,
            "inx": self._op_inx, "iny": self._op_iny,
            "dex": self._op_dex, "dey": self._op_dey,
            "bit": self._op_bit,
            "jmp": self._op_jmp, "jsr": self._op_jsr,
            "rts": self._op_rts, "rti": self._op_rti,
            "bcc": self._op_bcc, "bcs": self._op_bcs,
            "beq": self._op_beq, "bne": self._op_bne,
            "bmi": self._op_bmi, "bpl": self._op_bpl,
            "bvc": self._op_bvc, "bvs": self._op_bvs,
            "clc": self._op_clc, "cld": self._op_cld,
            "cli": self._op_cli, "clv": self._op_clv,
            "sec": self._op_sec, "sed": self._op_sed,
            "sei": self._op_sei,
            "nop": self._op_nop, "hlt": self._op_hlt,
            # 非官方指令
            "lax": self._op_lax, "sax": self._op_sax,
            "dcp": self._op_dcp, "isb": self._op_isb,
            "slo": self._op_slo, "sre": self._op_sre,
            "rla": self._op_rla, "rra": self._op_rra,
            "anc": self._op_anc, "alr": self._op_alr,
            "arr": self._op_arr, "axs": self._op_axs,
            "xaa": self._op_nop, "las": self._op_nop,
            "tas": self._op_nop, "shy": self._op_nop,
            "shx": self._op_nop, "ahx": self._op_nop,
        }
        self._dispatch = [
            (dispatch[name], mode, cycles)
            for name, mode, cycles in OPCODE_TABLE
        ]

    def connect_bus(self, bus: Bus) -> None:
        """连接系统总线。"""
        self.bus = bus

    def read(self, addr: int) -> int:
        """从总线读取一个字节。"""
        assert self.bus is not None
        return self.bus.cpu_read(addr)

    def write(self, addr: int, value: int) -> None:
        """向总线写入一个字节。"""
        assert self.bus is not None
        self.bus.cpu_write(addr, value)

    def reset(self) -> None:
        """CPU 复位。"""
        self.reg = Registers()
        lo = self.read(VECTOR_RESET)
        hi = self.read(VECTOR_RESET + 1)
        self.reg.pc = (hi << 8) | lo
        self.cycles = 0

    def nmi(self) -> None:
        """触发 NMI 中断。"""
        self.pending_nmi = True

    def irq(self) -> None:
        """触发 IRQ 中断（如果中断未被禁用）。"""
        self.pending_irq = True

    def push(self, value: int) -> None:
        """压栈。"""
        self.write(0x0100 + self.reg.sp, value & 0xFF)
        self.reg.sp = (self.reg.sp - 1) & 0xFF

    def pop(self) -> int:
        """出栈。"""
        self.reg.sp = (self.reg.sp + 1) & 0xFF
        return self.read(0x0100 + self.reg.sp)

    # ===== 读取操作数 =====

    def _read_imm(self) -> int:
        """读取立即数。"""
        val = self.read(self.reg.pc)
        self.reg.pc = (self.reg.pc + 1) & 0xFFFF
        return val

    def _read_word(self) -> int:
        """读取 16 位地址。"""
        lo = self.read(self.reg.pc)
        self.reg.pc = (self.reg.pc + 1) & 0xFFFF
        hi = self.read(self.reg.pc)
        self.reg.pc = (self.reg.pc + 1) & 0xFFFF
        return (hi << 8) | lo

    # ===== 地址模式（返回: (effective_address, extra_cycles)） =====

    def _am_zp(self) -> tuple[int, int]:
        addr = self._read_imm()
        return addr, 0

    def _am_zpx(self) -> tuple[int, int]:
        addr = (self._read_imm() + self.reg.x) & 0xFF
        return addr, 0

    def _am_zpy(self) -> tuple[int, int]:
        addr = (self._read_imm() + self.reg.y) & 0xFF
        return addr, 0

    def _am_abs(self) -> tuple[int, int]:
        addr = self._read_word()
        return addr, 0

    def _am_abx(self, check_page: bool = True) -> tuple[int, int]:
        base = self._read_word()
        addr = (base + self.reg.x) & 0xFFFF
        extra = 1 if check_page and (base & 0xFF00) != (addr & 0xFF00) else 0
        return addr, extra

    def _am_aby(self, check_page: bool = True) -> tuple[int, int]:
        base = self._read_word()
        addr = (base + self.reg.y) & 0xFFFF
        extra = 1 if check_page and (base & 0xFF00) != (addr & 0xFF00) else 0
        return addr, extra

    def _am_izx(self) -> tuple[int, int]:
        """(Indirect,X) — 先加 X 到零页地址，再读取间接地址。"""
        ptr = (self._read_imm() + self.reg.x) & 0xFF
        lo = self.read(ptr)
        hi = self.read((ptr + 1) & 0xFF)
        return (hi << 8) | lo, 0

    def _am_izy(self, check_page: bool = True) -> tuple[int, int]:
        """(Indirect),Y — 先读取零页间接地址，再加 Y。"""
        ptr = self._read_imm()
        lo = self.read(ptr)
        hi = self.read((ptr + 1) & 0xFF)
        base = (hi << 8) | lo
        addr = (base + self.reg.y) & 0xFFFF
        extra = 1 if check_page and (base & 0xFF00) != (addr & 0xFF00) else 0
        return addr, extra

    # ===== 标志位辅助 =====

    def _set_zn(self, value: int) -> None:
        """设置 Zero 和 Negative 标志。"""
        value &= 0xFF
        self.reg.set_flag(FLAG_Z, value == 0)
        self.reg.set_flag(FLAG_N, bool(value & 0x80))

    def _set_compare(self, reg_val: int, mem_val: int) -> None:
        """比较操作通用逻辑。"""
        result = (reg_val - mem_val) & 0x1FF
        self.reg.set_flag(FLAG_C, reg_val >= mem_val)
        self._set_zn(result & 0xFF)

    # ===== 指令实现 =====

    def _op_adc(self, addr: int) -> None:
        """ADC — 加法（带进位）。"""
        a = self.reg.a
        m = self.read(addr)
        c = 1 if self.reg.get_flag(FLAG_C) else 0
        result = a + m + c
        self.reg.set_flag(FLAG_C, result > 0xFF)
        self.reg.set_flag(FLAG_V, bool(~(a ^ m) & (a ^ result) & 0x80))
        self.reg.a = result & 0xFF
        self._set_zn(self.reg.a)

    def _op_sbc(self, addr: int) -> None:
        """SBC — 减法（带借位）。"""
        a = self.reg.a
        m = self.read(addr)
        c = 1 if self.reg.get_flag(FLAG_C) else 0
        result = a - m - (1 - c)
        self.reg.set_flag(FLAG_C, result >= 0)
        self.reg.set_flag(FLAG_V, bool((a ^ m) & (a ^ result) & 0x80))
        self.reg.a = result & 0xFF
        self._set_zn(self.reg.a)

    def _op_and(self, addr: int) -> None:
        """AND — 逻辑与。"""
        self.reg.a &= self.read(addr)
        self._set_zn(self.reg.a)

    def _op_ora(self, addr: int) -> None:
        """ORA — 逻辑或。"""
        self.reg.a |= self.read(addr)
        self._set_zn(self.reg.a)

    def _op_eor(self, addr: int) -> None:
        """EOR — 逻辑异或。"""
        self.reg.a ^= self.read(addr)
        self._set_zn(self.reg.a)

    def _op_cmp(self, addr: int) -> None:
        """CMP — 比较累加器。"""
        self._set_compare(self.reg.a, self.read(addr))

    def _op_cpx(self, addr: int) -> None:
        """CPX — 比较 X。"""
        self._set_compare(self.reg.x, self.read(addr))

    def _op_cpy(self, addr: int) -> None:
        """CPY — 比较 Y。"""
        self._set_compare(self.reg.y, self.read(addr))

    def _op_lda(self, addr: int) -> None:
        """LDA — 加载累加器。"""
        self.reg.a = self.read(addr)
        self._set_zn(self.reg.a)

    def _op_ldx(self, addr: int) -> None:
        """LDX — 加载 X。"""
        self.reg.x = self.read(addr)
        self._set_zn(self.reg.x)

    def _op_ldy(self, addr: int) -> None:
        """LDY — 加载 Y。"""
        self.reg.y = self.read(addr)
        self._set_zn(self.reg.y)

    def _op_sta(self, addr: int) -> None:
        """STA — 存储累加器。"""
        self.write(addr, self.reg.a)

    def _op_stx(self, addr: int) -> None:
        """STX — 存储 X。"""
        self.write(addr, self.reg.x)

    def _op_sty(self, addr: int) -> None:
        """STY — 存储 Y。"""
        self.write(addr, self.reg.y)

    def _op_tax(self, _: int) -> None:
        """TAX — 累加器传 X。"""
        self.reg.x = self.reg.a
        self._set_zn(self.reg.x)

    def _op_tay(self, _: int) -> None:
        """TAY — 累加器传 Y。"""
        self.reg.y = self.reg.a
        self._set_zn(self.reg.y)

    def _op_txa(self, _: int) -> None:
        """TXA — X 传累加器。"""
        self.reg.a = self.reg.x
        self._set_zn(self.reg.a)

    def _op_tya(self, _: int) -> None:
        """TYA — Y 传累加器。"""
        self.reg.a = self.reg.y
        self._set_zn(self.reg.a)

    def _op_txs(self, _: int) -> None:
        """TXS — X 传栈指针。"""
        self.reg.sp = self.reg.x

    def _op_tsx(self, _: int) -> None:
        """TSX — 栈指针传 X。"""
        self.reg.x = self.reg.sp
        self._set_zn(self.reg.x)

    def _op_pha(self, _: int) -> None:
        """PHA — 累加器压栈。"""
        self.push(self.reg.a)

    def _op_php(self, _: int) -> None:
        """PHP — 状态压栈（设置 B 和 U 标志）。"""
        self.push(self.reg.status | FLAG_B | FLAG_U)

    def _op_pla(self, _: int) -> None:
        """PLA — 出栈到累加器。"""
        self.reg.a = self.pop()
        self._set_zn(self.reg.a)

    def _op_plp(self, _: int) -> None:
        """PLP — 出栈到状态（保留 B 和 U）。"""
        self.reg.status = (self.pop() | FLAG_U) & ~FLAG_B

    # ---- 移位/循环 ----

    def _op_asl_a(self, _: int) -> None:
        """ASL A — 累加器左移。"""
        self.reg.set_flag(FLAG_C, bool(self.reg.a & 0x80))
        self.reg.a = (self.reg.a << 1) & 0xFF
        self._set_zn(self.reg.a)

    def _op_asl(self, addr: int) -> None:
        """ASL — 内存左移。"""
        val = self.read(addr)
        self.write(addr, val)  # RMW: 先写回原值
        self.reg.set_flag(FLAG_C, bool(val & 0x80))
        val = (val << 1) & 0xFF
        self.write(addr, val)
        self._set_zn(val)

    def _op_lsr_a(self, _: int) -> None:
        """LSR A — 累加器右移。"""
        self.reg.set_flag(FLAG_C, bool(self.reg.a & 0x01))
        self.reg.a >>= 1
        self._set_zn(self.reg.a)

    def _op_lsr(self, addr: int) -> None:
        """LSR — 内存右移。"""
        val = self.read(addr)
        self.write(addr, val)
        self.reg.set_flag(FLAG_C, bool(val & 0x01))
        val >>= 1
        self.write(addr, val)
        self._set_zn(val)

    def _op_rol_a(self, _: int) -> None:
        """ROL A — 累加器循环左移。"""
        old_c = self.reg.get_flag(FLAG_C)
        self.reg.set_flag(FLAG_C, bool(self.reg.a & 0x80))
        self.reg.a = ((self.reg.a << 1) | (1 if old_c else 0)) & 0xFF
        self._set_zn(self.reg.a)

    def _op_rol(self, addr: int) -> None:
        """ROL — 内存循环左移。"""
        val = self.read(addr)
        self.write(addr, val)
        old_c = self.reg.get_flag(FLAG_C)
        self.reg.set_flag(FLAG_C, bool(val & 0x80))
        val = ((val << 1) | (1 if old_c else 0)) & 0xFF
        self.write(addr, val)
        self._set_zn(val)

    def _op_ror_a(self, _: int) -> None:
        """ROR A — 累加器循环右移。"""
        old_c = self.reg.get_flag(FLAG_C)
        self.reg.set_flag(FLAG_C, bool(self.reg.a & 0x01))
        self.reg.a = (self.reg.a >> 1) | (0x80 if old_c else 0)
        self._set_zn(self.reg.a)

    def _op_ror(self, addr: int) -> None:
        """ROR — 内存循环右移。"""
        val = self.read(addr)
        self.write(addr, val)
        old_c = self.reg.get_flag(FLAG_C)
        self.reg.set_flag(FLAG_C, bool(val & 0x01))
        val = (val >> 1) | (0x80 if old_c else 0)
        self.write(addr, val)
        self._set_zn(val)

    # ---- 增减 ----

    def _op_inc(self, addr: int) -> None:
        """INC — 内存递增。"""
        val = (self.read(addr) + 1) & 0xFF
        self.write(addr, val)
        self._set_zn(val)

    def _op_dec(self, addr: int) -> None:
        """DEC — 内存递减。"""
        val = (self.read(addr) - 1) & 0xFF
        self.write(addr, val)
        self._set_zn(val)

    def _op_inx(self, _: int) -> None:
        """INX — X 递增。"""
        self.reg.x = (self.reg.x + 1) & 0xFF
        self._set_zn(self.reg.x)

    def _op_iny(self, _: int) -> None:
        """INY — Y 递增。"""
        self.reg.y = (self.reg.y + 1) & 0xFF
        self._set_zn(self.reg.y)

    def _op_dex(self, _: int) -> None:
        """DEX — X 递减。"""
        self.reg.x = (self.reg.x - 1) & 0xFF
        self._set_zn(self.reg.x)

    def _op_dey(self, _: int) -> None:
        """DEY — Y 递减。"""
        self.reg.y = (self.reg.y - 1) & 0xFF
        self._set_zn(self.reg.y)

    # ---- 位测试 ----

    def _op_bit(self, addr: int) -> None:
        """BIT — 位测试。"""
        val = self.read(addr)
        self.reg.set_flag(FLAG_Z, (self.reg.a & val) == 0)
        self.reg.set_flag(FLAG_V, bool(val & 0x40))
        self.reg.set_flag(FLAG_N, bool(val & 0x80))

    # ---- 跳转 ----

    def _op_jmp(self, addr: int) -> None:
        """JMP — 跳转。"""
        self.reg.pc = addr

    def _op_jsr(self, addr: int) -> None:
        """JSR — 跳转到子程序。"""
        ret = (self.reg.pc - 1) & 0xFFFF
        self.push((ret >> 8) & 0xFF)
        self.push(ret & 0xFF)
        self.reg.pc = addr

    def _op_rts(self, _: int) -> None:
        """RTS — 从子程序返回。"""
        lo = self.pop()
        hi = self.pop()
        self.reg.pc = ((hi << 8) | lo) + 1

    def _op_rti(self, _: int) -> None:
        """RTI — 从中断返回。"""
        self.reg.status = (self.pop() | FLAG_U) & ~FLAG_B
        lo = self.pop()
        hi = self.pop()
        self.reg.pc = (hi << 8) | lo

    # ---- 分支 ----

    def _branch(self, condition: bool) -> int:
        """分支通用逻辑，返回额外周期数。"""
        offset = self._read_imm()
        if offset >= 0x80:
            offset -= 256  # 转为有符号
        if not condition:
            return 0
        old_pc = self.reg.pc
        self.reg.pc = (self.reg.pc + offset) & 0xFFFF
        extra = 1
        if (old_pc & 0xFF00) != (self.reg.pc & 0xFF00):
            extra += 1
        return extra

    def _op_bcc(self, _: int) -> None:
        self.extra_cycles = self._branch(not self.reg.get_flag(FLAG_C))

    def _op_bcs(self, _: int) -> None:
        self.extra_cycles = self._branch(self.reg.get_flag(FLAG_C))

    def _op_beq(self, _: int) -> None:
        self.extra_cycles = self._branch(self.reg.get_flag(FLAG_Z))

    def _op_bne(self, _: int) -> None:
        self.extra_cycles = self._branch(not self.reg.get_flag(FLAG_Z))

    def _op_bmi(self, _: int) -> None:
        self.extra_cycles = self._branch(self.reg.get_flag(FLAG_N))

    def _op_bpl(self, _: int) -> None:
        self.extra_cycles = self._branch(not self.reg.get_flag(FLAG_N))

    def _op_bvc(self, _: int) -> None:
        self.extra_cycles = self._branch(not self.reg.get_flag(FLAG_V))

    def _op_bvs(self, _: int) -> None:
        self.extra_cycles = self._branch(self.reg.get_flag(FLAG_V))

    # ---- 标志 ----

    def _op_clc(self, _: int) -> None:
        self.reg.set_flag(FLAG_C, False)

    def _op_cld(self, _: int) -> None:
        self.reg.set_flag(FLAG_D, False)

    def _op_cli(self, _: int) -> None:
        self.reg.set_flag(FLAG_I, False)

    def _op_clv(self, _: int) -> None:
        self.reg.set_flag(FLAG_V, False)

    def _op_sec(self, _: int) -> None:
        self.reg.set_flag(FLAG_C, True)

    def _op_sed(self, _: int) -> None:
        self.reg.set_flag(FLAG_D, True)

    def _op_sei(self, _: int) -> None:
        self.reg.set_flag(FLAG_I, True)

    # ---- 特殊 ----

    def _op_brk(self, _: int) -> None:
        """BRK — 软件中断。"""
        self.reg.pc = (self.reg.pc + 1) & 0xFFFF
        self.push((self.reg.pc >> 8) & 0xFF)
        self.push(self.reg.pc & 0xFF)
        self.push(self.reg.status | FLAG_B | FLAG_U)
        self.reg.set_flag(FLAG_I, True)
        lo = self.read(VECTOR_IRQ)
        hi = self.read(VECTOR_IRQ + 1)
        self.reg.pc = (hi << 8) | lo

    def _op_nop(self, _: int) -> None:
        """NOP — 空操作。"""
        pass

    def _op_hlt(self, _: int) -> None:
        """HLT — 非官方停机指令。"""
        self.halted = True

    # ---- 非官方指令 ----

    def _op_lax(self, addr: int) -> None:
        """LAX — LDA + TAX。"""
        self.reg.a = self.read(addr)
        self.reg.x = self.reg.a
        self._set_zn(self.reg.a)

    def _op_sax(self, addr: int) -> None:
        """SAX — 存储 A & X。"""
        self.write(addr, self.reg.a & self.reg.x)

    def _op_dcp(self, addr: int) -> None:
        """DCP — DEC + CMP。"""
        val = (self.read(addr) - 1) & 0xFF
        self.write(addr, val)
        self._set_compare(self.reg.a, val)

    def _op_isb(self, addr: int) -> None:
        """ISB — INC + SBC。"""
        val = (self.read(addr) + 1) & 0xFF
        self.write(addr, val)
        a = self.reg.a
        c = 1 if self.reg.get_flag(FLAG_C) else 0
        result = a - val - (1 - c)
        self.reg.set_flag(FLAG_C, result >= 0)
        self.reg.set_flag(FLAG_V, bool((a ^ val) & (a ^ result) & 0x80))
        self.reg.a = result & 0xFF
        self._set_zn(self.reg.a)

    def _op_slo(self, addr: int) -> None:
        """SLO — ASL + ORA。"""
        val = self.read(addr)
        self.write(addr, val)
        self.reg.set_flag(FLAG_C, bool(val & 0x80))
        val = (val << 1) & 0xFF
        self.write(addr, val)
        self.reg.a |= val
        self._set_zn(self.reg.a)

    def _op_sre(self, addr: int) -> None:
        """SRE — LSR + EOR。"""
        val = self.read(addr)
        self.write(addr, val)
        self.reg.set_flag(FLAG_C, bool(val & 0x01))
        val >>= 1
        self.write(addr, val)
        self.reg.a ^= val
        self._set_zn(self.reg.a)

    def _op_rla(self, addr: int) -> None:
        """RLA — ROL + AND。"""
        val = self.read(addr)
        self.write(addr, val)
        old_c = self.reg.get_flag(FLAG_C)
        self.reg.set_flag(FLAG_C, bool(val & 0x80))
        val = ((val << 1) | (1 if old_c else 0)) & 0xFF
        self.write(addr, val)
        self.reg.a &= val
        self._set_zn(self.reg.a)

    def _op_rra(self, addr: int) -> None:
        """RRA — ROR + ADC。"""
        val = self.read(addr)
        self.write(addr, val)
        old_c = self.reg.get_flag(FLAG_C)
        self.reg.set_flag(FLAG_C, bool(val & 0x01))
        val = (val >> 1) | (0x80 if old_c else 0)
        self.write(addr, val)
        a = self.reg.a
        c = 1 if self.reg.get_flag(FLAG_C) else 0
        result = a + val + c
        self.reg.set_flag(FLAG_C, result > 0xFF)
        self.reg.set_flag(FLAG_V, bool(~(a ^ val) & (a ^ result) & 0x80))
        self.reg.a = result & 0xFF
        self._set_zn(self.reg.a)

    def _op_anc(self, addr: int) -> None:
        """ANC — AND + 复制 N 到 C。"""
        self.reg.a &= self.read(addr)
        self._set_zn(self.reg.a)
        self.reg.set_flag(FLAG_C, bool(self.reg.a & 0x80))

    def _op_alr(self, addr: int) -> None:
        """ALR — AND + LSR。"""
        self.reg.a &= self.read(addr)
        self.reg.set_flag(FLAG_C, bool(self.reg.a & 0x01))
        self.reg.a >>= 1
        self._set_zn(self.reg.a)

    def _op_arr(self, addr: int) -> None:
        """ARR — AND + ROR (特殊标志行为)。"""
        self.reg.a &= self.read(addr)
        c = 1 if self.reg.get_flag(FLAG_C) else 0
        self.reg.a = (self.reg.a >> 1) | (0x80 if c else 0)
        self._set_zn(self.reg.a)
        bit5 = bool(self.reg.a & 0x20)
        bit6 = bool(self.reg.a & 0x40)
        self.reg.set_flag(FLAG_C, bit6)
        self.reg.set_flag(FLAG_V, bit5 ^ bit6)

    def _op_axs(self, addr: int) -> None:
        """AXS — (A & X) - imm -> X。"""
        val = self.read(addr)
        ax = self.reg.a & self.reg.x
        result = ax - val
        self.reg.set_flag(FLAG_C, result >= 0)
        self.reg.x = result & 0xFF
        self._set_zn(self.reg.x)

    # 写指令检查用到的非官方存根（实际行为为 NOP）
    _op_shy = _op_nop
    _op_shx = _op_nop
    _op_ahx = _op_nop
    _op_tas = _op_nop

    # ===== 中断处理 =====

    def _handle_interrupt(self, vector: int, set_b: bool) -> None:
        """处理中断/复位序列。"""
        if set_b:
            self.push((self.reg.pc >> 8) & 0xFF)
            self.push(self.reg.pc & 0xFF)
            self.push(self.reg.status | FLAG_B | FLAG_U)
        else:
            self.push((self.reg.pc >> 8) & 0xFF)
            self.push(self.reg.pc & 0xFF)
            self.push((self.reg.status | FLAG_U) & ~FLAG_B)
        self.reg.set_flag(FLAG_I, True)
        lo = self.read(vector)
        hi = self.read(vector + 1)
        self.reg.pc = (hi << 8) | lo

    # ===== 主执行循环 =====

    def tick(self) -> int:
        """执行一个 CPU 指令，返回消耗的 cycle 数。"""
        consumed: int

        # 处理中断（优先级: NMI > IRQ）
        if self.pending_nmi:
            self.pending_nmi = False
            self._handle_interrupt(VECTOR_NMI, set_b=False)
            return 7
        if self.pending_irq and not self.reg.get_flag(FLAG_I):
            self.pending_irq = False
            self._handle_interrupt(VECTOR_IRQ, set_b=False)
            return 7

        # 读取 opcode
        opcode = self.read(self.reg.pc)
        self.reg.pc = (self.reg.pc + 1) & 0xFFFF

        # 解码指令
        fn, mode, cycles = self._dispatch[opcode]
        self.extra_cycles = 0

        # 根据地址模式解析操作数/地址
        addr: int = 0
        if mode == "impl":
            pass
        elif mode == "imm":
            addr = self.reg.pc
            self.reg.pc = (self.reg.pc + 1) & 0xFFFF
        elif mode == "zp":
            addr, _ = self._am_zp()
        elif mode == "zpx":
            addr, _ = self._am_zpx()
        elif mode == "zpy":
            addr, _ = self._am_zpy()
        elif mode == "abs":
            addr, _ = self._am_abs()
        elif mode == "abx":
            # 写指令的 +1 已在 OPCODE_TABLE 中体现
            addr, extra = self._am_abx(check_page=True)
            cycles += extra
        elif mode == "aby":
            addr, extra = self._am_aby(check_page=True)
            cycles += extra
        elif mode == "ind":
            # JMP (indirect) — 有 6502 页面跨越 bug
            ptr = self._read_word()
            lo = self.read(ptr)
            hi_addr = (ptr & 0xFF00) | ((ptr + 1) & 0x00FF)
            hi = self.read(hi_addr)
            addr = (hi << 8) | lo
        elif mode == "izx":
            addr, _ = self._am_izx()
        elif mode == "izy":
            addr, extra = self._am_izy(check_page=True)
            cycles += extra
        elif mode == "rel":
            pass  # 分支指令自行处理操作数

        # 执行指令
        fn(addr)

        consumed = cycles + self.extra_cycles
        self.cycles += consumed
        return consumed
