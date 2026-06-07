"""Mapper 抽象基类。"""

from abc import ABC, abstractmethod


class Mapper(ABC):
    """NES Mapper 基类，处理 PRG/CHR bank 切换。"""

    def __init__(self, prg_banks: int, chr_banks: int) -> None:
        self.prg_banks = prg_banks
        self.chr_banks = chr_banks

    @abstractmethod
    def cpu_read(self, addr: int) -> int:
        """CPU 读取 $4020-$FFFF 地址空间。"""

    @abstractmethod
    def cpu_write(self, addr: int, value: int) -> None:
        """CPU 写入 $4020-$FFFF 地址空间。"""

    @abstractmethod
    def ppu_read(self, addr: int) -> int:
        """PPU 读取 $0000-$1FFF 地址空间（CHR ROM/RAM）。"""

    @abstractmethod
    def ppu_write(self, addr: int, value: int) -> None:
        """PPU 写入 $0000-$1FFF 地址空间（仅 CHR RAM 有效）。"""

    def irq_pending(self) -> bool:
        """检查是否有 pending IRQ（供 MMC3 等 mapper 使用）。"""
        return False

    def irq_clear(self) -> None:
        """清除 IRQ 标志。"""

    def scanline(self) -> None:
        """通知 mapper 一条扫描线完成（供 IRQ 计数器使用）。"""
