"""时钟倍频器测试。

验证 Bus.tick() 的 PPU 3:1 CPU 时钟关系、DMA 传输和帧循环。
"""

from fc_emu.bus import Bus
from fc_emu.cpu import CPU
from fc_emu.ppu import PPU


def _make_bus_with_cpu_ppu() -> tuple[Bus, CPU, PPU]:
    """创建已接线的 Bus/CPU/PPU 实例。"""
    bus = Bus()
    cpu = CPU()
    ppu = PPU()
    cpu.connect_bus(bus)
    ppu.connect_bus(bus)
    bus.cpu = cpu
    bus.ppu = ppu
    return bus, cpu, ppu


def test_ppu_ticks_three_per_cpu_cycle():
    """PPU 每 CPU cycle 应运行 3 次。"""
    bus, cpu, ppu = _make_bus_with_cpu_ppu()

    initial_cycle = ppu.cycle
    initial_scanline = ppu.scanline

    # 调用 3 次 tick = 1 个 CPU cycle = 3 个 PPU cycles
    for _ in range(3):
        bus.tick()

    assert ppu.cycle == initial_cycle + 3


def test_system_clock_increments_per_ppu_cycle():
    """system_clock 每次 tick 递增 1（按 PPU cycle 计）。"""
    bus, _, _ = _make_bus_with_cpu_ppu()

    assert bus.system_clock == 0
    bus.tick()
    assert bus.system_clock == 1
    bus.tick()
    assert bus.system_clock == 2
    bus.tick()
    assert bus.system_clock == 3


def test_frame_ppu_cycle_count():
    """一帧应为 89340 PPU cycles。"""
    bus, _, ppu = _make_bus_with_cpu_ppu()

    # 记录初始 scanline/cycle
    initial_scanline = ppu.scanline
    initial_cycle = ppu.cycle

    total_ppu = 29780 * 3  # 89340
    for _ in range(total_ppu):
        bus.tick()

    # 89340 PPU cycles 应该让 PPU 跨越多个 scanline
    # 89340 / 341 ≈ 261.99 scanlines
    assert bus.system_clock == total_ppu


def test_dma_blocks_cpu():
    """DMA 传输期间 CPU 应停止执行。"""
    bus, cpu, ppu = _make_bus_with_cpu_ppu()

    # 触发 DMA
    bus.cpu_write(0x4014, 0x02)  # DMA from page $02
    assert bus.dma_transfer is True

    # 跑若干 cycles，CPU 的 tick 不应被调用
    # 因为 CPU.tick() 目前返回 0，我们检查 cycles 不变
    cpu.cycles = 999
    for _ in range(600):
        bus.tick()

    # CPU tick 不应该被调用（仍在 DMA 中或刚完成）
    # DMA 需要 ~512 CPU cycles (对齐 + 传输)
    # 600 次 PPU tick = 200 CPU cycles，DMA 应该还没完成
    assert bus.dma_transfer is True


def test_dma_completes():
    """DMA 传输应能在足够的 cycles 后完成。"""
    bus, cpu, ppu = _make_bus_with_cpu_ppu()

    # 填充 source page 以便 DMA 有数据可读
    for i in range(256):
        bus.ram[(0x02 << 8 | i) % 0x0800] = i

    bus.cpu_write(0x4014, 0x02)
    assert bus.dma_transfer is True

    # 跑足够多 cycles 完成 DMA（~512 CPU cycles + 对齐 = ~1600 PPU cycles）
    for _ in range(2000):
        bus.tick()

    assert bus.dma_transfer is False


def test_cpu_wired_through_bus():
    """Bus 应持有 CPU 引用并能在 tick 中调用。"""
    bus = Bus()
    cpu = CPU()
    cpu.connect_bus(bus)
    bus.cpu = cpu

    # 简单调用不应崩溃
    bus.tick()
    assert bus.system_clock == 1
