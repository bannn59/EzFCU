"""PPU - Picture Processing Unit 模拟。"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fc_emu.bus import Bus

# PPU 寄存器地址
PPUCTRL = 0x2000
PPUMASK = 0x2001
PPUSTATUS = 0x2002
OAMADDR = 0x2003
OAMDATA = 0x2004
PPUSCROLL = 0x2005
PPUADDR = 0x2006
PPUDATA = 0x2007

# 屏幕尺寸
SCREEN_WIDTH = 256
SCREEN_HEIGHT = 240

# PPUCTRL 位掩码
CTRL_NAMETABLE = 0x03
CTRL_VRAM_INCREMENT = 0x04
CTRL_SPRITE_PATTERN = 0x08
CTRL_BG_PATTERN = 0x10
CTRL_SPRITE_SIZE = 0x20
CTRL_NMI_ENABLE = 0x80

# PPUMASK 位掩码
MASK_GREYSCALE = 0x01
MASK_SHOW_LEFT_BG = 0x02
MASK_SHOW_LEFT_SPR = 0x04
MASK_SHOW_BG = 0x08
MASK_SHOW_SPR = 0x10

# PPUSTATUS 位掩码
STATUS_OVERFLOW = 0x20
STATUS_SPRITE0_HIT = 0x40
STATUS_VBLANK = 0x80

# 颜色
PALETTE_SIZE = 64

# 标准 NES 调色板（64 色 RGB）
NES_PALETTE: list[tuple[int, int, int]] = [
    (0x66, 0x66, 0x66), (0x00, 0x2A, 0x88), (0x14, 0x12, 0xA7), (0x3B, 0x00, 0xA4),
    (0x5C, 0x00, 0x7E), (0x6E, 0x00, 0x40), (0x6C, 0x06, 0x00), (0x56, 0x1D, 0x00),
    (0x33, 0x35, 0x00), (0x0B, 0x48, 0x00), (0x00, 0x52, 0x00), (0x00, 0x4F, 0x08),
    (0x00, 0x40, 0x4D), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xAD, 0xAD, 0xAD), (0x15, 0x5F, 0xD9), (0x42, 0x40, 0xFF), (0x75, 0x27, 0xFE),
    (0xA0, 0x1A, 0xCC), (0xB7, 0x1E, 0x7B), (0xB5, 0x31, 0x20), (0x99, 0x4E, 0x00),
    (0x6B, 0x6D, 0x00), (0x38, 0x87, 0x00), (0x0C, 0x93, 0x00), (0x00, 0x8F, 0x32),
    (0x00, 0x7C, 0x8D), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xFF, 0xFE, 0xFF), (0x64, 0xB0, 0xFF), (0x92, 0x90, 0xFF), (0xC6, 0x76, 0xFF),
    (0xF3, 0x6A, 0xFF), (0xFE, 0x6E, 0xCC), (0xFE, 0x81, 0x70), (0xEA, 0x9E, 0x22),
    (0xBC, 0xBE, 0x00), (0x88, 0xD8, 0x00), (0x5C, 0xE4, 0x30), (0x45, 0xE0, 0x82),
    (0x48, 0xCD, 0xDE), (0x4F, 0x4F, 0x4F), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xFF, 0xFE, 0xFF), (0xC0, 0xDF, 0xFF), (0xD3, 0xD2, 0xFF), (0xE8, 0xC8, 0xFF),
    (0xFB, 0xC2, 0xFF), (0xFE, 0xC4, 0xEA), (0xFE, 0xCC, 0xC5), (0xF8, 0xD8, 0xA5),
    (0xE4, 0xE5, 0x94), (0xCF, 0xEF, 0x96), (0xBD, 0xF4, 0xAB), (0xB3, 0xF3, 0xCC),
    (0xB5, 0xEB, 0xF2), (0xB8, 0xB8, 0xB8), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
]

# Nametable 镜像模式
MIRROR_HORIZONTAL = 0
MIRROR_VERTICAL = 1


class PPU:
    """NES PPU 模拟。"""

    def __init__(self) -> None:
        self.bus: Bus | None = None

        # VRAM
        self.nametable: bytearray = bytearray(2048)  # 2KB nametable
        self.palette: bytearray = bytearray(32)  # 32 字节调色板 RAM
        self.oam: bytearray = bytearray(256)  # 64 sprite × 4 bytes

        # 寄存器状态
        self.ppu_ctrl: int = 0
        self.ppu_mask: int = 0
        self.ppu_status: int = 0
        self.oam_addr: int = 0
        self.vram_addr: int = 0  # 当前 VRAM 地址（loopy v）
        self.temp_addr: int = 0  # 临时 VRAM 地址（loopy t）
        self.fine_x: int = 0  # fine X scroll
        self.write_toggle: bool = False  # 第一/第二次写入标志
        self.data_buffer: int = 0  # PPUDATA 读取缓冲区

        # 帧状态
        self.scanline: int = 0
        self.cycle: int = 0
        self.frame_complete: bool = False
        self.nmi_occurred: bool = False

        # 渲染管线内部状态
        self.nt_byte: int = 0
        self.at_byte: int = 0
        self.tile_low: int = 0
        self.tile_high: int = 0
        self.bg_shift_low: int = 0
        self.bg_shift_high: int = 0
        self.at_shift_low: int = 0
        self.at_shift_high: int = 0
        self.at_latch_low: bool = False
        self.at_latch_high: bool = False

        # Sprite 渲染状态
        self.secondary_oam: list[int] = [0] * 32  # 8 sprite × 4 bytes
        self.sprite_count: int = 0  # 当前 scanline 可见 sprite 数
        self.sprite_shift_low: list[int] = [0] * 8  # 每个 sprite 的 low plane 移位寄存器
        self.sprite_shift_high: list[int] = [0] * 8
        self.sprite_x_counter: list[int] = [0] * 8  # X 延迟计数器
        self.sprite_attr: list[int] = [0] * 8  # 属性字节
        self.sprite_0_on_line: bool = False  # 当前 scanline 包含 sprite 0
        self.sprite_0_rendering: bool = False  # sprite 0 正在渲染中

        # Sprite evaluation 中间状态
        self._eval_n: int = 0  # 当前评估的 sprite 索引
        self._eval_m: int = 0  # 当前 sprite 内的字节偏移
        self._eval_count: int = 0  # 已找到的可见 sprite 数
        self._eval_state: int = 0  # 0=read Y, 1=copy bytes, 2=search done, 3=overflow check
        self._fetch_state: int = 0  # sprite fetch 状态机
        self._fetch_index: int = 0  # 当前 fetch 的 sprite 索引

        # 输出缓冲区
        self.frame_buffer: bytearray = bytearray(SCREEN_WIDTH * SCREEN_HEIGHT * 3)

    def connect_bus(self, bus: Bus) -> None:
        """连接 PPU 总线。"""
        self.bus = bus

    # ──────────────────────────────────────────────
    #  CPU 侧寄存器读写
    # ──────────────────────────────────────────────

    def cpu_read(self, addr: int) -> int:
        """CPU 读取 PPU 寄存器。"""
        if addr == PPUSTATUS:
            result = self.ppu_status & 0xE0
            self.ppu_status &= ~STATUS_VBLANK
            self.write_toggle = False
            return result
        elif addr == OAMDATA:
            return self.oam[self.oam_addr]
        elif addr == PPUDATA:
            if (self.vram_addr & 0x3FFF) >= 0x3F00:
                # Palette 读取立即返回，同时填充内部缓冲区
                result = self._ppu_bus_read(self.vram_addr & 0x3FFF)
                self.data_buffer = self._ppu_bus_read(
                    (self.vram_addr & 0x3FFF) - 0x1000
                )
            else:
                result = self.data_buffer
                self.data_buffer = self._ppu_bus_read(self.vram_addr & 0x3FFF)
            inc = 32 if self.ppu_ctrl & CTRL_VRAM_INCREMENT else 1
            self.vram_addr = (self.vram_addr + inc) & 0x7FFF
            return result
        return 0

    def cpu_write(self, addr: int, value: int) -> None:
        """CPU 写入 PPU 寄存器。"""
        if addr == PPUCTRL:
            self.ppu_ctrl = value
            # nametable 选择写入 temp_addr 的 bit 10-11
            self.temp_addr = (self.temp_addr & 0xF3FF) | ((value & 0x03) << 10)
        elif addr == PPUMASK:
            self.ppu_mask = value
        elif addr == OAMADDR:
            self.oam_addr = value & 0xFF
        elif addr == OAMDATA:
            self.oam[self.oam_addr] = value & 0xFF
            self.oam_addr = (self.oam_addr + 1) & 0xFF
        elif addr == PPUSCROLL:
            if not self.write_toggle:
                # 第一次写入：fine X + coarse X
                self.fine_x = value & 0x07
                self.temp_addr = (self.temp_addr & 0xFFE0) | (value >> 3)
            else:
                # 第二次写入：fine Y + coarse Y
                self.temp_addr = (self.temp_addr & 0x0C1F) | ((value & 0x07) << 12) | ((value & 0xF8) << 2)
            self.write_toggle = not self.write_toggle
        elif addr == PPUADDR:
            if not self.write_toggle:
                # 第一次写入：temp_addr 高 6 位
                self.temp_addr = (self.temp_addr & 0x00FF) | ((value & 0x3F) << 8)
            else:
                # 第二次写入：temp_addr 低 8 位，拷贝到 vram_addr
                self.temp_addr = (self.temp_addr & 0xFF00) | value
                self.vram_addr = self.temp_addr
            self.write_toggle = not self.write_toggle
        elif addr == PPUDATA:
            self._ppu_bus_write(self.vram_addr & 0x3FFF, value)
            inc = 32 if self.ppu_ctrl & CTRL_VRAM_INCREMENT else 1
            self.vram_addr = (self.vram_addr + inc) & 0x7FFF

    # ──────────────────────────────────────────────
    #  PPU 总线读写（地址空间解码）
    # ──────────────────────────────────────────────

    def _ppu_bus_read(self, addr: int) -> int:
        """PPU 地址空间读取，含 mapper CHR、nametable 镜像、palette 回卷。"""
        addr &= 0x3FFF
        if addr < 0x2000:
            # Pattern table: 转发给 mapper
            if self.bus and self.bus.mapper:
                return self.bus.mapper.ppu_read(addr)
            return 0
        elif addr < 0x3F00:
            return self.nametable[self._mirror_nametable(addr)]
        else:
            return self.palette[self._mirror_palette(addr)]

    def _ppu_bus_write(self, addr: int, value: int) -> None:
        """PPU 地址空间写入。"""
        addr &= 0x3FFF
        if addr < 0x2000:
            if self.bus and self.bus.mapper:
                self.bus.mapper.ppu_write(addr, value)
        elif addr < 0x3F00:
            self.nametable[self._mirror_nametable(addr)] = value & 0xFF
        else:
            self.palette[self._mirror_palette(addr)] = value & 0xFF

    def _mirror_nametable(self, addr: int) -> int:
        """Nametable 地址镜像（水平/垂直模式），返回 nametable 数组索引。"""
        addr = (addr - 0x2000) & 0x0FFF
        mirror_mode = 0
        if self.bus and self.bus.mapper and hasattr(self.bus.mapper, 'mirror_mode'):
            mirror_mode = self.bus.mapper.mirror_mode

        if mirror_mode == MIRROR_HORIZONTAL:
            if addr < 0x0800:
                return addr & 0x03FF  # NT0/NT1 → 物理 NT0
            return (addr & 0x03FF) + 0x0400  # NT2/NT3 → 物理 NT1
        else:  # MIRROR_VERTICAL
            return addr & 0x07FF  # NT0/NT2 → 物理 NT0，NT1/NT3 → 物理 NT1

    def _mirror_palette(self, addr: int) -> int:
        """Palette 地址镜像，返回 palette 数组索引。"""
        addr = (addr - 0x3F00) & 0x1F
        # $3F10/$3F14/$3F18/$3F1C → $3F00/$3F04/$3F08/$3F0C（sprite 镜像到 BG）
        if addr in (0x10, 0x14, 0x18, 0x1C):
            addr -= 0x10
        return addr

    # ──────────────────────────────────────────────
    #  调色板查找
    # ──────────────────────────────────────────────

    def _palette_rgb(self, index: int) -> tuple[int, int, int]:
        """从 palette RAM 索引获取 RGB 颜色。"""
        return NES_PALETTE[self.palette[index] & 0x3F]

    # ──────────────────────────────────────────────
    #  渲染管线
    # ──────────────────────────────────────────────

    def _is_rendering(self) -> bool:
        """是否正在渲染（BG 或 sprite 显示开启）。"""
        return bool(self.ppu_mask & (MASK_SHOW_BG | MASK_SHOW_SPR))

    def tick(self) -> None:
        """推进一个 PPU cycle。"""
        rendering = self._is_rendering()

        # ── 可见 scanline 和 pre-render scanline 的渲染逻辑 ──
        if rendering and -1 <= self.scanline <= 239:
            self._tick_render()

        # ── Pre-render scanline: 拷贝 Y 部分 ──
        if rendering and self.scanline == -1:
            if 280 <= self.cycle <= 304:
                self.vram_addr = (self.vram_addr & 0x041F) | (self.temp_addr & 0x7BE0)

        # ── VBlank 开始：scanline 241, cycle 1 ──
        if self.scanline == 241 and self.cycle == 1:
            self.ppu_status |= STATUS_VBLANK
            self.nmi_occurred = True

        # ── 推进 cycle/scanline 计数器 ──
        self.cycle += 1
        if self.cycle > 340:
            self.cycle = 0
            self.scanline += 1
            if self.scanline > 260:
                self.scanline = -1
                self.frame_complete = True
                self.ppu_status &= ~STATUS_VBLANK
                # 通知 mapper 一条扫描线完成
                if self.bus and self.bus.mapper:
                    self.bus.mapper.scanline()

    def _tick_render(self) -> None:
        """单个渲染 cycle 的处理（可见 scanline 0-239 + pre-render -1）。"""
        c = self.cycle

        # ── BG tile fetch（cycle 1-256 和 321-336）──
        if (1 <= c <= 256) or (321 <= c <= 336):
            self._shift_bg_registers()
            phase = (c - 1) % 8
            if phase == 0:
                self._load_bg_shift_registers()
                self._fetch_nt_byte()
            elif phase == 2:
                self._fetch_at_byte()
            elif phase == 4:
                self._fetch_tile_low()
            elif phase == 6:
                self._fetch_tile_high()

            # 每 8 个 cycle 结束后递增 coarse X
            if phase == 7:
                self._increment_coarse_x()

        # ── BG NT fetch（cycle 337-338，两个 dummy fetch）──
        if c in (337, 338):
            self._fetch_nt_byte()

        # ── Sprite evaluation（scanline 0-239, cycle 1-64 清零 secondary OAM）──
        if 0 <= self.scanline <= 239:
            if c == 1:
                self._clear_secondary_oam()
                self._eval_n = 0
                self._eval_m = 0
                self._eval_count = 0
                self._eval_state = 0
                self.sprite_0_on_line = False
            elif 65 <= c <= 256:
                self._tick_sprite_evaluation()

            # ── Sprite fetch（cycle 257-320）──
            if c == 256:
                self.sprite_count = self._eval_count
            if c == 257:
                self._load_sprite_shift_registers()
            elif 257 <= c <= 320:
                self._tick_sprite_fetch()

            # ── 像素输出（cycle 1-256）──
            if 1 <= c <= 256:
                self._tick_sprite_x_counters()
                self._output_pixel(c - 1)

        # ── scanline 结束：递增 Y ──
        if c == 256 and 0 <= self.scanline <= 239:
            self._increment_fine_y()

        # ── cycle 257: 拷贝 X 部分 ──
        if c == 257 and self._is_rendering():
            self.vram_addr = (self.vram_addr & 0x7BE0) | (self.temp_addr & 0x041F)

    # ──────────────────────────────────────────────
    #  BG 渲染辅助
    # ──────────────────────────────────────────────

    def _fetch_nt_byte(self) -> None:
        """Fetch nametable byte。"""
        addr = 0x2000 | (self.vram_addr & 0x0FFF)
        self.nt_byte = self._ppu_bus_read(addr)

    def _fetch_at_byte(self) -> None:
        """Fetch attribute table byte。"""
        addr = (
            0x23C0
            | (self.vram_addr & 0x0C00)
            | ((self.vram_addr >> 4) & 0x38)
            | ((self.vram_addr >> 2) & 0x07)
        )
        at = self._ppu_bus_read(addr)
        shift = ((self.vram_addr >> 4) & 4) | (self.vram_addr & 2)
        self.at_byte = ((at >> shift) & 3) << 2

    def _fetch_tile_low(self) -> None:
        """Fetch pattern table low plane byte。"""
        fine_y = (self.vram_addr >> 12) & 7
        bg_pattern = 0x1000 if self.ppu_ctrl & CTRL_BG_PATTERN else 0
        addr = bg_pattern + self.nt_byte * 16 + fine_y
        self.tile_low = self._ppu_bus_read(addr)

    def _fetch_tile_high(self) -> None:
        """Fetch pattern table high plane byte。"""
        fine_y = (self.vram_addr >> 12) & 7
        bg_pattern = 0x1000 if self.ppu_ctrl & CTRL_BG_PATTERN else 0
        addr = bg_pattern + self.nt_byte * 16 + fine_y + 8
        self.tile_high = self._ppu_bus_read(addr)

    def _load_bg_shift_registers(self) -> None:
        """将 fetch 的 tile 数据加载到移位寄存器低 8 位。"""
        self.bg_shift_low = (self.bg_shift_low & 0xFF00) | self.tile_low
        self.bg_shift_high = (self.bg_shift_high & 0xFF00) | self.tile_high
        self.at_latch_low = bool(self.at_byte & 0x04)
        self.at_latch_high = bool(self.at_byte & 0x08)

    def _shift_bg_registers(self) -> None:
        """移位 BG 寄存器，准备输出下一像素。"""
        self.bg_shift_low <<= 1
        self.bg_shift_high <<= 1
        self.at_shift_low = (self.at_shift_low << 1) | int(self.at_latch_low)
        self.at_shift_high = (self.at_shift_high << 1) | int(self.at_latch_high)

    def _increment_coarse_x(self) -> None:
        """递增 loopy v 的 coarse X（含 nametable 切换）。"""
        if self.vram_addr & 0x001F == 31:
            self.vram_addr = (self.vram_addr & ~0x001F) ^ 0x0400
        else:
            self.vram_addr += 1

    def _increment_fine_y(self) -> None:
        """递增 loopy v 的 fine Y（含 coarse Y 溢出和 nametable 切换）。"""
        if self.vram_addr & 0x7000 != 0x7000:
            self.vram_addr += 0x1000
        else:
            self.vram_addr &= ~0x7000
            coarse_y = (self.vram_addr >> 5) & 0x1F
            if coarse_y == 29:
                coarse_y = 0
                self.vram_addr ^= 0x0800
            elif coarse_y == 31:
                coarse_y = 0
            else:
                coarse_y += 1
            self.vram_addr = (self.vram_addr & ~0x03E0) | (coarse_y << 5)

    # ──────────────────────────────────────────────
    #  Sprite 渲染
    # ──────────────────────────────────────────────

    def _clear_secondary_oam(self) -> None:
        """清零 secondary OAM。"""
        for i in range(32):
            self.secondary_oam[i] = 0xFF

    def _tick_sprite_evaluation(self) -> None:
        """Sprite evaluation 状态机（每 cycle 处理一步）。"""
        if self._eval_state == 0:
            # 读取当前 sprite 的 Y 坐标
            y = self.oam[self._eval_n * 4]
            self.secondary_oam[self._eval_count * 4] = y
            # 检查 sprite 0
            if self._eval_n == 0:
                self.sprite_0_on_line = True
            # 检查是否在当前 scanline 范围内
            sprite_height = 16 if self.ppu_ctrl & CTRL_SPRITE_SIZE else 8
            scanline_y = self.scanline
            if 0 <= (scanline_y - y) < sprite_height:
                self._eval_state = 1
                self._eval_m = 1
                # 复制剩余 3 字节
                for m in range(1, 4):
                    self.secondary_oam[self._eval_count * 4 + m] = self.oam[self._eval_n * 4 + m]
                self._eval_count += 1
                if self._eval_count == 8:
                    self._eval_state = 3  # 检查溢出
                else:
                    self._eval_state = 0
                    self._eval_n += 1
                    if self._eval_n == 64:
                        self._eval_state = 2
            else:
                if self._eval_n == 0:
                    self.sprite_0_on_line = False
                self._eval_n += 1
                if self._eval_n == 64:
                    self._eval_state = 2
        elif self._eval_state == 2:
            # 搜索完成
            pass
        elif self._eval_state == 3:
            # 溢出检查：继续读取 Y 判断是否有更多可见 sprite
            y = self.oam[self._eval_n * 4]
            sprite_height = 16 if self.ppu_ctrl & CTRL_SPRITE_SIZE else 8
            scanline_y = self.scanline
            if 0 <= (scanline_y - y) < sprite_height:
                self.ppu_status |= STATUS_OVERFLOW
                self._eval_state = 2
            else:
                self._eval_n += 4  # 跳过剩余 3 字节 + 下一个 Y
                if self._eval_n >= 64:
                    self._eval_state = 2

    def _load_sprite_shift_registers(self) -> None:
        """根据 secondary OAM 数据，预取 sprite pattern 并加载到移位寄存器。"""
        for i in range(8):
            if i < self._eval_count:
                y = self.secondary_oam[i * 4]
                tile_idx = self.secondary_oam[i * 4 + 1]
                attr = self.secondary_oam[i * 4 + 2]
                x = self.secondary_oam[i * 4 + 3]
                self.sprite_attr[i] = attr
                self.sprite_x_counter[i] = x

                # 计算 pattern 地址
                sprite_height = 16 if self.ppu_ctrl & CTRL_SPRITE_SIZE else 8
                row = self.scanline - y
                if sprite_height == 16:
                    # 8x16: bit0 选择 pattern table
                    table = (tile_idx & 1) * 0x1000
                    tile_idx &= 0xFE
                    if row >= 8:
                        row -= 8
                        tile_idx += 1
                else:
                    table = 0x1000 if self.ppu_ctrl & CTRL_SPRITE_PATTERN else 0

                # Vertical flip
                if attr & 0x80:
                    row = (sprite_height - 1) - row

                addr = table + tile_idx * 16 + row
                low = self._ppu_bus_read(addr)
                high = self._ppu_bus_read(addr + 8)

                # Horizontal flip
                if attr & 0x40:
                    low = self._reverse_byte(low)
                    high = self._reverse_byte(high)

                self.sprite_shift_low[i] = low
                self.sprite_shift_high[i] = high

                # 标记 sprite 0
                if i == 0 and self.sprite_0_on_line:
                    self.sprite_0_rendering = True
            else:
                self.sprite_shift_low[i] = 0
                self.sprite_shift_high[i] = 0
                self.sprite_x_counter[i] = 0xFF
                self.sprite_attr[i] = 0

    def _tick_sprite_x_counters(self) -> None:
        """递减非零 sprite X 计数器。"""
        for i in range(self.sprite_count):
            if self.sprite_x_counter[i] > 0:
                self.sprite_x_counter[i] -= 1

    def _tick_sprite_fetch(self) -> None:
        """Sprite fetch 阶段的 dummy 读取（cycle 257-320）。"""
        # 实际的 pattern 数据已在 _load_sprite_shift_registers 中预取
        # 这里只需要占位，保持时序正确
        pass

    @staticmethod
    def _reverse_byte(b: int) -> int:
        """反转一个字节的位序（用于 horizontal flip）。"""
        b = ((b & 0xF0) >> 4) | ((b & 0x0F) << 4)
        b = ((b & 0xCC) >> 2) | ((b & 0x33) << 2)
        b = ((b & 0xAA) >> 1) | ((b & 0x55) << 1)
        return b

    def _output_pixel(self, x: int) -> None:
        """输出一个像素到 frame_buffer。"""
        if self.scanline < 0 or self.scanline >= SCREEN_HEIGHT:
            return

        # BG 像素
        bg_pixel = 0
        bg_palette = 0
        if self.ppu_mask & MASK_SHOW_BG:
            if x >= 8 or self.ppu_mask & MASK_SHOW_LEFT_BG:
                bit = 15 - self.fine_x
                p0 = (self.bg_shift_low >> bit) & 1
                p1 = (self.bg_shift_high >> bit) & 1
                bg_pixel = (p1 << 1) | p0
                if bg_pixel:
                    a0 = (self.at_shift_low >> (7 - self.fine_x)) & 1
                    a1 = (self.at_shift_high >> (7 - self.fine_x)) & 1
                    bg_palette = (a1 << 1) | a0

        # Sprite 像素
        spr_pixel = 0
        spr_palette = 0
        spr_priority = 0  # 0=front, 1=back
        if self.ppu_mask & MASK_SHOW_SPR:
            if x >= 8 or self.ppu_mask & MASK_SHOW_LEFT_SPR:
                for i in range(self.sprite_count):
                    if self.sprite_x_counter[i] == 0:
                        p0 = (self.sprite_shift_low[i] >> 7) & 1
                        p1 = (self.sprite_shift_high[i] >> 7) & 1
                        spr_pixel = (p1 << 1) | p0
                        if spr_pixel:
                            spr_palette = (self.sprite_attr[i] & 0x03) + 4
                            spr_priority = (self.sprite_attr[i] >> 5) & 1
                            # Sprite 0 hit 检测
                            if (i == 0 and self.sprite_0_rendering
                                    and bg_pixel and x < 255):
                                self.ppu_status |= STATUS_SPRITE0_HIT
                            break

        # 优先级混合
        final_pixel = 0
        final_palette = 0
        if bg_pixel and spr_pixel:
            final_pixel = spr_pixel if spr_priority == 0 else bg_pixel
            final_palette = spr_palette if spr_priority == 0 else bg_palette
        elif bg_pixel:
            final_pixel = bg_pixel
            final_palette = bg_palette
        elif spr_pixel:
            final_pixel = spr_pixel
            final_palette = spr_palette

        # 调色板索引 → RGB
        if final_pixel == 0:
            palette_idx = 0  # 通用背景色
        else:
            palette_idx = 4 * final_palette + final_pixel
        r, g, b = self._palette_rgb(palette_idx)

        # 写入 frame_buffer
        offset = (self.scanline * SCREEN_WIDTH + x) * 3
        self.frame_buffer[offset] = r
        self.frame_buffer[offset + 1] = g
        self.frame_buffer[offset + 2] = b

    # ──────────────────────────────────────────────
    #  帧缓冲
    # ──────────────────────────────────────────────

    def get_frame_buffer(self) -> bytearray:
        """获取当前帧的 RGB 缓冲区。"""
        return self.frame_buffer
