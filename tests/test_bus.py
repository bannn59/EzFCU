"""Bus 测试。"""

from fc_emu.bus import Bus


def test_bus_ram_mirror():
    """测试 RAM 镜像（$0000-$1FFF 映射到 2KB RAM）。"""
    bus = Bus()
    bus.cpu_write(0x0000, 0x42)
    assert bus.cpu_read(0x0800) == 0x42  # 镜像
    assert bus.cpu_read(0x1000) == 0x42  # 镜像


def test_bus_ram_read_write():
    """测试基本 RAM 读写。"""
    bus = Bus()
    bus.cpu_write(0x0001, 0xAB)
    assert bus.cpu_read(0x0001) == 0xAB
