"""Mapper 4 (MMC3) 实现。"""

from fc_emu.mapper.base import Mapper

# Bank 大小
PRG_BANK_SIZE = 0x2000  # 8KB
CHR_BANK_SIZE = 0x0400  # 1KB


class Mapper4(Mapper):
    """MMC3 mapper，支持 PRG/CHR bank 切换和 IRQ 计数。"""

    def __init__(self, prg_data: bytes, chr_data: bytes) -> None:
        super().__init__(
            prg_banks=len(prg_data) // 0x4000,
            chr_banks=len(chr_data) // 0x2000,
        )
        self.prg_data = prg_data
        self.chr_data = bytearray(chr_data)

        # PRG bank 数量（以 8KB 为单位）
        self.prg_bank_count = len(prg_data) // PRG_BANK_SIZE

        # Bank select / bank data registers
        self.bank_select: int = 0
        self.bank_data: list[int] = [0] * 8

        # Mirroring: 0=vertical, 1=horizontal
        self.mirror_mode: int = 0

        # PRG RAM write protect
        self.prg_ram_enabled: bool = True

        # PRG RAM
        self.prg_ram: bytearray = bytearray(0x2000)  # 8KB

        # IRQ
        self.irq_latch: int = 0
        self.irq_counter: int = 0
        self.irq_enabled: bool = False
        self.irq_pending_flag: bool = False
        self.irq_reload: bool = False

    # ---- PRG 模式 ----

    @property
    def prg_mode(self) -> int:
        """PRG bank mode: 0 or 1。"""
        return (self.bank_select >> 6) & 1

    @property
    def chr_mode(self) -> int:
        """CHR bank mode: 0 or 1。"""
        return (self.bank_select >> 7) & 1

    def _prg_bank_offset(self, bank_num: int) -> int:
        """将 PRG bank 编号转换为 prg_data 中的字节偏移。

        bank_num 是带符号的，-1 表示倒数第一个 bank。
        """
        idx = bank_num % self.prg_bank_count
        return idx * PRG_BANK_SIZE

    def _chr_bank_offset(self, bank_num: int) -> int:
        """将 CHR bank 编号转换为 chr_data 中的字节偏移。

        bank_num 相对于 1KB CHR bank 单位。
        """
        if len(self.chr_data) == 0:
            return 0
        chr_bank_count = len(self.chr_data) // CHR_BANK_SIZE
        if chr_bank_count == 0:
            return 0
        idx = bank_num % chr_bank_count
        return idx * CHR_BANK_SIZE

    # ---- CPU 接口 ----

    def cpu_read(self, addr: int) -> int:
        """CPU 读取 $6000-$FFFF 地址空间。"""
        if 0x6000 <= addr <= 0x7FFF:
            # PRG RAM
            return self.prg_ram[addr - 0x6000]

        if 0x8000 <= addr <= 0xFFFF:
            return self._read_prg_rom(addr)

        return 0

    def _read_prg_rom(self, addr: int) -> int:
        """根据当前 PRG 模式读取 PRG ROM。"""
        bank_count = self.prg_bank_count

        if self.prg_mode == 0:
            # 模式 0: R6, R7, 倒数2, 倒数1
            if addr < 0xA000:
                offset = self._prg_bank_offset(self.bank_data[6])
            elif addr < 0xC000:
                offset = self._prg_bank_offset(self.bank_data[7])
            elif addr < 0xE000:
                offset = self._prg_bank_offset(bank_count - 2)
            else:
                offset = self._prg_bank_offset(bank_count - 1)
        else:
            # 模式 1: 倒数2, R7, R6, 倒数1
            if addr < 0xA000:
                offset = self._prg_bank_offset(bank_count - 2)
            elif addr < 0xC000:
                offset = self._prg_bank_offset(self.bank_data[7])
            elif addr < 0xE000:
                offset = self._prg_bank_offset(self.bank_data[6])
            else:
                offset = self._prg_bank_offset(bank_count - 1)

        return self.prg_data[offset + (addr & 0x1FFF)]

    def cpu_write(self, addr: int, value: int) -> None:
        """CPU 写入 $6000-$FFFF 地址空间。"""
        if 0x6000 <= addr <= 0x7FFF:
            # PRG RAM 写入
            if self.prg_ram_enabled:
                self.prg_ram[addr - 0x6000] = value
            return

        if 0x8000 <= addr <= 0xFFFF:
            self._write_register(addr, value)

    def _write_register(self, addr: int, value: int) -> None:
        """写入 MMC3 寄存器。根据地址的 bit0 和范围分发。"""
        even = (addr & 1) == 0

        if addr <= 0x9FFF:
            # $8000-$9FFF
            if even:
                # Bank Select
                self.bank_select = value & 0xC7  # 保留 bit6,7 和 bit0-2
            else:
                # Bank Data
                reg = self.bank_select & 0x07
                self.bank_data[reg] = value
        elif addr <= 0xBFFF:
            # $A000-$BFFF
            if even:
                # Mirroring: 0=vertical, 1=horizontal
                self.mirror_mode = value & 1
            else:
                # PRG RAM protect
                self.prg_ram_enabled = bool(value & 0x80)
        elif addr <= 0xDFFF:
            # $C000-$DFFF
            if even:
                # IRQ Latch
                self.irq_latch = value
            else:
                # IRQ Reload
                self.irq_reload = True
        else:
            # $E000-$FFFF
            if even:
                # IRQ Disable
                self.irq_enabled = False
                self.irq_pending_flag = False
            else:
                # IRQ Enable
                self.irq_enabled = True

    # ---- PPU 接口 (CHR) ----

    def ppu_read(self, addr: int) -> int:
        """PPU 读取 $0000-$1FFF（CHR ROM/RAM）。"""
        if addr > 0x1FFF:
            return 0

        offset = self._get_chr_offset(addr)
        return self.chr_data[offset]

    def ppu_write(self, addr: int, value: int) -> None:
        """PPU 写入 $0000-$1FFF（仅 CHR RAM 有效）。"""
        if addr > 0x1FFF:
            return

        offset = self._get_chr_offset(addr)
        self.chr_data[offset] = value

    def _get_chr_offset(self, addr: int) -> int:
        """根据 CHR 模式计算 chr_data 中的偏移。"""
        if self.chr_mode == 0:
            # 模式 0: 2KB + 2KB + 1KB + 1KB + 1KB + 1KB
            if addr < 0x0800:
                bank = (self.bank_data[0] & 0xFE)  # 2KB 对齐
                return self._chr_bank_offset(bank) + addr
            elif addr < 0x1000:
                bank = (self.bank_data[1] & 0xFE)  # 2KB 对齐
                return self._chr_bank_offset(bank) + (addr - 0x0800)
            elif addr < 0x1400:
                return self._chr_bank_offset(self.bank_data[2]) + (addr - 0x1000)
            elif addr < 0x1800:
                return self._chr_bank_offset(self.bank_data[3]) + (addr - 0x1400)
            elif addr < 0x1C00:
                return self._chr_bank_offset(self.bank_data[4]) + (addr - 0x1800)
            else:
                return self._chr_bank_offset(self.bank_data[5]) + (addr - 0x1C00)
        else:
            # 模式 1: 1KB + 1KB + 1KB + 1KB + 2KB + 2KB
            if addr < 0x0400:
                return self._chr_bank_offset(self.bank_data[2]) + addr
            elif addr < 0x0800:
                return self._chr_bank_offset(self.bank_data[3]) + (addr - 0x0400)
            elif addr < 0x0C00:
                return self._chr_bank_offset(self.bank_data[4]) + (addr - 0x0800)
            elif addr < 0x1000:
                return self._chr_bank_offset(self.bank_data[5]) + (addr - 0x0C00)
            elif addr < 0x1800:
                bank = (self.bank_data[0] & 0xFE)  # 2KB 对齐
                return self._chr_bank_offset(bank) + (addr - 0x1000)
            else:
                bank = (self.bank_data[1] & 0xFE)  # 2KB 对齐
                return self._chr_bank_offset(bank) + (addr - 0x1800)

    # ---- IRQ 计数器 ----

    def irq_pending(self) -> bool:
        return self.irq_pending_flag

    def irq_clear(self) -> None:
        self.irq_pending_flag = False

    def scanline(self) -> None:
        """每条扫描线末尾由 PPU 调用，递减 IRQ 计数器。"""
        if self.irq_reload or self.irq_counter == 0:
            self.irq_counter = self.irq_latch
            self.irq_reload = False
        else:
            self.irq_counter -= 1

        if self.irq_counter == 0 and self.irq_enabled:
            self.irq_pending_flag = True
