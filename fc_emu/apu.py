"""APU - Audio Processing Unit 模拟。"""

from __future__ import annotations


class APU:
    """NES APU 模拟（简化版）。"""

    def __init__(self) -> None:
        self.enabled: bool = True
        self.output_buffer: list[float] = []

        # 帧计数器
        self.frame_counter: int = 0
        self.frame_mode: int = 0  # 0=4-step, 1=5-step

        # TODO: 各音频通道状态
        # - Pulse 1 & 2 (方波)
        # - Triangle (三角波)
        # - Noise (噪声)
        # - DPCM (delta PCM, 可选)

    def write(self, addr: int, value: int) -> None:
        """CPU 写入 APU 寄存器 ($4000-$4017)。"""
        # TODO: 实现寄存器写入
        pass

    def read(self, addr: int) -> int:
        """CPU 读取 APU 寄存器 ($4015)。"""
        # TODO: 实现状态寄存器读取
        return 0

    def tick(self) -> None:
        """推进一个 APU cycle。"""
        # TODO: 实现帧计数器和通道更新
        pass

    def get_audio_buffer(self) -> list[float]:
        """获取音频采样缓冲区。"""
        buffer = self.output_buffer.copy()
        self.output_buffer.clear()
        return buffer
