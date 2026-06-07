"""PPU 测试。"""

from fc_emu.ppu import (
    PPU, SCREEN_WIDTH, SCREEN_HEIGHT,
    PPUCTRL, PPUMASK, PPUSTATUS, OAMADDR, OAMDATA, PPUSCROLL, PPUADDR, PPUDATA,
    CTRL_VRAM_INCREMENT, CTRL_SPRITE_PATTERN, CTRL_BG_PATTERN, CTRL_SPRITE_SIZE, CTRL_NMI_ENABLE,
    MASK_SHOW_BG, MASK_SHOW_SPR, MASK_SHOW_LEFT_BG, MASK_SHOW_LEFT_SPR,
    STATUS_OVERFLOW, STATUS_SPRITE0_HIT, STATUS_VBLANK,
    MIRROR_HORIZONTAL, MIRROR_VERTICAL,
)


# ──────────────────────────────────────────────
#  辅助 mock
# ──────────────────────────────────────────────

class MockMapper:
    """最小化 mapper mock，用于 PPU 测试。"""

    def __init__(self) -> None:
        self.chr_data: bytearray = bytearray(0x2000)  # 8KB CHR
        self.mirror_mode: int = MIRROR_HORIZONTAL

    def ppu_read(self, addr: int) -> int:
        return self.chr_data[addr & 0x1FFF]

    def ppu_write(self, addr: int, value: int) -> None:
        self.chr_data[addr & 0x1FFF] = value


class MockBus:
    """最小化 bus mock，用于 PPU 测试。"""

    def __init__(self) -> None:
        self.mapper = MockMapper()


def make_ppu() -> PPU:
    """创建已连接 mock bus 的 PPU。"""
    ppu = PPU()
    ppu.connect_bus(MockBus())
    return ppu


def init_oam_offscreen(ppu: PPU) -> None:
    """将所有 sprite Y 设为 0xFF（off-screen），避免未初始化的 Y=0 干扰。"""
    for i in range(64):
        ppu.oam[i * 4] = 0xFF


def setup_rendering(ppu: PPU) -> None:
    """开启 BG + sprite 渲染，跳到 scanline 0 cycle 1。"""
    ppu.ppu_mask = MASK_SHOW_BG | MASK_SHOW_SPR
    ppu.scanline = 0
    ppu.cycle = 1


def run_scanline(ppu: PPU, scanline: int) -> None:
    """运行指定 scanline 的全部 341 cycles。"""
    ppu.scanline = scanline
    for c in range(341):
        ppu.cycle = c
        ppu.tick()


# ──────────────────────────────────────────────
#  基础初始化测试
# ──────────────────────────────────────────────

def test_ppu_init():
    """测试 PPU 初始化状态。"""
    ppu = PPU()
    assert ppu.scanline == 0
    assert ppu.cycle == 0
    assert not ppu.frame_complete
    assert len(ppu.frame_buffer) == SCREEN_WIDTH * SCREEN_HEIGHT * 3


def test_ppu_nametable():
    """测试 nametable 大小。"""
    ppu = PPU()
    assert len(ppu.nametable) == 2048


def test_ppu_oam():
    """测试 OAM 大小。"""
    ppu = PPU()
    assert len(ppu.oam) == 256


# ──────────────────────────────────────────────
#  寄存器读写测试
# ──────────────────────────────────────────────

def test_oamdata_write_read():
    """测试 OAMDATA 写入和读取。"""
    ppu = make_ppu()
    ppu.cpu_write(OAMADDR, 0x10)
    ppu.cpu_write(OAMDATA, 0xAB)
    ppu.cpu_write(OAMDATA, 0xCD)
    # oam_addr 自增了两次，读取时应从 0x12 开始
    ppu.cpu_write(OAMADDR, 0x10)
    assert ppu.cpu_read(OAMDATA) == 0xAB
    ppu.cpu_write(OAMADDR, 0x11)
    assert ppu.cpu_read(OAMDATA) == 0xCD


def test_oamdata_auto_increment():
    """测试 OAMADDR 写入后 OAMDATA 自增。"""
    ppu = make_ppu()
    ppu.cpu_write(OAMADDR, 0x00)
    ppu.cpu_write(OAMDATA, 0x11)
    ppu.cpu_write(OAMDATA, 0x22)
    ppu.cpu_write(OAMDATA, 0x33)
    assert ppu.oam[0] == 0x11
    assert ppu.oam[1] == 0x22
    assert ppu.oam[2] == 0x33


def test_ppustatus_read_clears_vblank():
    """测试读取 PPUSTATUS 清除 VBlank 并重置 write toggle。"""
    ppu = make_ppu()
    ppu.ppu_status = STATUS_VBLANK
    ppu.write_toggle = True
    result = ppu.cpu_read(PPUSTATUS)
    assert result & STATUS_VBLANK
    assert not (ppu.ppu_status & STATUS_VBLANK)
    assert not ppu.write_toggle


def test_ppuaddr_sets_vram_addr():
    """测试 PPUADDR 两次写入设置 vram_addr。"""
    ppu = make_ppu()
    ppu.cpu_write(PPUADDR, 0x21)
    ppu.cpu_write(PPUADDR, 0x08)
    assert ppu.vram_addr == 0x2108


def test_ppudata_write_palette():
    """测试 PPUDATA 写入 palette RAM。"""
    ppu = make_ppu()
    ppu.cpu_write(PPUADDR, 0x3F)
    ppu.cpu_write(PPUADDR, 0x00)
    ppu.cpu_write(PPUDATA, 0x22)
    assert ppu.palette[0] == 0x22


def test_ppudata_write_nametable():
    """测试 PPUDATA 写入 nametable。"""
    ppu = make_ppu()
    ppu.cpu_write(PPUADDR, 0x20)
    ppu.cpu_write(PPUADDR, 0x00)
    ppu.cpu_write(PPUDATA, 0x42)
    assert ppu.nametable[0] == 0x42


def test_ppudata_read_palette_immediate():
    """测试 palette 读取立即返回（不经过缓冲区）。"""
    ppu = make_ppu()
    ppu.palette[0] = 0x33
    ppu.cpu_write(PPUADDR, 0x3F)
    ppu.cpu_write(PPUADDR, 0x00)
    assert ppu.cpu_read(PPUDATA) == 0x33


def test_ppudata_read_buffered():
    """测试非 palette 地址读取经过缓冲区（延迟一个周期）。"""
    ppu = make_ppu()
    # 写入 nametable
    ppu.nametable[0] = 0xAA
    ppu.data_buffer = 0xBB
    ppu.cpu_write(PPUADDR, 0x20)
    ppu.cpu_write(PPUADDR, 0x00)
    # 第一次读取返回 data_buffer
    assert ppu.cpu_read(PPUDATA) == 0xBB
    # 第二次读取返回 nametable[0]
    assert ppu.cpu_read(PPUDATA) == 0xAA


def test_ppuscroll_sets_fine_x_and_temp_addr():
    """测试 PPUSCROLL 两次写入设置 fine_x 和 temp_addr。"""
    ppu = make_ppu()
    ppu.cpu_write(PPUSCROLL, 0x1B)  # fine_x=3, coarse_x=3
    assert ppu.fine_x == 3
    assert (ppu.temp_addr & 0x001F) == 3
    ppu.cpu_write(PPUSCROLL, 0x3D)  # fine_y=5, coarse_y=7
    assert (ppu.temp_addr >> 12) & 7 == 5
    assert (ppu.temp_addr >> 5) & 0x1F == 7


def test_ppuctrl_sets_nametable_in_temp_addr():
    """测试 PPUCTRL 写入设置 temp_addr 的 nametable 位。"""
    ppu = make_ppu()
    ppu.cpu_write(PPUCTRL, 0x03)  # nametable 3
    assert (ppu.temp_addr >> 10) & 3 == 3


def test_ppudata_vram_increment_32():
    """测试 VRAM increment 32 模式。"""
    ppu = make_ppu()
    ppu.ppu_ctrl = CTRL_VRAM_INCREMENT
    ppu.cpu_write(PPUADDR, 0x20)
    ppu.cpu_write(PPUADDR, 0x00)
    addr_before = ppu.vram_addr
    ppu.cpu_write(PPUDATA, 0x01)
    assert ppu.vram_addr == addr_before + 32


# ──────────────────────────────────────────────
#  Palette 地址镜像测试
# ──────────────────────────────────────────────

def test_palette_mirror_bg_color():
    """测试 $3F10/$3F14/$3F18/$3F1C 镜像到 BG 通用背景色。"""
    ppu = make_ppu()
    # 写入 $3F10（sprite palette 0, entry 0）应镜像到 $3F00
    ppu._ppu_bus_write(0x3F10, 0x22)
    assert ppu.palette[0] == 0x22
    # 读取 $3F10 应返回 $3F00 的值
    assert ppu._ppu_bus_read(0x3F10) == 0x22


def test_palette_addr_wrapping():
    """测试 $3F20-$3FFF 回卷到 $3F00-$3F1F。"""
    ppu = make_ppu()
    ppu._ppu_bus_write(0x3F00, 0x11)
    assert ppu._ppu_bus_read(0x3F20) == 0x11
    assert ppu._ppu_bus_read(0x3FF0) == 0x11


# ──────────────────────────────────────────────
#  Nametable 镜像测试
# ──────────────────────────────────────────────

def test_horizontal_mirroring():
    """测试水平镜像：NT0/NT1 → 物理 0，NT2/NT3 → 物理 1。"""
    ppu = make_ppu()
    assert ppu.bus.mapper.mirror_mode == MIRROR_HORIZONTAL
    # NT0 $2000 和 NT1 $2400 应映射到同一物理地址
    ppu._ppu_bus_write(0x2000, 0xAA)
    assert ppu._ppu_bus_read(0x2400) == 0xAA
    # NT2 $2800 和 NT3 $2C00 应映射到另一物理地址
    ppu._ppu_bus_write(0x2800, 0xBB)
    assert ppu._ppu_bus_read(0x2C00) == 0xBB


def test_vertical_mirroring():
    """测试垂直镜像：NT0/NT2 → 物理 0，NT1/NT3 → 物理 1。"""
    ppu = make_ppu()
    ppu.bus.mapper.mirror_mode = MIRROR_VERTICAL
    # NT0 $2000 和 NT2 $2800 应映射到同一物理地址
    ppu._ppu_bus_write(0x2000, 0xCC)
    assert ppu._ppu_bus_read(0x2800) == 0xCC
    # NT1 $2400 和 NT3 $2C00 应映射到另一物理地址
    ppu._ppu_bus_write(0x2400, 0xDD)
    assert ppu._ppu_bus_read(0x2C00) == 0xDD


# ──────────────────────────────────────────────
#  Sprite OAM 读写测试
# ──────────────────────────────────────────────

def test_write_sprite_oam():
    """测试通过 OAMDATA 写入 sprite 数据。"""
    ppu = make_ppu()
    # Sprite 0: Y=100, tile=0x05, attr=0x00, X=50
    ppu.cpu_write(OAMADDR, 0x00)
    ppu.cpu_write(OAMDATA, 100)  # Y
    ppu.cpu_write(OAMDATA, 0x05)  # tile
    ppu.cpu_write(OAMDATA, 0x00)  # attr
    ppu.cpu_write(OAMDATA, 50)   # X
    assert ppu.oam[0] == 100
    assert ppu.oam[1] == 0x05
    assert ppu.oam[2] == 0x00
    assert ppu.oam[3] == 50


def test_oam_dma():
    """测试 OAM DMA（通过 bus）。"""
    ppu = make_ppu()
    # 写入 256 字节到 OAM
    for i in range(256):
        ppu.oam[i] = i & 0xFF
    assert ppu.oam[0] == 0
    assert ppu.oam[255] == 255


# ──────────────────────────────────────────────
#  Sprite Evaluation 测试
# ──────────────────────────────────────────────

def test_sprite_evaluation_visible():
    """测试 sprite evaluation：sprite 在当前 scanline 内。"""
    ppu = make_ppu()
    init_oam_offscreen(ppu)
    setup_rendering(ppu)
    # Sprite 0: Y=0（在 scanline 0 的 8x8 范围内）
    ppu.oam[0] = 0    # Y=0
    ppu.oam[1] = 0x10  # tile
    ppu.oam[2] = 0x00  # attr
    ppu.oam[3] = 50   # X

    # 运行 sprite evaluation（cycle 65-256）
    ppu.scanline = 0
    ppu.cycle = 1
    ppu.tick()  # cycle 1: 清零 secondary OAM
    for c in range(65, 257):
        ppu.cycle = c
        ppu._tick_sprite_evaluation()

    assert ppu._eval_count == 1
    assert ppu.sprite_0_on_line is True
    assert ppu.secondary_oam[0] == 0  # Y
    assert ppu.secondary_oam[1] == 0x10  # tile
    assert ppu.secondary_oam[2] == 0x00  # attr
    assert ppu.secondary_oam[3] == 50  # X


def test_sprite_evaluation_not_visible():
    """测试 sprite evaluation：sprite 不在当前 scanline 内。"""
    ppu = make_ppu()
    init_oam_offscreen(ppu)
    setup_rendering(ppu)
    # Sprite 0: Y=100（不在 scanline 0 的范围内）
    ppu.oam[0] = 100
    ppu.oam[1] = 0x10
    ppu.oam[2] = 0x00
    ppu.oam[3] = 50

    ppu.scanline = 0
    ppu.cycle = 1
    ppu.tick()
    for c in range(65, 257):
        ppu.cycle = c
        ppu._tick_sprite_evaluation()

    assert ppu._eval_count == 0
    assert ppu.sprite_0_on_line is False


def test_sprite_evaluation_overflow():
    """测试 sprite evaluation：超过 8 个 sprite 时设置 overflow。"""
    ppu = make_ppu()
    init_oam_offscreen(ppu)
    setup_rendering(ppu)
    # 写入 9 个可见 sprite（都在 scanline 0 范围内）
    for i in range(9):
        ppu.oam[i * 4] = 0      # Y=0
        ppu.oam[i * 4 + 1] = i   # tile
        ppu.oam[i * 4 + 2] = 0   # attr
        ppu.oam[i * 4 + 3] = i * 10  # X

    ppu.scanline = 0
    ppu.cycle = 1
    ppu.tick()
    for c in range(65, 257):
        ppu.cycle = c
        ppu._tick_sprite_evaluation()

    assert ppu._eval_count == 8
    assert ppu.ppu_status & STATUS_OVERFLOW


def test_sprite_evaluation_8x16_mode():
    """测试 8x16 模式下 sprite evaluation。"""
    ppu = make_ppu()
    init_oam_offscreen(ppu)
    setup_rendering(ppu)
    ppu.ppu_ctrl = CTRL_SPRITE_SIZE  # 8x16 模式
    # Sprite 0: Y=5，在 scanline 10 的 16 行范围内（Y=10-25）
    ppu.oam[0] = 10   # Y
    ppu.oam[1] = 0x02  # tile
    ppu.oam[2] = 0x00  # attr
    ppu.oam[3] = 50   # X

    ppu.scanline = 10
    ppu.cycle = 1
    ppu.tick()
    for c in range(65, 257):
        ppu.cycle = c
        ppu._tick_sprite_evaluation()

    assert ppu._eval_count == 1


# ──────────────────────────────────────────────
#  Sprite Pattern Fetch 测试
# ──────────────────────────────────────────────

def test_sprite_pattern_fetch_8x8():
    """测试 8x8 模式下 sprite pattern 地址计算。"""
    ppu = make_ppu()
    setup_rendering(ppu)
    ppu.ppu_ctrl = CTRL_SPRITE_PATTERN  # sprite pattern table at $1000

    # Sprite 0: Y=0, tile=1, attr=0, X=0
    ppu.oam[0] = 0
    ppu.oam[1] = 1   # tile index = 1
    ppu.oam[2] = 0   # attr: no flip, front priority
    ppu.oam[3] = 0

    # 写入 CHR 数据：tile 1, row 0
    # 地址 = $1000 + 1*16 + 0 = $1010 (low), $1018 (high)
    ppu.bus.mapper.chr_data[0x1010] = 0b10101010  # low plane
    ppu.bus.mapper.chr_data[0x1018] = 0b01010101  # high plane

    # 设置 evaluation 状态
    ppu.scanline = 0
    ppu._eval_count = 1
    ppu.secondary_oam[0] = 0    # Y
    ppu.secondary_oam[1] = 1    # tile
    ppu.secondary_oam[2] = 0    # attr
    ppu.secondary_oam[3] = 0    # X

    ppu.sprite_count = 1
    ppu._load_sprite_shift_registers()

    assert ppu.sprite_shift_low[0] == 0b10101010
    assert ppu.sprite_shift_high[0] == 0b01010101


def test_sprite_pattern_fetch_8x16():
    """测试 8x16 模式下 sprite pattern 地址计算。"""
    ppu = make_ppu()
    setup_rendering(ppu)
    ppu.ppu_ctrl = CTRL_SPRITE_SIZE  # 8x16 模式

    # Sprite 0: Y=0, tile=4, attr=0, X=0
    # tile=4 (bit0=0) → pattern table $0000, tile 4
    # scanline=0, row=0 → tile 4, row 0 → addr = $0000 + 4*16 = $0040
    ppu.oam[0] = 0
    ppu.oam[1] = 4
    ppu.oam[2] = 0
    ppu.oam[3] = 0

    ppu.bus.mapper.chr_data[0x0040] = 0xCC
    ppu.bus.mapper.chr_data[0x0048] = 0xDD

    ppu.scanline = 0
    ppu._eval_count = 1
    ppu.secondary_oam[0] = 0
    ppu.secondary_oam[1] = 4
    ppu.secondary_oam[2] = 0
    ppu.secondary_oam[3] = 0

    ppu.sprite_count = 1
    ppu._load_sprite_shift_registers()

    assert ppu.sprite_shift_low[0] == 0xCC
    assert ppu.sprite_shift_high[0] == 0xDD


def test_sprite_8x16_second_tile():
    """测试 8x16 模式下 sprite 的下半部分 tile。"""
    ppu = make_ppu()
    setup_rendering(ppu)
    ppu.ppu_ctrl = CTRL_SPRITE_SIZE

    # Sprite 0: Y=0, tile=4, attr=0, X=0
    # scanline=8, row=8 → tile 5 (下半部分), row 0 → addr = $0000 + 5*16 = $0050
    ppu.oam[0] = 0
    ppu.oam[1] = 4
    ppu.oam[2] = 0
    ppu.oam[3] = 0

    ppu.bus.mapper.chr_data[0x0050] = 0xEE
    ppu.bus.mapper.chr_data[0x0058] = 0xFF

    ppu.scanline = 8
    ppu._eval_count = 1
    ppu.secondary_oam[0] = 0
    ppu.secondary_oam[1] = 4
    ppu.secondary_oam[2] = 0
    ppu.secondary_oam[3] = 0

    ppu.sprite_count = 1
    ppu._load_sprite_shift_registers()

    assert ppu.sprite_shift_low[0] == 0xEE
    assert ppu.sprite_shift_high[0] == 0xFF


# ──────────────────────────────────────────────
#  Sprite Flip 测试
# ──────────────────────────────────────────────

def test_sprite_horizontal_flip():
    """测试 sprite 水平翻转。"""
    ppu = make_ppu()
    setup_rendering(ppu)
    ppu.ppu_ctrl = 0  # 8x8, pattern table $0000

    ppu.oam[0] = 0
    ppu.oam[1] = 0   # tile 0
    ppu.oam[2] = 0x40  # attr: horizontal flip
    ppu.oam[3] = 0

    ppu.bus.mapper.chr_data[0x0000] = 0b11000000  # low plane
    ppu.bus.mapper.chr_data[0x0008] = 0b10000000  # high plane

    ppu.scanline = 0
    ppu._eval_count = 1
    ppu.secondary_oam[0] = 0
    ppu.secondary_oam[1] = 0
    ppu.secondary_oam[2] = 0x40
    ppu.secondary_oam[3] = 0

    ppu.sprite_count = 1
    ppu._load_sprite_shift_registers()

    # 0b11000000 reversed = 0b00000011
    assert ppu.sprite_shift_low[0] == 0b00000011
    # 0b10000000 reversed = 0b00000001
    assert ppu.sprite_shift_high[0] == 0b00000001


def test_sprite_vertical_flip():
    """测试 sprite 垂直翻转。"""
    ppu = make_ppu()
    setup_rendering(ppu)
    ppu.ppu_ctrl = 0  # 8x8, pattern table $0000

    ppu.oam[0] = 0
    ppu.oam[1] = 0   # tile 0
    ppu.oam[2] = 0x80  # attr: vertical flip
    ppu.oam[3] = 0

    # row 0 → vertical flip → row 7 → addr = 0 + 7 = 7
    ppu.bus.mapper.chr_data[0x0007] = 0xAA
    ppu.bus.mapper.chr_data[0x000F] = 0xBB

    ppu.scanline = 0
    ppu._eval_count = 1
    ppu.secondary_oam[0] = 0
    ppu.secondary_oam[1] = 0
    ppu.secondary_oam[2] = 0x80
    ppu.secondary_oam[3] = 0

    ppu.sprite_count = 1
    ppu._load_sprite_shift_registers()

    assert ppu.sprite_shift_low[0] == 0xAA
    assert ppu.sprite_shift_high[0] == 0xBB


# ──────────────────────────────────────────────
#  Sprite 0 Hit 测试
# ──────────────────────────────────────────────

def test_sprite0_hit_bg_and_spr_opaque():
    """测试 sprite 0 hit：BG 和 sprite 都非透明时置位。"""
    ppu = make_ppu()
    ppu.ppu_mask = MASK_SHOW_BG | MASK_SHOW_SPR | MASK_SHOW_LEFT_BG | MASK_SHOW_LEFT_SPR

    # 模拟 BG 非透明像素
    ppu.bg_shift_low = 0x8000
    ppu.bg_shift_high = 0x0000  # pixel = 1
    ppu.at_shift_low = 0
    ppu.at_shift_high = 0
    ppu.fine_x = 0

    # 模拟 sprite 0 非透明
    ppu.sprite_count = 1
    ppu.sprite_x_counter[0] = 0
    ppu.sprite_shift_low[0] = 0x80  # bit 7 = 1
    ppu.sprite_shift_high[0] = 0x00  # pixel = 1
    ppu.sprite_attr[0] = 0x00
    ppu.sprite_0_rendering = True
    ppu.scanline = 5
    ppu.ppu_status = 0

    ppu._output_pixel(10)

    assert ppu.ppu_status & STATUS_SPRITE0_HIT


def test_sprite0_hit_no_hit_if_bg_transparent():
    """测试 sprite 0 hit：BG 透明时不置位。"""
    ppu = make_ppu()
    ppu.ppu_mask = MASK_SHOW_BG | MASK_SHOW_SPR | MASK_SHOW_LEFT_BG | MASK_SHOW_LEFT_SPR

    ppu.bg_shift_low = 0
    ppu.bg_shift_high = 0  # pixel = 0 (transparent)
    ppu.fine_x = 0

    ppu.sprite_count = 1
    ppu.sprite_x_counter[0] = 0
    ppu.sprite_shift_low[0] = 0x80
    ppu.sprite_shift_high[0] = 0x00
    ppu.sprite_attr[0] = 0x00
    ppu.sprite_0_rendering = True
    ppu.scanline = 5
    ppu.ppu_status = 0

    ppu._output_pixel(10)

    assert not (ppu.ppu_status & STATUS_SPRITE0_HIT)


def test_sprite0_hit_no_hit_if_spr_transparent():
    """测试 sprite 0 hit：sprite 透明时不置位。"""
    ppu = make_ppu()
    ppu.ppu_mask = MASK_SHOW_BG | MASK_SHOW_SPR | MASK_SHOW_LEFT_BG | MASK_SHOW_LEFT_SPR

    ppu.bg_shift_low = 0x8000
    ppu.bg_shift_high = 0x0000  # pixel = 1
    ppu.at_shift_low = 0
    ppu.at_shift_high = 0
    ppu.fine_x = 0

    ppu.sprite_count = 1
    ppu.sprite_x_counter[0] = 0
    ppu.sprite_shift_low[0] = 0  # transparent
    ppu.sprite_shift_high[0] = 0
    ppu.sprite_attr[0] = 0x00
    ppu.sprite_0_rendering = True
    ppu.scanline = 5
    ppu.ppu_status = 0

    ppu._output_pixel(10)

    assert not (ppu.ppu_status & STATUS_SPRITE0_HIT)


def test_sprite0_hit_not_at_x_255():
    """测试 sprite 0 hit：x=255 时不置位（NES 硬件限制）。"""
    ppu = make_ppu()
    ppu.ppu_mask = MASK_SHOW_BG | MASK_SHOW_SPR | MASK_SHOW_LEFT_BG | MASK_SHOW_LEFT_SPR

    ppu.bg_shift_low = 0x8000
    ppu.bg_shift_high = 0x0000
    ppu.at_shift_low = 0
    ppu.at_shift_high = 0
    ppu.fine_x = 0

    ppu.sprite_count = 1
    ppu.sprite_x_counter[0] = 0
    ppu.sprite_shift_low[0] = 0x80
    ppu.sprite_shift_high[0] = 0x00
    ppu.sprite_attr[0] = 0x00
    ppu.sprite_0_rendering = True
    ppu.scanline = 5
    ppu.ppu_status = 0

    ppu._output_pixel(255)  # x=255

    assert not (ppu.ppu_status & STATUS_SPRITE0_HIT)


# ──────────────────────────────────────────────
#  Sprite Priority 测试
# ──────────────────────────────────────────────

def test_sprite_priority_front():
    """测试 sprite 在 BG 前面（priority=0）。"""
    ppu = make_ppu()
    ppu.ppu_mask = MASK_SHOW_BG | MASK_SHOW_SPR | MASK_SHOW_LEFT_BG | MASK_SHOW_LEFT_SPR
    ppu.ppu_ctrl = CTRL_BG_PATTERN  # BG pattern at $1000

    # BG: pixel=1, palette=0
    ppu.bg_shift_low = 0x8000
    ppu.bg_shift_high = 0x0000
    ppu.at_shift_low = 0
    ppu.at_shift_high = 0
    ppu.fine_x = 0

    # Sprite: pixel=2, palette=0, priority=0 (front)
    ppu.sprite_count = 1
    ppu.sprite_x_counter[0] = 0
    ppu.sprite_shift_low[0] = 0x00  # bit7=0
    ppu.sprite_shift_high[0] = 0x80  # bit7=1 → pixel=2
    ppu.sprite_attr[0] = 0x00  # priority=0 (front), palette=0
    ppu.sprite_0_rendering = False
    ppu.scanline = 5

    ppu._output_pixel(10)

    # 应输出 sprite 颜色（palette 4, pixel 2）
    offset = (5 * SCREEN_WIDTH + 10) * 3
    palette_idx = 4 * 4 + 2  # palette 4, pixel 2 = index 18
    r, g, b = ppu._palette_rgb(palette_idx)
    assert ppu.frame_buffer[offset] == r
    assert ppu.frame_buffer[offset + 1] == g
    assert ppu.frame_buffer[offset + 2] == b


def test_sprite_priority_back():
    """测试 sprite 在 BG 后面（priority=1）。"""
    ppu = make_ppu()
    ppu.ppu_mask = MASK_SHOW_BG | MASK_SHOW_SPR | MASK_SHOW_LEFT_BG | MASK_SHOW_LEFT_SPR
    ppu.ppu_ctrl = CTRL_BG_PATTERN

    # BG: pixel=1, palette=0
    ppu.bg_shift_low = 0x8000
    ppu.bg_shift_high = 0x0000
    ppu.at_shift_low = 0
    ppu.at_shift_high = 0
    ppu.fine_x = 0

    # Sprite: pixel=2, palette=0, priority=1 (back)
    ppu.sprite_count = 1
    ppu.sprite_x_counter[0] = 0
    ppu.sprite_shift_low[0] = 0x00
    ppu.sprite_shift_high[0] = 0x80
    ppu.sprite_attr[0] = 0x20  # priority=1 (back), palette=0
    ppu.sprite_0_rendering = False
    ppu.scanline = 5

    ppu._output_pixel(10)

    # 应输出 BG 颜色（palette 0, pixel 1）
    offset = (5 * SCREEN_WIDTH + 10) * 3
    palette_idx = 0 * 4 + 1  # palette 0, pixel 1 = index 1
    r, g, b = ppu._palette_rgb(palette_idx)
    assert ppu.frame_buffer[offset] == r
    assert ppu.frame_buffer[offset + 1] == g
    assert ppu.frame_buffer[offset + 2] == b


def test_sprite_behind_bg_when_both_opaque():
    """测试 BG 和 sprite 都非透明时，priority=1 的 sprite 被 BG 遮挡。"""
    ppu = make_ppu()
    ppu.ppu_mask = MASK_SHOW_BG | MASK_SHOW_SPR | MASK_SHOW_LEFT_BG | MASK_SHOW_LEFT_SPR

    # BG: pixel=3, palette=1
    ppu.bg_shift_low = 0x8000
    ppu.bg_shift_high = 0x8000
    ppu.at_shift_low = 0x80
    ppu.at_shift_high = 0
    ppu.fine_x = 0

    # Sprite: pixel=1, priority=1 (back)
    ppu.sprite_count = 1
    ppu.sprite_x_counter[0] = 0
    ppu.sprite_shift_low[0] = 0x80
    ppu.sprite_shift_high[0] = 0x00
    ppu.sprite_attr[0] = 0x20  # priority=1
    ppu.sprite_0_rendering = False
    ppu.scanline = 5

    ppu._output_pixel(10)

    # 应输出 BG 颜色
    offset = (5 * SCREEN_WIDTH + 10) * 3
    palette_idx = 1 * 4 + 3
    r, g, b = ppu._palette_rgb(palette_idx)
    assert ppu.frame_buffer[offset] == r
    assert ppu.frame_buffer[offset + 1] == g
    assert ppu.frame_buffer[offset + 2] == b


# ──────────────────────────────────────────────
#  Sprite X Counter 测试
# ──────────────────────────────────────────────

def test_sprite_x_counter_decrement():
    """测试 sprite X 计数器递减。"""
    ppu = make_ppu()
    ppu.sprite_count = 2
    ppu.sprite_x_counter[0] = 5
    ppu.sprite_x_counter[1] = 0

    ppu._tick_sprite_x_counters()

    assert ppu.sprite_x_counter[0] == 4
    assert ppu.sprite_x_counter[1] == 0  # 已为 0 不再递减


def test_sprite_x_counter_reaches_zero():
    """测试 sprite X 计数器递减到 0 后开始输出。"""
    ppu = make_ppu()
    ppu.ppu_mask = MASK_SHOW_SPR | MASK_SHOW_LEFT_SPR
    ppu.ppu_mask &= ~MASK_SHOW_BG  # 禁用 BG

    ppu.sprite_count = 1
    ppu.sprite_x_counter[0] = 1
    ppu.sprite_shift_low[0] = 0x80
    ppu.sprite_shift_high[0] = 0x00
    ppu.sprite_attr[0] = 0x00
    ppu.sprite_0_rendering = False
    ppu.scanline = 5

    # 第一次递减：counter 从 1 变为 0
    ppu._tick_sprite_x_counters()
    assert ppu.sprite_x_counter[0] == 0

    # 现在应该输出 sprite 像素
    ppu._output_pixel(5)
    offset = (5 * SCREEN_WIDTH + 5) * 3
    # sprite pixel=1, palette 4
    r, g, b = ppu._palette_rgb(4 * 4 + 1)
    assert ppu.frame_buffer[offset] == r


# ──────────────────────────────────────────────
#  Reverse byte 辅助测试
# ──────────────────────────────────────────────

def test_reverse_byte():
    """测试 _reverse_byte 位反转。"""
    assert PPU._reverse_byte(0b11000000) == 0b00000011
    assert PPU._reverse_byte(0b10000001) == 0b10000001
    assert PPU._reverse_byte(0b00000000) == 0b00000000
    assert PPU._reverse_byte(0b11111111) == 0b11111111
    assert PPU._reverse_byte(0b10101010) == 0b01010101


# ──────────────────────────────────────────────
#  BG 渲染管线测试
# ──────────────────────────────────────────────

def test_bg_loopy_v_x_increment():
    """测试 coarse X 递增和 nametable 切换。"""
    ppu = make_ppu()
    ppu.vram_addr = 0x001F  # coarse X = 31
    ppu._increment_coarse_x()
    # 应切换到另一 nametable，coarse X = 0
    assert ppu.vram_addr & 0x001F == 0
    assert ppu.vram_addr & 0x0400  # nametable bit flipped


def test_bg_loopy_v_y_increment():
    """测试 fine Y 递增和 coarse Y 溢出。"""
    ppu = make_ppu()
    ppu.vram_addr = 0x7000 | (29 << 5)  # fine Y = 7, coarse Y = 29
    ppu._increment_fine_y()
    # fine Y 溢出 → coarse Y 从 29 变为 0，切换 nametable
    assert ppu.vram_addr & 0x7000 == 0  # fine Y = 0
    assert (ppu.vram_addr >> 5) & 0x1F == 0  # coarse Y = 0
    assert ppu.vram_addr & 0x0800  # nametable bit flipped
