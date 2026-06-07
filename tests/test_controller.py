"""Controller 测试。"""

from fc_emu.bus import Bus
from fc_emu.controller import (
    BUTTON_A,
    BUTTON_B,
    BUTTON_DOWN,
    BUTTON_LEFT,
    BUTTON_RIGHT,
    BUTTON_SELECT,
    BUTTON_START,
    BUTTON_UP,
    Controller,
    OPEN_BUS_BIT,
)


class TestControllerInit:
    """测试 Controller 初始化。"""

    def test_default_state(self):
        ctrl = Controller()
        assert ctrl.buttons == 0
        assert ctrl.shift_register == 0
        assert ctrl.strobe is False
        assert ctrl.read_index == 0


class TestButtonConstants:
    """测试按键常量对应正确的位。"""

    def test_button_order(self):
        """按键常量应按串行读取顺序排列。"""
        assert BUTTON_A == 0x01
        assert BUTTON_B == 0x02
        assert BUTTON_SELECT == 0x04
        assert BUTTON_START == 0x08
        assert BUTTON_UP == 0x10
        assert BUTTON_DOWN == 0x20
        assert BUTTON_LEFT == 0x40
        assert BUTTON_RIGHT == 0x80

    def test_buttons_are_unique_bits(self):
        """所有按键常量应为不同的位。"""
        buttons = [
            BUTTON_A,
            BUTTON_B,
            BUTTON_SELECT,
            BUTTON_START,
            BUTTON_UP,
            BUTTON_DOWN,
            BUTTON_LEFT,
            BUTTON_RIGHT,
        ]
        assert len(set(buttons)) == 8
        for b in buttons:
            assert b & (b - 1) == 0, f"0x{b:02X} 不是单一 bit"


class TestSetButtons:
    """测试程序化按键设置。"""

    def test_set_buttons(self):
        ctrl = Controller()
        ctrl.set_buttons(BUTTON_A | BUTTON_START)
        assert ctrl.buttons == BUTTON_A | BUTTON_START

    def test_set_buttons_masks_to_byte(self):
        """超出 8 位的值应被截断。"""
        ctrl = Controller()
        ctrl.set_buttons(0x1FF)
        assert ctrl.buttons == 0xFF

    def test_set_buttons_zero(self):
        ctrl = Controller()
        ctrl.set_buttons(BUTTON_A)
        ctrl.set_buttons(0)
        assert ctrl.buttons == 0


class TestStrobeBehavior:
    """测试 strobe 锁存行为。"""

    def test_strobe_on_returns_a_button(self):
        """strobe=1 时，读取始终返回 A 键状态。"""
        ctrl = Controller()
        ctrl.set_buttons(BUTTON_A | BUTTON_B | BUTTON_SELECT)
        ctrl.write(1)  # strobe on
        assert ctrl.strobe
        # 每次读取都应返回 A 键 (bit0 = 1)
        for _ in range(5):
            result = ctrl.read()
            assert result & 1 == 1  # A 键按下

    def test_strobe_on_no_a_returns_zero(self):
        """strobe=1 且 A 键未按下时，读取返回 bit0=0。"""
        ctrl = Controller()
        ctrl.set_buttons(BUTTON_B | BUTTON_START)
        ctrl.write(1)
        result = ctrl.read()
        assert result & 1 == 0

    def test_strobe_toggle_latches(self):
        """写入 1 再写入 0 应锁存按键状态。"""
        ctrl = Controller()
        ctrl.set_buttons(BUTTON_A)
        ctrl.write(1)  # strobe on
        ctrl.write(0)  # strobe off, latch
        assert not ctrl.strobe
        result = ctrl.read()
        assert result & 1 == 1  # A 键锁存

    def test_write_1_does_not_latch(self):
        """strobe 已为 0 时，写入 1 不锁存新的按键。"""
        ctrl = Controller()
        ctrl.set_buttons(BUTTON_A)
        ctrl.write(1)  # strobe on
        ctrl.write(0)  # latch A=1

        # 改变按键状态
        ctrl.set_buttons(0)  # 所有键松开
        # 仍然在 strobe off 状态，shift_register 未更新
        result = ctrl.read()
        assert result & 1 == 1  # 仍读到旧的锁存值


class TestSerialRead:
    """测试串行读取 8 个按键。"""

    def _latch_and_read_all(self, buttons: int) -> list[int]:
        """锁存并读取 8 次。"""
        ctrl = Controller()
        ctrl.set_buttons(buttons)
        ctrl.write(1)
        ctrl.write(0)
        return [ctrl.read() & 1 for _ in range(8)]

    def test_read_single_button_a(self):
        results = self._latch_and_read_all(BUTTON_A)
        assert results == [1, 0, 0, 0, 0, 0, 0, 0]

    def test_read_single_button_b(self):
        results = self._latch_and_read_all(BUTTON_B)
        assert results == [0, 1, 0, 0, 0, 0, 0, 0]

    def test_read_single_button_select(self):
        results = self._latch_and_read_all(BUTTON_SELECT)
        assert results == [0, 0, 1, 0, 0, 0, 0, 0]

    def test_read_single_button_start(self):
        results = self._latch_and_read_all(BUTTON_START)
        assert results == [0, 0, 0, 1, 0, 0, 0, 0]

    def test_read_single_button_up(self):
        results = self._latch_and_read_all(BUTTON_UP)
        assert results == [0, 0, 0, 0, 1, 0, 0, 0]

    def test_read_single_button_down(self):
        results = self._latch_and_read_all(BUTTON_DOWN)
        assert results == [0, 0, 0, 0, 0, 1, 0, 0]

    def test_read_single_button_left(self):
        results = self._latch_and_read_all(BUTTON_LEFT)
        assert results == [0, 0, 0, 0, 0, 0, 1, 0]

    def test_read_single_button_right(self):
        results = self._latch_and_read_all(BUTTON_RIGHT)
        assert results == [0, 0, 0, 0, 0, 0, 0, 1]

    def test_read_multiple_buttons(self):
        """A + Start + Down 应按顺序读出。"""
        results = self._latch_and_read_all(BUTTON_A | BUTTON_START | BUTTON_DOWN)
        assert results == [1, 0, 0, 1, 0, 1, 0, 0]

    def test_read_all_buttons(self):
        results = self._latch_and_read_all(0xFF)
        assert results == [1, 1, 1, 1, 1, 1, 1, 1]

    def test_read_no_buttons(self):
        results = self._latch_and_read_all(0)
        assert results == [0, 0, 0, 0, 0, 0, 0, 0]


class TestOpenBus:
    """测试超出 8 按键后的 open bus 行为。"""

    def test_read_past_8_returns_open_bus(self):
        """第 9 次读取应返回 open bus 值。"""
        ctrl = Controller()
        ctrl.set_buttons(0xFF)
        ctrl.write(1)
        ctrl.write(0)

        # 读取 8 次消耗所有按键
        for _ in range(8):
            ctrl.read()

        # 第 9 次: open bus
        result = ctrl.read()
        assert result & 0x01 == 0  # bit0 = 0
        assert result & OPEN_BUS_BIT  # bit6 = 1

    def test_read_past_8_multiple_times(self):
        """多次超出 8 按键后仍返回 open bus。"""
        ctrl = Controller()
        ctrl.set_buttons(0xFF)
        ctrl.write(1)
        ctrl.write(0)

        for _ in range(8):
            ctrl.read()

        for _ in range(10):
            result = ctrl.read()
            assert result == OPEN_BUS_BIT

    def test_strobe_reset_restarts_read(self):
        """重新 strobe 应重置读取位置。"""
        ctrl = Controller()
        ctrl.set_buttons(BUTTON_A)
        ctrl.write(1)
        ctrl.write(0)

        # 读取 8 次消耗所有按键
        for _ in range(8):
            ctrl.read()

        # 此时应返回 open bus
        assert ctrl.read() == OPEN_BUS_BIT

        # 重新 strobe: 按 B 键
        ctrl.set_buttons(BUTTON_B)
        ctrl.write(1)
        ctrl.write(0)

        # 第一次读取: bit0 of BUTTON_B = 0
        result = ctrl.read() & 1
        assert result == 0  # B 键的 bit0 = 0

        # 第二次读取: bit1 of BUTTON_B = 1
        result = ctrl.read() & 1
        assert result == 1  # B 键的 bit1 = 1

    def test_valid_read_has_open_bus_bits(self):
        """有效读取 (8 次内) 也应包含 open bus 位。"""
        ctrl = Controller()
        ctrl.set_buttons(BUTTON_A)
        ctrl.write(1)
        ctrl.write(0)

        result = ctrl.read()
        assert result & OPEN_BUS_BIT  # bit6 总是 1


class TestBusIntegration:
    """测试 Controller 与 Bus 的集成。"""

    def test_bus_controller1_read_4016(self):
        """读取 $4016 应返回 controller1 的状态。"""
        bus = Bus()
        ctrl1 = Controller()
        bus.controller1 = ctrl1

        ctrl1.set_buttons(BUTTON_A)
        ctrl1.write(1)
        ctrl1.write(0)

        result = bus.cpu_read(0x4016)
        assert result & 1 == 1

    def test_bus_controller2_read_4017(self):
        """读取 $4017 应返回 controller2 的状态。"""
        bus = Bus()
        ctrl2 = Controller()
        bus.controller2 = ctrl2

        ctrl2.set_buttons(BUTTON_A)
        ctrl2.write(1)
        ctrl2.write(0)

        result = bus.cpu_read(0x4017)
        assert result & 1 == 1  # A 键 bit0 = 1

    def test_bus_strobe_writes_both_controllers(self):
        """写入 $4016 应同时 strobe 两个手柄。"""
        bus = Bus()
        ctrl1 = Controller()
        ctrl2 = Controller()
        bus.controller1 = ctrl1
        bus.controller2 = ctrl2

        ctrl1.set_buttons(BUTTON_A)
        ctrl2.set_buttons(BUTTON_B)

        # strobe on
        bus.cpu_write(0x4016, 1)
        assert ctrl1.strobe
        assert ctrl2.strobe

        # strobe off
        bus.cpu_write(0x4016, 0)
        assert not ctrl1.strobe
        assert not ctrl2.strobe

    def test_bus_independent_controller_reads(self):
        """两个手柄应独立读取。"""
        bus = Bus()
        ctrl1 = Controller()
        ctrl2 = Controller()
        bus.controller1 = ctrl1
        bus.controller2 = ctrl2

        ctrl1.set_buttons(BUTTON_A)
        ctrl2.set_buttons(BUTTON_START)

        # strobe both
        bus.cpu_write(0x4016, 1)
        bus.cpu_write(0x4016, 0)

        r1 = bus.cpu_read(0x4016) & 1
        r2 = bus.cpu_read(0x4017) & 1
        assert r1 == 1  # controller1: A
        assert r2 == 0  # controller2: A 未按下

    def test_bus_backward_compat_alias(self):
        """controller 别名应与 controller1 一致。"""
        bus = Bus()
        ctrl = Controller()
        bus.controller1 = ctrl
        bus.controller = ctrl

        ctrl.set_buttons(BUTTON_A)
        ctrl.write(1)
        ctrl.write(0)

        result = bus.cpu_read(0x4016) & 1
        assert result == 1  # A 键按下

    def test_bus_no_controller_returns_0(self):
        """未连接手柄时读取应返回 0。"""
        bus = Bus()
        assert bus.cpu_read(0x4016) == 0
        assert bus.cpu_read(0x4017) == 0

    def test_controller2_serial_read_order(self):
        """controller2 也应正确串行读取 8 个按键。"""
        bus = Bus()
        ctrl2 = Controller()
        bus.controller2 = ctrl2

        ctrl2.set_buttons(BUTTON_RIGHT)  # 最后一个按键
        bus.cpu_write(0x4016, 1)
        bus.cpu_write(0x4016, 0)

        results = []
        for _ in range(8):
            results.append(bus.cpu_read(0x4017) & 1)

        assert results == [0, 0, 0, 0, 0, 0, 0, 1]
