"""Controller - NES 手柄输入。

支持两个手柄端口 ($4016 / $4017)，通过移位寄存器串行读取按键状态。

NES 手柄按键串行读取顺序 (LSB 先出):
    1=A, 2=B, 3=Select, 4=Start, 5=Up, 6=Down, 7=Left, 8=Right

Strobe 行为:
    写入 $4016 bit0=1: 持续锁存按键状态，读取始终返回 A 键
    写入 $4016 bit0=0: 锁存当前按键状态，后续读取依次串行输出
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass

# NES 按键位 (对应串行读取顺序)
BUTTON_A = 0x01
BUTTON_B = 0x02
BUTTON_SELECT = 0x04
BUTTON_START = 0x08
BUTTON_UP = 0x10
BUTTON_DOWN = 0x20
BUTTON_LEFT = 0x40
BUTTON_RIGHT = 0x80

# open bus 位 (bit 6 在超出 8 按键后为 1)
OPEN_BUS_BIT = 0x40

# 标准按键数量
BUTTON_COUNT = 8


class Controller:
    """NES 手柄模拟。

    支持键盘输入 (poll_keyboard) 和程序化输入 (set_buttons)。
    """

    def __init__(self) -> None:
        self.buttons: int = 0  # 当前按键状态
        self.shift_register: int = 0  # 移位寄存器
        self.strobe: bool = False
        self.read_index: int = 0  # 已读取位计数

    def set_buttons(self, buttons: int) -> None:
        """程序化设置按键状态 (供测试或外部输入使用)。"""
        self.buttons = buttons & 0xFF

    def poll_keyboard(self) -> None:
        """从 Pygame 读取键盘状态。

        需要在 Pygame 初始化后调用。
        """
        import pygame

        KEY_MAP = {
            pygame.K_z: BUTTON_A,
            pygame.K_x: BUTTON_B,
            pygame.K_RSHIFT: BUTTON_SELECT,
            pygame.K_RETURN: BUTTON_START,
            pygame.K_UP: BUTTON_UP,
            pygame.K_DOWN: BUTTON_DOWN,
            pygame.K_LEFT: BUTTON_LEFT,
            pygame.K_RIGHT: BUTTON_RIGHT,
        }
        keys = pygame.key.get_pressed()
        self.buttons = 0
        for key, button in KEY_MAP.items():
            if keys[key]:
                self.buttons |= button

    def write(self, value: int) -> None:
        """写入 $4016 (strobe)。

        bit0=1: 持续锁存, 读取始终返回 A 键
        bit0=0: 锁存并进入串行读取模式
        """
        strobe_on = bool(value & 1)
        if strobe_on:
            self.strobe = True
            self.shift_register = self.buttons
            self.read_index = 0
        else:
            if self.strobe:
                # strobe 从高变低: 锁存当前按键状态
                self.shift_register = self.buttons
                self.read_index = 0
            self.strobe = False

    def read(self) -> int:
        """读取 $4016 (串行输出按键状态)。

        strobe=1: 始终返回 A 键状态 (bit0)
        strobe=0: 依次返回 8 个按键, 超出后返回 open bus (bit6=1)
        """
        if self.strobe:
            return (self.buttons & 1) | (OPEN_BUS_BIT & 0xC0)

        if self.read_index < BUTTON_COUNT:
            result = (self.shift_register & 1) | (OPEN_BUS_BIT & 0xC0)
            self.shift_register >>= 1
            self.read_index += 1
            return result

        # 超出 8 按键: 返回 open bus
        return OPEN_BUS_BIT | 0x00
