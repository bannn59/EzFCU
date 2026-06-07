"""Bus - 系统总线，连接 CPU、PPU、APU 和 Cartridge。"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fc_emu.apu import APU
    from fc_emu.controller import Controller
    from fc_emu.cpu import CPU
    from fc_emu.mapper.base import Mapper
    from fc_emu.ppu import PPU

# CPU 地址空间常量
RAM_SIZE = 0x0800  # 2KB 内部 RAM
PPU_REGISTER_START = 0x2000
PPU_REGISTER_END = 0x3FFF
APU_REGISTER_START = 0x4000
APU_REGISTER_END = 0x4017
CARTRIDGE_START = 0x4020
CARTRIDGE_END = 0xFFFF


class Bus:
    """NES 系统总线。"""

    def __init__(self) -> None:
        self.ram = bytearray(RAM_SIZE)
        self.cpu: CPU | None = None
        self.mapper: Mapper | None = None
        self.ppu: PPU | None = None
        self.apu: APU | None = None
        self.controller1: Controller | None = None
        self.controller2: Controller | None = None
        # 向后兼容: controller 指向 controller1
        self.controller: Controller | None = None
        self.dma_page: int = 0
        self.dma_addr: int = 0
        self.dma_data: int = 0
        self.dma_transfer: bool = False
        self.dma_dummy: bool = True
        self.dma_cpu_counter: int = 0  # DMA 用的 CPU cycle 计数
        self.system_clock: int = 0

    def cpu_read(self, addr: int) -> int:
        """CPU 读取。"""
        addr &= 0xFFFF

        if addr < PPU_REGISTER_START:
            # 内部 RAM（镜像到 $0000-$1FFF）
            return self.ram[addr % RAM_SIZE]
        elif addr < APU_REGISTER_START:
            # PPU 寄存器（镜像到 $2000-$3FFF，每 8 字节重复）
            if self.ppu is not None:
                return self.ppu.cpu_read(addr & 0x2007)
            return 0
        elif addr <= APU_REGISTER_END:
            # APU/IO 寄存器
            if addr == 0x4016 and self.controller1 is not None:
                return self.controller1.read()
            if addr == 0x4017 and self.controller2 is not None:
                return self.controller2.read()
            if self.apu is not None:
                return self.apu.read(addr)
            return 0
        else:
            # Cartridge 空间 ($4020-$FFFF)
            if self.mapper is not None:
                return self.mapper.cpu_read(addr)
            return 0

    def cpu_write(self, addr: int, value: int) -> None:
        """CPU 写入。"""
        addr &= 0xFFFF
        value &= 0xFF

        if addr < PPU_REGISTER_START:
            self.ram[addr % RAM_SIZE] = value
        elif addr < APU_REGISTER_START:
            if self.ppu is not None:
                self.ppu.cpu_write(addr & 0x2007, value)
        elif addr <= APU_REGISTER_END:
            if addr == 0x4014:
                # OAM DMA
                self.dma_page = value
                self.dma_addr = 0
                self.dma_transfer = True
                self.dma_dummy = True
                self.dma_cpu_counter = 0
            elif addr == 0x4016:
                # 写入 $4016 同时 strobe 两个手柄
                if self.controller1 is not None:
                    self.controller1.write(value)
                if self.controller2 is not None:
                    self.controller2.write(value)
            elif self.apu is not None:
                self.apu.write(addr, value)
        else:
            if self.mapper is not None:
                self.mapper.cpu_write(addr, value)

    def tick(self) -> None:
        """推进一个 PPU cycle。

        NES NTSC 时序: PPU 3 倍频于 CPU。
        每 3 个 PPU cycle 产生一个 CPU cycle 的上升沿。
        调用 3 次 tick() = 1 个完整 CPU cycle。
        """
        # PPU 始终以 PPU cycle 运行
        if self.ppu is not None:
            self.ppu.tick()

        # APU 以 CPU cycle 频率运行（每 3 个 PPU cycle 触发一次）
        if self.system_clock % 3 == 0:
            if self.apu is not None:
                self.apu.tick()

        # DMA 传输（以 CPU cycle 为单位）
        if self.dma_transfer:
            if self.system_clock % 3 == 0:
                self._tick_dma()
        else:
            # CPU 仅在非 DMA 期间执行
            if self.system_clock % 3 == 0:
                if self.cpu is not None:
                    self.cpu.tick()

        # Mapper IRQ 检查（CPU cycle 级别）
        if self.system_clock % 3 == 0:
            if self.mapper is not None and self.mapper.irq_pending():
                if self.cpu is not None:
                    self.cpu.irq()
                self.mapper.irq_clear()

        # NMI 检查（PPU → CPU）
        if self.ppu is not None and self.ppu.nmi_occurred:
            if self.ppu.ppu_ctrl & 0x80:  # NMI enable
                if self.cpu is not None:
                    self.cpu.nmi()
            self.ppu.nmi_occurred = False

        self.system_clock += 1

    def _tick_dma(self) -> None:
        """执行一个 DMA 传输周期（CPU cycle 级别）。

        OAM DMA 从 CPU 地址空间复制 256 字节到 PPU OAM。
        传输需要 512 个 CPU cycle，偶数周期读取，奇数周期写入。
        """
        if self.dma_dummy:
            # 等待对齐到偶数 CPU cycle
            if self.dma_cpu_counter % 2 == 0:
                self.dma_dummy = False
            self.dma_cpu_counter += 1
            return

        if self.dma_cpu_counter % 2 == 0:
            # 偶数周期：从 CPU 地址空间读取
            self.dma_data = self.cpu_read((self.dma_page << 8) | self.dma_addr)
        else:
            # 奇数周期：写入 PPU OAM
            if self.ppu is not None:
                self.ppu.oam[self.ppu.oam_addr] = self.dma_data
                self.ppu.oam_addr = (self.ppu.oam_addr + 1) & 0xFF
            self.dma_addr = (self.dma_addr + 1) & 0xFF
            if self.dma_addr == 0:
                # 256 字节传输完成
                self.dma_transfer = False

        self.dma_cpu_counter += 1
