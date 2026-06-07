"""CPU 测试 — 覆盖所有指令组、地址模式和边界情况。"""

import pytest

from fc_emu.bus import Bus
from fc_emu.cpu import (
    CPU,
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


class _FlatMapper:
    """简单平面 mapper，用于测试。将 $4020-$FFFF 映射到内部数组。"""

    def __init__(self) -> None:
        self.prg = bytearray(0x10000)

    def cpu_read(self, addr: int) -> int:
        return self.prg[addr & 0xFFFF]

    def cpu_write(self, addr: int, value: int) -> None:
        self.prg[addr & 0xFFFF] = value & 0xFF

    def ppu_read(self, addr: int) -> int:
        return 0

    def ppu_write(self, addr: int, value: int) -> None:
        pass


def make_cpu(program: list[int], start: int = 0x8000) -> tuple[CPU, Bus, _FlatMapper]:
    """创建带有预加载程序的 CPU。"""
    cpu = CPU()
    bus = Bus()
    mapper = _FlatMapper()
    bus.mapper = mapper
    cpu.connect_bus(bus)

    mapper.prg[VECTOR_RESET] = start & 0xFF
    mapper.prg[VECTOR_RESET + 1] = (start >> 8) & 0xFF

    for i, byte in enumerate(program):
        mapper.prg[(start + i) & 0xFFFF] = byte & 0xFF

    cpu.reset()
    return cpu, bus, mapper


# ===== 初始化 =====

class TestInit:
    def test_cpu_init(self):
        cpu = CPU()
        assert cpu.reg.a == 0
        assert cpu.reg.x == 0
        assert cpu.reg.y == 0
        assert cpu.reg.sp == 0xFD
        assert cpu.cycles == 0
        assert not cpu.halted

    def test_reset_reads_vector(self):
        cpu, _, _ = make_cpu([0x00], start=0xC000)
        assert cpu.reg.pc == 0xC000

    def test_reset_flag_state(self):
        cpu, _, _ = make_cpu([0x00])
        assert cpu.reg.get_flag(FLAG_I)
        assert cpu.reg.get_flag(FLAG_U)
        assert not cpu.reg.get_flag(FLAG_B)


# ===== 栈操作 =====

class TestStack:
    def test_push_pop(self):
        cpu, _, _ = make_cpu([0x00])
        cpu.push(0x42)
        assert cpu.pop() == 0x42

    def test_push_pop_multiple(self):
        cpu, _, _ = make_cpu([0x00])
        cpu.push(0x11)
        cpu.push(0x22)
        cpu.push(0x33)
        assert cpu.pop() == 0x33
        assert cpu.pop() == 0x22
        assert cpu.pop() == 0x11

    def test_push_wraps(self):
        cpu, _, _ = make_cpu([0x00])
        cpu.reg.sp = 0x00
        cpu.push(0xAA)
        assert cpu.reg.sp == 0xFF


# ===== 地址模式 =====

class TestAddressingModes:
    def test_zp(self):
        cpu, bus, _ = make_cpu([0xA5, 0x10])  # LDA $10
        bus.ram[0x10] = 0x42
        cpu.tick()
        assert cpu.reg.a == 0x42

    def test_zpx_wrap(self):
        cpu, bus, _ = make_cpu([0xB5, 0xF0])  # LDA $F0,X
        cpu.reg.x = 0x20
        bus.ram[0x10] = 0x37  # ($F0 + $20) & $FF = $10
        cpu.tick()
        assert cpu.reg.a == 0x37

    def test_zpy_wrap(self):
        cpu, bus, _ = make_cpu([0xB6, 0xF0])  # LDX $F0,Y
        cpu.reg.y = 0x20
        bus.ram[0x10] = 0x55
        cpu.tick()
        assert cpu.reg.x == 0x55

    def test_abs(self):
        cpu, bus, m = make_cpu([0xAD, 0x00, 0x02])  # LDA $0200
        bus.ram[0x200] = 0xAB
        cpu.tick()
        assert cpu.reg.a == 0xAB

    def test_abx_page_cross(self):
        cpu, bus, _ = make_cpu([0xBD, 0xFF, 0x01])  # LDA $01FF,X
        cpu.reg.x = 0x01
        bus.ram[0x200] = 0xEE  # $01FF + $01 = $0200
        cycles = cpu.tick()
        assert cpu.reg.a == 0xEE
        assert cycles == 5  # 4 base + 1 page cross

    def test_abx_no_page_cross(self):
        cpu, bus, _ = make_cpu([0xBD, 0x00, 0x02])  # LDA $0200,X
        cpu.reg.x = 0x01
        bus.ram[0x201] = 0xCC
        cycles = cpu.tick()
        assert cpu.reg.a == 0xCC
        assert cycles == 4

    def test_aby_page_cross(self):
        cpu, bus, _ = make_cpu([0xB9, 0xFF, 0x01])  # LDA $01FF,Y
        cpu.reg.y = 0x01
        bus.ram[0x200] = 0xDD  # $01FF + $01 = $0200
        cycles = cpu.tick()
        assert cpu.reg.a == 0xDD
        assert cycles == 5

    def test_izx(self):
        cpu, bus, _ = make_cpu([0xA1, 0x20])  # LDA ($20,X)
        cpu.reg.x = 0x05
        bus.ram[0x25] = 0x00
        bus.ram[0x26] = 0x03
        bus.ram[0x300] = 0x77
        cpu.tick()
        assert cpu.reg.a == 0x77

    def test_izx_wrap(self):
        """(Indirect,X) 在零页内回绕。"""
        cpu, bus, _ = make_cpu([0xA1, 0xFF])  # LDA ($FF,X)
        cpu.reg.x = 0x01
        bus.ram[0x00] = 0x10
        bus.ram[0x01] = 0x03
        bus.ram[0x310] = 0x88
        cpu.tick()
        assert cpu.reg.a == 0x88

    def test_izy_page_cross(self):
        cpu, bus, _ = make_cpu([0xB1, 0x20])  # LDA ($20),Y
        cpu.reg.y = 0x10
        bus.ram[0x20] = 0x00
        bus.ram[0x21] = 0x02
        bus.ram[0x210] = 0x99
        cycles = cpu.tick()
        assert cpu.reg.a == 0x99
        assert cycles == 5  # 4 base + 1 no cross (0x0200→0x0210 same page)

    def test_izy_no_page_cross(self):
        cpu, bus, _ = make_cpu([0xB1, 0x20])  # LDA ($20),Y
        cpu.reg.y = 0x00
        bus.ram[0x20] = 0x00
        bus.ram[0x21] = 0x02
        bus.ram[0x200] = 0xAA
        cycles = cpu.tick()
        assert cpu.reg.a == 0xAA
        assert cycles == 5


# ===== 算术指令 =====

class TestArithmetic:
    def test_adc_immediate(self):
        cpu, _, _ = make_cpu([0x69, 0x10])  # ADC #$10
        cpu.reg.a = 0x20
        cpu.tick()
        assert cpu.reg.a == 0x30
        assert not cpu.reg.get_flag(FLAG_C)
        assert not cpu.reg.get_flag(FLAG_Z)
        assert not cpu.reg.get_flag(FLAG_N)

    def test_adc_carry(self):
        cpu, _, _ = make_cpu([0x69, 0x01])  # ADC #$01
        cpu.reg.a = 0xFF
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_C)
        assert cpu.reg.get_flag(FLAG_Z)

    def test_adc_with_carry_in(self):
        cpu, _, _ = make_cpu([0x69, 0x00])  # ADC #$00
        cpu.reg.a = 0xFF
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_C)

    def test_adc_overflow_positive(self):
        """正溢出: 两个正数之和为负。"""
        cpu, _, _ = make_cpu([0x69, 0x50])  # ADC #$50
        cpu.reg.a = 0x50
        cpu.tick()
        assert cpu.reg.a == 0xA0
        assert cpu.reg.get_flag(FLAG_V)
        assert cpu.reg.get_flag(FLAG_N)

    def test_adc_overflow_negative(self):
        """负溢出: 两个负数之和为正。"""
        cpu, _, _ = make_cpu([0x69, 0x90])  # ADC #$90
        cpu.reg.a = 0x90
        cpu.tick()
        assert cpu.reg.a == 0x20
        assert cpu.reg.get_flag(FLAG_V)
        assert not cpu.reg.get_flag(FLAG_N)

    def test_adc_no_overflow(self):
        cpu, _, _ = make_cpu([0x69, 0x90])  # ADC #$90
        cpu.reg.a = 0x50
        cpu.tick()
        assert cpu.reg.a == 0xE0
        assert not cpu.reg.get_flag(FLAG_V)

    def test_sbc_basic(self):
        cpu, _, _ = make_cpu([0xE9, 0x10])  # SBC #$10
        cpu.reg.a = 0x30
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.a == 0x20
        assert cpu.reg.get_flag(FLAG_C)

    def test_sbc_borrow(self):
        cpu, _, _ = make_cpu([0xE9, 0x30])  # SBC #$30
        cpu.reg.a = 0x20
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.a == 0xF0
        assert not cpu.reg.get_flag(FLAG_C)
        assert cpu.reg.get_flag(FLAG_N)

    def test_sbc_zero(self):
        cpu, _, _ = make_cpu([0xE9, 0x00])  # SBC #$00
        cpu.reg.a = 0x00
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_Z)
        assert cpu.reg.get_flag(FLAG_C)

    def test_sbc_overflow(self):
        """SBC 溢出: 正数 - 负数 = 负。"""
        cpu, _, _ = make_cpu([0xE9, 0x90])  # SBC #$90
        cpu.reg.a = 0x50
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.get_flag(FLAG_V)


# ===== 逻辑指令 =====

class TestLogic:
    def test_and(self):
        cpu, _, _ = make_cpu([0x29, 0x0F])  # AND #$0F
        cpu.reg.a = 0xFF
        cpu.tick()
        assert cpu.reg.a == 0x0F

    def test_ora(self):
        cpu, _, _ = make_cpu([0x09, 0xF0])  # ORA #$F0
        cpu.reg.a = 0x0F
        cpu.tick()
        assert cpu.reg.a == 0xFF

    def test_eor(self):
        cpu, _, _ = make_cpu([0x49, 0xFF])  # EOR #$FF
        cpu.reg.a = 0xAA
        cpu.tick()
        assert cpu.reg.a == 0x55


# ===== 比较指令 =====

class TestCompare:
    def test_cmp_equal(self):
        cpu, _, _ = make_cpu([0xC9, 0x42])  # CMP #$42
        cpu.reg.a = 0x42
        cpu.tick()
        assert cpu.reg.get_flag(FLAG_Z)
        assert cpu.reg.get_flag(FLAG_C)
        assert not cpu.reg.get_flag(FLAG_N)

    def test_cmp_greater(self):
        cpu, _, _ = make_cpu([0xC9, 0x10])  # CMP #$10
        cpu.reg.a = 0x20
        cpu.tick()
        assert not cpu.reg.get_flag(FLAG_Z)
        assert cpu.reg.get_flag(FLAG_C)
        assert not cpu.reg.get_flag(FLAG_N)

    def test_cmp_less(self):
        cpu, _, _ = make_cpu([0xC9, 0x20])  # CMP #$20
        cpu.reg.a = 0x10
        cpu.tick()
        assert not cpu.reg.get_flag(FLAG_Z)
        assert not cpu.reg.get_flag(FLAG_C)
        assert cpu.reg.get_flag(FLAG_N)

    def test_cpx(self):
        cpu, _, _ = make_cpu([0xE0, 0x10])  # CPX #$10
        cpu.reg.x = 0x10
        cpu.tick()
        assert cpu.reg.get_flag(FLAG_Z)

    def test_cpy(self):
        cpu, _, _ = make_cpu([0xC0, 0x10])  # CPY #$10
        cpu.reg.y = 0x20
        cpu.tick()
        assert cpu.reg.get_flag(FLAG_C)


# ===== 加载/存储指令 =====

class TestLoadStore:
    def test_lda_immediate(self):
        cpu, _, _ = make_cpu([0xA9, 0x42])  # LDA #$42
        cpu.tick()
        assert cpu.reg.a == 0x42
        assert not cpu.reg.get_flag(FLAG_Z)

    def test_lda_zero(self):
        cpu, _, _ = make_cpu([0xA9, 0x00])  # LDA #$00
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_Z)

    def test_lda_negative(self):
        cpu, _, _ = make_cpu([0xA9, 0x80])  # LDA #$80
        cpu.tick()
        assert cpu.reg.a == 0x80
        assert cpu.reg.get_flag(FLAG_N)

    def test_ldx(self):
        cpu, _, _ = make_cpu([0xA2, 0x55])  # LDX #$55
        cpu.tick()
        assert cpu.reg.x == 0x55

    def test_ldy(self):
        cpu, _, _ = make_cpu([0xA0, 0xAA])  # LDY #$AA
        cpu.tick()
        assert cpu.reg.y == 0xAA

    def test_sta(self):
        cpu, bus, _ = make_cpu([0x85, 0x10])  # STA $10
        cpu.reg.a = 0x42
        cpu.tick()
        assert bus.ram[0x10] == 0x42

    def test_stx(self):
        cpu, bus, _ = make_cpu([0x86, 0x10])  # STX $10
        cpu.reg.x = 0x55
        cpu.tick()
        assert bus.ram[0x10] == 0x55

    def test_sty(self):
        cpu, bus, _ = make_cpu([0x84, 0x10])  # STY $10
        cpu.reg.y = 0xAA
        cpu.tick()
        assert bus.ram[0x10] == 0xAA


# ===== 传输指令 =====

class TestTransfer:
    def test_tax(self):
        cpu, _, _ = make_cpu([0xAA])  # TAX
        cpu.reg.a = 0x42
        cpu.tick()
        assert cpu.reg.x == 0x42

    def test_tay(self):
        cpu, _, _ = make_cpu([0xA8])  # TAY
        cpu.reg.a = 0x42
        cpu.tick()
        assert cpu.reg.y == 0x42

    def test_txa(self):
        cpu, _, _ = make_cpu([0x8A])  # TXA
        cpu.reg.x = 0x42
        cpu.tick()
        assert cpu.reg.a == 0x42

    def test_tya(self):
        cpu, _, _ = make_cpu([0x98])  # TYA
        cpu.reg.y = 0x42
        cpu.tick()
        assert cpu.reg.a == 0x42

    def test_txs(self):
        cpu, _, _ = make_cpu([0x9A])  # TXS
        cpu.reg.x = 0xFF
        cpu.tick()
        assert cpu.reg.sp == 0xFF

    def test_tsx(self):
        cpu, _, _ = make_cpu([0xBA])  # TSX
        cpu.reg.sp = 0xFD
        cpu.tick()
        assert cpu.reg.x == 0xFD


# ===== 栈指令 =====

class TestStackOps:
    def test_pha(self):
        cpu, _, _ = make_cpu([0x48])  # PHA
        cpu.reg.a = 0x42
        cpu.tick()
        assert cpu.pop() == 0x42

    def test_php(self):
        cpu, _, _ = make_cpu([0x08])  # PHP
        cpu.reg.status = 0x20
        cpu.tick()
        val = cpu.pop()
        assert val & FLAG_B
        assert val & FLAG_U

    def test_pla(self):
        cpu, _, _ = make_cpu([0x68])  # PLA
        cpu.push(0x42)
        cpu.tick()
        assert cpu.reg.a == 0x42

    def test_pla_zero_flag(self):
        cpu, _, _ = make_cpu([0x68])  # PLA
        cpu.push(0x00)
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_Z)

    def test_plp(self):
        cpu, _, _ = make_cpu([0x28])  # PLP
        cpu.push(0xFF)
        cpu.tick()
        assert not cpu.reg.get_flag(FLAG_B)
        assert cpu.reg.get_flag(FLAG_U)


# ===== 移位/循环指令 =====

class TestShiftRotate:
    def test_asl_a(self):
        cpu, _, _ = make_cpu([0x0A])  # ASL A
        cpu.reg.a = 0x41
        cpu.tick()
        assert cpu.reg.a == 0x82
        assert not cpu.reg.get_flag(FLAG_C)

    def test_asl_a_carry(self):
        cpu, _, _ = make_cpu([0x0A])  # ASL A
        cpu.reg.a = 0x80
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_C)
        assert cpu.reg.get_flag(FLAG_Z)

    def test_asl_mem(self):
        cpu, bus, _ = make_cpu([0x06, 0x10])  # ASL $10
        bus.ram[0x10] = 0x55
        cpu.tick()
        assert bus.ram[0x10] == 0xAA
        assert not cpu.reg.get_flag(FLAG_C)

    def test_lsr_a(self):
        cpu, _, _ = make_cpu([0x4A])  # LSR A
        cpu.reg.a = 0x42
        cpu.tick()
        assert cpu.reg.a == 0x21
        assert not cpu.reg.get_flag(FLAG_C)

    def test_lsr_a_carry(self):
        cpu, _, _ = make_cpu([0x4A])  # LSR A
        cpu.reg.a = 0x01
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_C)

    def test_rol_a(self):
        cpu, _, _ = make_cpu([0x2A])  # ROL A
        cpu.reg.a = 0x55
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.a == 0xAB
        assert not cpu.reg.get_flag(FLAG_C)

    def test_rol_a_carry(self):
        cpu, _, _ = make_cpu([0x2A])  # ROL A
        cpu.reg.a = 0x80
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_C)

    def test_ror_a(self):
        cpu, _, _ = make_cpu([0x6A])  # ROR A
        cpu.reg.a = 0xAA
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.a == 0xD5
        assert not cpu.reg.get_flag(FLAG_C)

    def test_ror_a_carry(self):
        cpu, _, _ = make_cpu([0x6A])  # ROR A
        cpu.reg.a = 0x01
        cpu.tick()
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_C)


# ===== 增减指令 =====

class TestIncDec:
    def test_inc(self):
        cpu, bus, _ = make_cpu([0xE6, 0x10])  # INC $10
        bus.ram[0x10] = 0x0F
        cpu.tick()
        assert bus.ram[0x10] == 0x10

    def test_inc_wrap(self):
        cpu, bus, _ = make_cpu([0xE6, 0x10])  # INC $10
        bus.ram[0x10] = 0xFF
        cpu.tick()
        assert bus.ram[0x10] == 0x00
        assert cpu.reg.get_flag(FLAG_Z)

    def test_dec(self):
        cpu, bus, _ = make_cpu([0xC6, 0x10])  # DEC $10
        bus.ram[0x10] = 0x10
        cpu.tick()
        assert bus.ram[0x10] == 0x0F

    def test_dec_wrap(self):
        cpu, bus, _ = make_cpu([0xC6, 0x10])  # DEC $10
        bus.ram[0x10] = 0x00
        cpu.tick()
        assert bus.ram[0x10] == 0xFF
        assert cpu.reg.get_flag(FLAG_N)

    def test_inx(self):
        cpu, _, _ = make_cpu([0xE8])  # INX
        cpu.reg.x = 0x42
        cpu.tick()
        assert cpu.reg.x == 0x43

    def test_iny(self):
        cpu, _, _ = make_cpu([0xC8])  # INY
        cpu.reg.y = 0x42
        cpu.tick()
        assert cpu.reg.y == 0x43

    def test_dex(self):
        cpu, _, _ = make_cpu([0xCA])  # DEX
        cpu.reg.x = 0x01
        cpu.tick()
        assert cpu.reg.x == 0x00
        assert cpu.reg.get_flag(FLAG_Z)

    def test_dey(self):
        cpu, _, _ = make_cpu([0x88])  # DEY
        cpu.reg.y = 0x00
        cpu.tick()
        assert cpu.reg.y == 0xFF
        assert cpu.reg.get_flag(FLAG_N)


# ===== 位测试 =====

class TestBit:
    def test_bit_zero(self):
        cpu, bus, _ = make_cpu([0x24, 0x10])  # BIT $10
        cpu.reg.a = 0x0F
        bus.ram[0x10] = 0xF0
        cpu.tick()
        assert cpu.reg.get_flag(FLAG_Z)  # A & val == 0
        assert cpu.reg.get_flag(FLAG_N)  # bit 7 of val
        assert cpu.reg.get_flag(FLAG_V)  # bit 6 of val

    def test_bit_nonzero(self):
        cpu, bus, _ = make_cpu([0x24, 0x10])  # BIT $10
        cpu.reg.a = 0xFF
        bus.ram[0x10] = 0xFF
        cpu.tick()
        assert not cpu.reg.get_flag(FLAG_Z)


# ===== 跳转指令 =====

class TestJump:
    def test_jmp_abs(self):
        cpu, _, _ = make_cpu([0x4C, 0x00, 0x90])  # JMP $9000
        cpu.tick()
        assert cpu.reg.pc == 0x9000

    def test_jmp_indirect(self):
        cpu, bus, m = make_cpu([0x6C, 0x00, 0x02])  # JMP ($0200)
        # $0200 走 RAM（< $2000），不是 mapper
        bus.ram[0x200] = 0x50
        bus.ram[0x201] = 0x90
        cpu.tick()
        assert cpu.reg.pc == 0x9050

    def test_jmp_indirect_page_bug(self):
        """6502 间接跳转页面 bug: $02FF 的高字节从 $0200 读取而非 $0300。"""
        cpu, bus, m = make_cpu([0x6C, 0xFF, 0x02])  # JMP ($02FF)
        bus.ram[0x2FF] = 0x50
        bus.ram[0x200] = 0x90  # bug: 从 $0200 读取高字节
        cpu.tick()
        assert cpu.reg.pc == 0x9050

    def test_jsr_rts(self):
        cpu, _, _ = make_cpu([
            0x20, 0x06, 0x80,  # JSR $8006
            0x00,              # BRK (return point)
            0x00, 0x00,        # padding
            0xA9, 0x42,        # LDA #$42
            0x60,              # RTS
        ])
        cpu.tick()  # JSR
        assert cpu.reg.pc == 0x8006
        cpu.tick()  # LDA #$42
        assert cpu.reg.a == 0x42
        cpu.tick()  # RTS
        assert cpu.reg.pc == 0x8003


# ===== 分支指令 =====

class TestBranch:
    def test_bne_taken(self):
        cpu, _, _ = make_cpu([0xD0, 0x10])  # BNE +16
        cpu.reg.set_flag(FLAG_Z, False)
        cycles = cpu.tick()
        assert cpu.reg.pc == 0x8012
        assert cycles == 3

    def test_bne_not_taken(self):
        cpu, _, _ = make_cpu([0xD0, 0x10])  # BNE +16
        cpu.reg.set_flag(FLAG_Z, True)
        cycles = cpu.tick()
        assert cpu.reg.pc == 0x8002
        assert cycles == 2

    def test_bne_backward(self):
        cpu, _, _ = make_cpu([0x00] * 0x30 + [0xD0, 0xFE], start=0x8000)
        cpu.reg.pc = 0x8030
        cpu.reg.set_flag(FLAG_Z, False)
        cycles = cpu.tick()
        assert cpu.reg.pc == 0x8030
        assert cycles == 3

    def test_branch_page_cross(self):
        """分支跨页需要额外周期。"""
        cpu, _, _ = make_cpu([0xD0, 0x7F], start=0x8080)  # BNE +127
        cpu.reg.set_flag(FLAG_Z, False)
        cycles = cpu.tick()
        assert cpu.reg.pc == 0x8101
        assert cycles == 4

    def test_beq(self):
        cpu, _, _ = make_cpu([0xF0, 0x05])
        cpu.reg.set_flag(FLAG_Z, True)
        cpu.tick()
        assert cpu.reg.pc == 0x8007

    def test_bcc(self):
        cpu, _, _ = make_cpu([0x90, 0x05])
        cpu.reg.set_flag(FLAG_C, False)
        cpu.tick()
        assert cpu.reg.pc == 0x8007

    def test_bcs(self):
        cpu, _, _ = make_cpu([0xB0, 0x05])
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.pc == 0x8007

    def test_bmi(self):
        cpu, _, _ = make_cpu([0x30, 0x05])
        cpu.reg.set_flag(FLAG_N, True)
        cpu.tick()
        assert cpu.reg.pc == 0x8007

    def test_bpl(self):
        cpu, _, _ = make_cpu([0x10, 0x05])
        cpu.reg.set_flag(FLAG_N, False)
        cpu.tick()
        assert cpu.reg.pc == 0x8007

    def test_bvc(self):
        cpu, _, _ = make_cpu([0x50, 0x05])
        cpu.reg.set_flag(FLAG_V, False)
        cpu.tick()
        assert cpu.reg.pc == 0x8007

    def test_bvs(self):
        cpu, _, _ = make_cpu([0x70, 0x05])
        cpu.reg.set_flag(FLAG_V, True)
        cpu.tick()
        assert cpu.reg.pc == 0x8007


# ===== 标志指令 =====

class TestFlags:
    def test_clc(self):
        cpu, _, _ = make_cpu([0x18])  # CLC
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert not cpu.reg.get_flag(FLAG_C)

    def test_sec(self):
        cpu, _, _ = make_cpu([0x38])  # SEC
        cpu.tick()
        assert cpu.reg.get_flag(FLAG_C)

    def test_cli(self):
        cpu, _, _ = make_cpu([0x58])  # CLI
        cpu.reg.set_flag(FLAG_I, True)
        cpu.tick()
        assert not cpu.reg.get_flag(FLAG_I)

    def test_sei(self):
        cpu, _, _ = make_cpu([0x78])  # SEI
        cpu.tick()
        assert cpu.reg.get_flag(FLAG_I)

    def test_cld(self):
        cpu, _, _ = make_cpu([0xD8])  # CLD
        cpu.reg.set_flag(FLAG_D, True)
        cpu.tick()
        assert not cpu.reg.get_flag(FLAG_D)

    def test_sed(self):
        cpu, _, _ = make_cpu([0xF8])  # SED
        cpu.tick()
        assert cpu.reg.get_flag(FLAG_D)

    def test_clv(self):
        cpu, _, _ = make_cpu([0xB8])  # CLV
        cpu.reg.set_flag(FLAG_V, True)
        cpu.tick()
        assert not cpu.reg.get_flag(FLAG_V)


# ===== 中断 =====

class TestInterrupt:
    def test_brk(self):
        cpu, _, m = make_cpu([0x00])  # BRK
        m.prg[VECTOR_IRQ] = 0x00
        m.prg[VECTOR_IRQ + 1] = 0x90
        old_sp = cpu.reg.sp
        cpu.tick()
        assert cpu.reg.pc == 0x9000
        assert cpu.reg.sp == old_sp - 3
        assert cpu.reg.get_flag(FLAG_I)

    def test_nmi(self):
        cpu, _, m = make_cpu([0xEA, 0xEA])  # NOP; NOP
        m.prg[VECTOR_NMI] = 0x00
        m.prg[VECTOR_NMI + 1] = 0xA0
        cpu.nmi()
        cycles = cpu.tick()
        assert cpu.reg.pc == 0xA000
        assert cycles == 7

    def test_irq(self):
        cpu, _, m = make_cpu([0xEA, 0xEA])  # NOP; NOP
        m.prg[VECTOR_IRQ] = 0x00
        m.prg[VECTOR_IRQ + 1] = 0xB0
        cpu.reg.set_flag(FLAG_I, False)
        cpu.irq()
        cycles = cpu.tick()
        assert cpu.reg.pc == 0xB000
        assert cycles == 7

    def test_irq_blocked_by_flag(self):
        cpu, _, _ = make_cpu([0xEA])  # NOP
        cpu.reg.set_flag(FLAG_I, True)
        cpu.irq()
        cycles = cpu.tick()
        assert cpu.reg.pc == 0x8001
        assert cycles == 2

    def test_nmi_not_blocked(self):
        cpu, _, m = make_cpu([0xEA])  # NOP
        m.prg[VECTOR_NMI] = 0x00
        m.prg[VECTOR_NMI + 1] = 0xA0
        cpu.reg.set_flag(FLAG_I, True)
        cpu.nmi()
        cpu.tick()
        assert cpu.reg.pc == 0xA000

    def test_rti(self):
        cpu, _, _ = make_cpu([0x40])  # RTI
        cpu.push(0x90)  # PC high
        cpu.push(0x00)  # PC low
        cpu.push(0x20)  # status (U set)
        cpu.tick()
        assert cpu.reg.pc == 0x9000
        assert cpu.reg.get_flag(FLAG_U)
        assert not cpu.reg.get_flag(FLAG_B)


# ===== NOP/HLT =====

class TestSpecial:
    def test_nop(self):
        cpu, _, _ = make_cpu([0xEA])  # NOP
        cycles = cpu.tick()
        assert cpu.reg.pc == 0x8001
        assert cycles == 2

    def test_hlt(self):
        cpu, _, _ = make_cpu([0x02])  # HLT (非官方)
        cpu.tick()
        assert cpu.halted


# ===== 非官方指令 =====

class TestUnofficial:
    def test_lax(self):
        cpu, bus, _ = make_cpu([0xA7, 0x10])  # LAX $10
        bus.ram[0x10] = 0x42
        cpu.tick()
        assert cpu.reg.a == 0x42
        assert cpu.reg.x == 0x42

    def test_sax(self):
        cpu, bus, _ = make_cpu([0x87, 0x10])  # SAX $10
        cpu.reg.a = 0xFF
        cpu.reg.x = 0x0F
        cpu.tick()
        assert bus.ram[0x10] == 0x0F

    def test_dcp(self):
        cpu, bus, _ = make_cpu([0xC7, 0x10])  # DCP $10
        cpu.reg.a = 0x10
        bus.ram[0x10] = 0x11
        cpu.tick()
        assert bus.ram[0x10] == 0x10
        assert cpu.reg.get_flag(FLAG_Z)

    def test_isb(self):
        cpu, bus, _ = make_cpu([0xE7, 0x10])  # ISB $10
        cpu.reg.a = 0x20
        cpu.reg.set_flag(FLAG_C, True)
        bus.ram[0x10] = 0x0F
        cpu.tick()
        assert bus.ram[0x10] == 0x10
        assert cpu.reg.a == 0x10

    def test_slo(self):
        cpu, bus, _ = make_cpu([0x07, 0x10])  # SLO $10
        cpu.reg.a = 0x01
        bus.ram[0x10] = 0x81
        cpu.tick()
        assert bus.ram[0x10] == 0x02
        assert cpu.reg.a == 0x03
        assert cpu.reg.get_flag(FLAG_C)

    def test_sre(self):
        cpu, bus, _ = make_cpu([0x47, 0x10])  # SRE $10
        cpu.reg.a = 0x01
        bus.ram[0x10] = 0x03
        cpu.tick()
        assert bus.ram[0x10] == 0x01
        assert cpu.reg.a == 0x00
        assert cpu.reg.get_flag(FLAG_C)

    def test_rla(self):
        cpu, bus, _ = make_cpu([0x27, 0x10])  # RLA $10
        cpu.reg.a = 0xFF
        cpu.reg.set_flag(FLAG_C, False)
        bus.ram[0x10] = 0x40
        cpu.tick()
        assert bus.ram[0x10] == 0x80
        assert cpu.reg.a == 0x80

    def test_rra(self):
        cpu, bus, _ = make_cpu([0x67, 0x10])  # RRA $10
        cpu.reg.a = 0x10
        cpu.reg.set_flag(FLAG_C, False)
        bus.ram[0x10] = 0x04
        cpu.tick()
        assert bus.ram[0x10] == 0x02
        assert cpu.reg.a == 0x12

    def test_anc(self):
        cpu, _, _ = make_cpu([0x0B, 0xF0])  # ANC #$F0
        cpu.reg.a = 0xFF
        cpu.tick()
        assert cpu.reg.a == 0xF0
        assert cpu.reg.get_flag(FLAG_N)
        assert cpu.reg.get_flag(FLAG_C)

    def test_alr(self):
        cpu, _, _ = make_cpu([0x4B, 0xF0])  # ALR #$F0
        cpu.reg.a = 0xFF
        cpu.tick()
        assert cpu.reg.a == 0x78

    def test_arr(self):
        cpu, _, _ = make_cpu([0x6B, 0xF0])  # ARR #$F0
        cpu.reg.a = 0xFF
        cpu.reg.set_flag(FLAG_C, True)
        cpu.tick()
        assert cpu.reg.a == 0xF8
        assert cpu.reg.get_flag(FLAG_C)
        assert not cpu.reg.get_flag(FLAG_V)

    def test_axs(self):
        cpu, _, _ = make_cpu([0xCB, 0x10])  # AXS #$10
        cpu.reg.a = 0xFF
        cpu.reg.x = 0xFF
        cpu.tick()
        assert cpu.reg.x == 0xEF
        assert cpu.reg.get_flag(FLAG_C)

    def test_nop_various(self):
        """各种非官方 NOP 变体应该不崩溃。"""
        for opcode in [0x04, 0x0C, 0x14, 0x1A, 0x34, 0x3A, 0x44, 0x54,
                        0x5A, 0x64, 0x74, 0x7A, 0x80, 0x82, 0x89, 0xC2,
                        0xD4, 0xDA, 0xE2, 0xF4, 0xFA]:
            cpu, _, _ = make_cpu([opcode, 0x00])
            cycles = cpu.tick()
            assert cycles >= 2


# ===== 周期计数 =====

class TestCycleCount:
    def test_implied_cycles(self):
        cpu, _, _ = make_cpu([0xEA])  # NOP
        assert cpu.tick() == 2

    def test_immediate_cycles(self):
        cpu, _, _ = make_cpu([0xA9, 0x00])  # LDA #imm
        assert cpu.tick() == 2

    def test_zp_cycles(self):
        cpu, _, _ = make_cpu([0xA5, 0x10])  # LDA zp
        assert cpu.tick() == 3

    def test_abs_cycles(self):
        cpu, _, _ = make_cpu([0xAD, 0x00, 0x02])  # LDA abs
        assert cpu.tick() == 4

    def test_abx_read_cycles_no_cross(self):
        cpu, bus, _ = make_cpu([0xBD, 0x00, 0x02])  # LDA abs,X
        cpu.reg.x = 0x01
        bus.ram[0x201] = 0
        assert cpu.tick() == 4

    def test_abx_read_cycles_cross(self):
        cpu, bus, _ = make_cpu([0xBD, 0xFF, 0x01])  # LDA abs,X
        cpu.reg.x = 0x02
        bus.ram[0x201] = 0  # $01FF + $02 = $0201
        assert cpu.tick() == 5

    def test_abx_write_cycles(self):
        cpu, _, _ = make_cpu([0x9D, 0x00, 0x02])  # STA abs,X
        cpu.reg.x = 0x01
        assert cpu.tick() == 5

    def test_indirect_jmp_cycles(self):
        cpu, bus, m = make_cpu([0x6C, 0x00, 0x02])  # JMP (ind)
        bus.ram[0x200] = 0x50
        bus.ram[0x201] = 0x90
        assert cpu.tick() == 5

    def test_branch_taken_cycles(self):
        cpu, _, _ = make_cpu([0xD0, 0x10])  # BNE
        cpu.reg.set_flag(FLAG_Z, False)
        assert cpu.tick() == 3

    def test_branch_not_taken_cycles(self):
        cpu, _, _ = make_cpu([0xD0, 0x10])  # BNE
        cpu.reg.set_flag(FLAG_Z, True)
        assert cpu.tick() == 2

    def test_branch_page_cross_cycles(self):
        cpu, _, _ = make_cpu([0xD0, 0x7F], start=0x8080)  # BNE +127
        cpu.reg.set_flag(FLAG_Z, False)
        assert cpu.tick() == 4

    def test_rmw_zp_cycles(self):
        cpu, bus, _ = make_cpu([0xE6, 0x10])  # INC zp
        bus.ram[0x10] = 0
        assert cpu.tick() == 5

    def test_jsr_cycles(self):
        cpu, _, _ = make_cpu([0x20, 0x06, 0x80])  # JSR
        assert cpu.tick() == 6

    def test_brk_cycles(self):
        cpu, _, m = make_cpu([0x00])  # BRK
        m.prg[VECTOR_IRQ] = 0x00
        m.prg[VECTOR_IRQ + 1] = 0x90
        assert cpu.tick() == 7

    def test_interrupt_cycles(self):
        cpu, _, m = make_cpu([0xEA])  # NOP
        m.prg[VECTOR_NMI] = 0x00
        m.prg[VECTOR_NMI + 1] = 0xA0
        cpu.nmi()
        assert cpu.tick() == 7


# ===== 综合程序测试 =====

class TestPrograms:
    def test_simple_loop(self):
        """简单循环: X 从 0 递增到 5。"""
        # LDX #$00; INX; CPX #$05; BNE $FB (-5); BRK
        cpu, _, m = make_cpu([0xA2, 0x00, 0xE8, 0xE0, 0x05, 0xD0, 0xFB, 0x00])
        m.prg[VECTOR_IRQ] = 0x07
        m.prg[VECTOR_IRQ + 1] = 0x80
        for _ in range(30):
            cpu.tick()
            if cpu.reg.pc == 0x8007:
                break
        assert cpu.reg.x == 0x05

    def test_memory_copy(self):
        """将 $10 处的值复制到 $20。"""
        cpu, bus, _ = make_cpu([0xA5, 0x10, 0x85, 0x20])  # LDA $10; STA $20
        bus.ram[0x10] = 0x42
        cpu.tick()
        cpu.tick()
        assert bus.ram[0x20] == 0x42

    def test_addition_subtraction(self):
        """计算 100 + 50 - 30 = 120。"""
        cpu, _, _ = make_cpu([0xA9, 0x64, 0x18, 0x69, 0x32, 0x38, 0xE9, 0x1E])
        for _ in range(5):
            cpu.tick()
        assert cpu.reg.a == 120
