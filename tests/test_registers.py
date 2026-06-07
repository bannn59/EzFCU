"""Registers 测试。"""

from fc_emu.cpu import (
    FLAG_B,
    FLAG_C,
    FLAG_D,
    FLAG_I,
    FLAG_N,
    FLAG_U,
    FLAG_V,
    FLAG_Z,
    Registers,
)


class TestRegistersInit:
    """测试 Registers 初始化状态。"""

    def test_default_values(self):
        """寄存器复位值应符合 6502 规范。"""
        reg = Registers()
        assert reg.a == 0
        assert reg.x == 0
        assert reg.y == 0
        assert reg.sp == 0xFD
        assert reg.pc == 0

    def test_default_status_flags(self):
        """状态寄存器默认值: U=1, I=1, 其余为 0。"""
        reg = Registers()
        assert reg.status == FLAG_U | FLAG_I
        assert reg.get_flag(FLAG_U)
        assert reg.get_flag(FLAG_I)
        assert not reg.get_flag(FLAG_C)
        assert not reg.get_flag(FLAG_Z)
        assert not reg.get_flag(FLAG_D)
        assert not reg.get_flag(FLAG_B)
        assert not reg.get_flag(FLAG_V)
        assert not reg.get_flag(FLAG_N)


class TestGetSetFlag:
    """测试标志位读写。"""

    def test_set_and_get_each_flag(self):
        """逐一设置并读取每个标志位。"""
        reg = Registers()
        all_flags = [FLAG_C, FLAG_Z, FLAG_I, FLAG_D, FLAG_B, FLAG_U, FLAG_V, FLAG_N]
        for flag in all_flags:
            reg.set_flag(flag, True)
            assert reg.get_flag(flag), f"FLAG 0x{flag:02X} 应为 True"

    def test_clear_flag(self):
        """清除标志位后应返回 False。"""
        reg = Registers()
        reg.set_flag(FLAG_C, True)
        assert reg.get_flag(FLAG_C)
        reg.set_flag(FLAG_C, False)
        assert not reg.get_flag(FLAG_C)

    def test_set_flag_preserves_others(self):
        """设置一个标志位不影响其他标志位。"""
        reg = Registers()
        reg.set_flag(FLAG_C, True)
        reg.set_flag(FLAG_N, True)
        # U 和 I 仍为默认值 1
        assert reg.get_flag(FLAG_U)
        assert reg.get_flag(FLAG_I)
        assert reg.get_flag(FLAG_C)
        assert reg.get_flag(FLAG_N)
        # 未设置的仍为 0
        assert not reg.get_flag(FLAG_Z)
        assert not reg.get_flag(FLAG_V)

    def test_set_flag_idempotent(self):
        """重复设置同一个值不应改变结果。"""
        reg = Registers()
        reg.set_flag(FLAG_C, True)
        reg.set_flag(FLAG_C, True)
        assert reg.get_flag(FLAG_C)
        assert reg.status & FLAG_C

    def test_toggle_flag(self):
        """连续翻转标志位。"""
        reg = Registers()
        reg.set_flag(FLAG_Z, True)
        assert reg.get_flag(FLAG_Z)
        reg.set_flag(FLAG_Z, False)
        assert not reg.get_flag(FLAG_Z)
        reg.set_flag(FLAG_Z, True)
        assert reg.get_flag(FLAG_Z)

    def test_status_register_isolation(self):
        """status 字段和 get_flag/set_flag 一致。"""
        reg = Registers()
        reg.set_flag(FLAG_C, True)
        reg.set_flag(FLAG_N, True)
        expected = FLAG_U | FLAG_I | FLAG_C | FLAG_N
        assert reg.status == expected


class TestReset:
    """测试 Registers.reset()。"""

    def test_reset_clears_accumulator(self):
        reg = Registers()
        reg.a = 0xFF
        reg.reset()
        assert reg.a == 0

    def test_reset_clears_index_registers(self):
        reg = Registers()
        reg.x = 0xAB
        reg.y = 0xCD
        reg.reset()
        assert reg.x == 0
        assert reg.y == 0

    def test_reset_sets_sp(self):
        reg = Registers()
        reg.sp = 0x00
        reg.reset()
        assert reg.sp == 0xFD

    def test_reset_clears_pc(self):
        reg = Registers()
        reg.pc = 0x1234
        reg.reset()
        assert reg.pc == 0

    def test_reset_restores_status(self):
        reg = Registers()
        reg.status = 0xFF  # 全部置 1
        reg.reset()
        assert reg.status == FLAG_U | FLAG_I
        assert reg.get_flag(FLAG_U)
        assert reg.get_flag(FLAG_I)
        assert not reg.get_flag(FLAG_C)

    def test_reset_is_idempotent(self):
        """多次 reset 结果一致。"""
        reg = Registers()
        reg.a = 0x42
        reg.set_flag(FLAG_N, True)
        reg.reset()
        first_state = (reg.a, reg.x, reg.y, reg.sp, reg.pc, reg.status)
        reg.a = 0x99
        reg.reset()
        second_state = (reg.a, reg.x, reg.y, reg.sp, reg.pc, reg.status)
        assert first_state == second_state

    def test_reset_same_as_new_instance(self):
        """reset() 后的状态应与新实例一致。"""
        reg = Registers()
        reg.a = 0xFF
        reg.sp = 0x00
        reg.status = 0x00
        reg.reset()
        fresh = Registers()
        assert reg.a == fresh.a
        assert reg.x == fresh.x
        assert reg.y == fresh.y
        assert reg.sp == fresh.sp
        assert reg.pc == fresh.pc
        assert reg.status == fresh.status


class TestStatusToString:
    """测试 status_to_string()。"""

    def test_default_status_string(self):
        """默认状态: U=1, I=1。"""
        reg = Registers()
        s = reg.status_to_string()
        assert "U=1" in s
        assert "I=1" in s
        assert "N=0" in s
        assert "C=0" in s

    def test_all_flags_set(self):
        """全部标志位置 1。"""
        reg = Registers()
        reg.status = 0xFF
        s = reg.status_to_string()
        for name in ["N", "V", "U", "B", "D", "I", "Z", "C"]:
            assert f"{name}=1" in s

    def test_all_flags_clear(self):
        """全部标志位清零（尽管这在实际中不会发生）。"""
        reg = Registers()
        reg.status = 0x00
        s = reg.status_to_string()
        for name in ["N", "V", "U", "B", "D", "I", "Z", "C"]:
            assert f"{name}=0" in s

    def test_contains_flag_order(self):
        """输出应按 N V U B D I Z C 顺序排列。"""
        reg = Registers()
        s = reg.status_to_string()
        parts = s.split(" ")
        names = [p.split("=")[0] for p in parts]
        assert names == ["N", "V", "U", "B", "D", "I", "Z", "C"]

    def test_specific_flags(self):
        """设置 Carry + Zero 后验证输出。"""
        reg = Registers()
        reg.status = 0x00
        reg.set_flag(FLAG_C, True)
        reg.set_flag(FLAG_Z, True)
        s = reg.status_to_string()
        assert "C=1" in s
        assert "Z=1" in s
        assert "N=0" in s
        assert "V=0" in s


class TestRepr:
    """测试 __repr__。"""

    def test_repr_contains_fields(self):
        reg = Registers()
        r = repr(reg)
        assert "Registers" in r
        assert "A=" in r
        assert "X=" in r
        assert "Y=" in r
        assert "SP=" in r
        assert "PC=" in r

    def test_repr_contains_status_string(self):
        reg = Registers()
        r = repr(reg)
        assert "N=" in r
        assert "V=" in r
        assert "U=" in r
