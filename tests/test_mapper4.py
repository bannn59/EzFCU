"""Mapper 4 (MMC3) 测试。"""

from fc_emu.mapper.mapper4 import Mapper4

# 常量
BANK_8KB = 0x2000
BANK_1KB = 0x0400


def _make_prg(num_banks: int = 4) -> bytes:
    """创建带标识的 PRG ROM，每个 8KB bank 的首字节为 bank 编号。"""
    data = bytearray(num_banks * BANK_8KB)
    for i in range(num_banks):
        data[i * BANK_8KB] = i  # bank 编号写在首字节
        data[i * BANK_8KB + 1] = 0xFF - i  # 次字节为反码，用于区分
    return bytes(data)


def _make_chr(num_banks: int = 8) -> bytes:
    """创建带标识的 CHR ROM，每个 1KB bank 的首字节为 bank 编号。"""
    data = bytearray(num_banks * BANK_1KB)
    for i in range(num_banks):
        data[i * BANK_1KB] = i
    return bytes(data)


def _write_reg(m: Mapper4, addr: int, value: int) -> None:
    """写入 MMC3 寄存器的快捷方式。"""
    m.cpu_write(addr, value)


# ---- PRG RAM 测试 ----


class TestPrgRam:
    def test_read_write(self) -> None:
        m = Mapper4(_make_prg(), _make_chr())
        m.cpu_write(0x6000, 0xAB)
        assert m.cpu_read(0x6000) == 0xAB

    def test_disabled_no_write(self) -> None:
        m = Mapper4(_make_prg(), _make_chr())
        m.prg_ram_enabled = False
        m.cpu_write(0x6000, 0xAB)
        assert m.cpu_read(0x6000) == 0x00  # 写入被忽略


# ---- PRG Bank 切换测试 ----


class TestPrgBankSwitching:
    def test_default_mode0(self) -> None:
        """模式 0 默认: $8000=R6=bank0, $C000=倒数2, $E000=倒数1。"""
        m = Mapper4(_make_prg(4), _make_chr())
        # 默认 bank_data 全为 0
        # $8000-$9FFF -> R6=0 -> bank 0
        assert m.cpu_read(0x8000) == 0
        # $C000-$DFFF -> bank_count-2 = 2
        assert m.cpu_read(0xC000) == 2
        # $E000-$FFFF -> bank_count-1 = 3
        assert m.cpu_read(0xE000) == 3

    def test_switch_r6(self) -> None:
        """R6=2 时 $8000 应读到 bank 2。"""
        m = Mapper4(_make_prg(4), _make_chr())
        _write_reg(m, 0x8000, 6)  # select R6
        _write_reg(m, 0x8001, 2)  # R6 = 2
        assert m.cpu_read(0x8000) == 2

    def test_switch_r7(self) -> None:
        """R7=1 时 $A000 应读到 bank 1。"""
        m = Mapper4(_make_prg(4), _make_chr())
        _write_reg(m, 0x8000, 7)  # select R7
        _write_reg(m, 0x8001, 1)  # R7 = 1
        assert m.cpu_read(0xA000) == 1

    def test_mode1(self) -> None:
        """模式 1: $8000=倒数2, $C000=R6。"""
        m = Mapper4(_make_prg(4), _make_chr())
        _write_reg(m, 0x8000, 6 | 0x40)  # select R6, PRG mode 1
        _write_reg(m, 0x8001, 1)  # R6 = 1
        # $8000 -> 倒数2 = bank 2
        assert m.cpu_read(0x8000) == 2
        # $C000 -> R6 = bank 1
        assert m.cpu_read(0xC000) == 1
        # $E000 -> 倒数1 = bank 3 (固定)
        assert m.cpu_read(0xE000) == 3

    def test_bank_wraparound(self) -> None:
        """Bank 编号超过范围时应取模。"""
        m = Mapper4(_make_prg(4), _make_chr())
        _write_reg(m, 0x8000, 6)  # select R6
        _write_reg(m, 0x8001, 10)  # R6 = 10, should wrap to 10 % 4 = 2
        assert m.cpu_read(0x8000) == 2

    def test_offset_within_bank(self) -> None:
        """地址在 bank 内的偏移应正确。"""
        m = Mapper4(_make_prg(4), _make_chr())
        # 写入 bank 0 的 offset 1
        assert m.cpu_read(0x8001) == 0xFF  # 0xFF - 0


# ---- CHR Bank 切换测试 ----


class TestChrBankSwitching:
    def test_default_mode0(self) -> None:
        """模式 0: $0000=R0(2KB), $0800=R1(2KB), $1000=R2(1KB)..."""
        m = Mapper4(_make_prg(), _make_chr(8))
        # 默认全 0
        assert m.ppu_read(0x0000) == 0  # R0=0 -> bank 0
        assert m.ppu_read(0x0800) == 0  # R1=0 -> bank 0
        assert m.ppu_read(0x1000) == 0  # R2=0 -> bank 0

    def test_switch_r0_2kb(self) -> None:
        """R0 控制 $0000-$07FF 的 2KB CHR bank。"""
        m = Mapper4(_make_prg(), _make_chr(8))
        _write_reg(m, 0x8000, 0 | 0x80)  # select R0, CHR mode 1
        _write_reg(m, 0x8001, 4)  # R0 = 4, 2KB 对齐 -> bank 4
        # 模式 1: R0 映射到 $1000-$17FF
        assert m.ppu_read(0x1000) == 4

    def test_switch_r2_1kb(self) -> None:
        """R2 控制模式0的 $1000-$13FF 1KB CHR bank。"""
        m = Mapper4(_make_prg(), _make_chr(8))
        _write_reg(m, 0x8000, 2)  # select R2
        _write_reg(m, 0x8001, 3)  # R2 = 3
        assert m.ppu_read(0x1000) == 3
        assert m.ppu_read(0x13FF) == 0  # bank 3 内 offset 0x3FF

    def test_chr_mode1(self) -> None:
        """模式 1: R2/R3/R4/R5 在 $0000-$0FFF, R0/R1 在 $1000-$1FFF。"""
        m = Mapper4(_make_prg(), _make_chr(8))
        _write_reg(m, 0x8000, 2 | 0x80)  # select R2, CHR mode 1
        _write_reg(m, 0x8001, 5)  # R2 = 5
        assert m.ppu_read(0x0000) == 5  # 模式 1: $0000 = R2

    def test_chr_bank_wraparound(self) -> None:
        """CHR bank 超出范围时取模。"""
        m = Mapper4(_make_prg(), _make_chr(8))
        _write_reg(m, 0x8000, 2)
        _write_reg(m, 0x8001, 12)  # 12 % 8 = 4
        assert m.ppu_read(0x1000) == 4


# ---- IRQ 测试 ----


class TestIrq:
    def test_counter_triggers_irq(self) -> None:
        """计数器到 0 时应触发 IRQ。"""
        m = Mapper4(_make_prg(), _make_chr())
        _write_reg(m, 0xC000, 2)  # latch = 2
        _write_reg(m, 0xC001, 0)  # reload
        _write_reg(m, 0xE001, 0)  # enable IRQ

        m.scanline()  # reload -> counter=2
        assert not m.irq_pending()
        m.scanline()  # counter=1
        assert not m.irq_pending()
        m.scanline()  # counter=0 -> IRQ
        assert m.irq_pending()

    def test_counter_reload(self) -> None:
        """reload 标志重置计数器。"""
        m = Mapper4(_make_prg(), _make_chr())
        _write_reg(m, 0xC000, 5)
        _write_reg(m, 0xC001, 0)  # reload

        m.scanline()  # reload -> counter=5
        m.scanline()  # counter=4
        _write_reg(m, 0xC001, 0)  # reload again
        m.scanline()  # reload -> counter=5
        assert not m.irq_pending()

    def test_irq_disabled(self) -> None:
        """IRQ 禁用时不触发。"""
        m = Mapper4(_make_prg(), _make_chr())
        _write_reg(m, 0xC000, 1)
        _write_reg(m, 0xC001, 0)  # reload
        # 不 enable

        m.scanline()  # reload -> counter=1
        m.scanline()  # counter=0, 但 disabled
        assert not m.irq_pending()

    def test_irq_disable_clears_pending(self) -> None:
        """写 $E000 应清除 pending 标志。"""
        m = Mapper4(_make_prg(), _make_chr())
        m.irq_pending_flag = True
        _write_reg(m, 0xE000, 0)  # disable
        assert not m.irq_pending()

    def test_irq_clear(self) -> None:
        """irq_clear() 应清除 pending。"""
        m = Mapper4(_make_prg(), _make_chr())
        m.irq_pending_flag = True
        m.irq_clear()
        assert not m.irq_pending()

    def test_counter_zero_reloads_latch(self) -> None:
        """计数器为 0 时再 clock 应从 latch 重载。"""
        m = Mapper4(_make_prg(), _make_chr())
        _write_reg(m, 0xC000, 2)
        _write_reg(m, 0xC001, 0)  # reload
        _write_reg(m, 0xE001, 0)  # enable

        m.scanline()  # reload -> counter=2
        m.scanline()  # counter=1
        m.scanline()  # counter=0, IRQ triggered
        assert m.irq_pending()

        m.irq_clear()
        m.scanline()  # counter==0 -> reload -> counter=2
        assert not m.irq_pending()
        m.scanline()  # counter=1
        m.scanline()  # counter=0, IRQ again
        assert m.irq_pending()


# ---- PRG RAM Protect 测试 ----


class TestPrgRamProtect:
    def test_write_protect(self) -> None:
        """写 $A001=0x40 (write protect) 后不能写入 PRG RAM。"""
        m = Mapper4(_make_prg(), _make_chr())
        m.cpu_write(0x6000, 0x11)  # 先写入
        assert m.cpu_read(0x6000) == 0x11
        _write_reg(m, 0xA001, 0x40)  # disable (bit7=0)
        m.cpu_write(0x6000, 0x22)
        assert m.cpu_read(0x6000) == 0x11  # 未被修改


# ---- 边界条件 ----


class TestEdgeCases:
    def test_addr_out_of_range(self) -> None:
        """地址超出范围返回 0。"""
        m = Mapper4(_make_prg(), _make_chr())
        assert m.cpu_read(0x5000) == 0
        assert m.ppu_read(0x2000) == 0
