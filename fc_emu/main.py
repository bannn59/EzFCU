"""主入口 - Pygame 初始化和主循环。"""

from __future__ import annotations

import logging
import pathlib
import sys
import traceback

import numpy as np
import pygame

from fc_emu.apu import APU
from fc_emu.bus import Bus
from fc_emu.cartridge import load_rom
from fc_emu.controller import Controller
from fc_emu.cpu import CPU
from fc_emu.ppu import PPU, SCREEN_HEIGHT, SCREEN_WIDTH

# 默认显示设置
DEFAULT_SCALE = 3
FPS = 60

# NTSC 时序常量
PPU_CYCLES_PER_CPU = 3  # PPU 3 倍频于 CPU
CPU_CYCLES_PER_FRAME = 29780  # NTSC 每帧 CPU cycles
PPU_CYCLES_PER_FRAME = CPU_CYCLES_PER_FRAME * PPU_CYCLES_PER_CPU  # 89340

# 音频设置
AUDIO_FREQ = 44100
CPU_FREQ = 1789773  # NTSC CPU 频率


class Emulator:
    """NES 模拟器主类。"""

    def __init__(self, rom_path: str, scale: int = DEFAULT_SCALE) -> None:
        self.scale = scale
        self.window_width = SCREEN_WIDTH * scale
        self.window_height = SCREEN_HEIGHT * scale

        # 创建组件
        self.cpu = CPU()
        self.ppu = PPU()
        self.apu = APU()
        self.bus = Bus()
        self.controller1 = Controller()

        # 连接总线
        self.cpu.connect_bus(self.bus)
        self.ppu.connect_bus(self.bus)
        self.bus.cpu = self.cpu
        self.bus.ppu = self.ppu
        self.bus.apu = self.apu
        self.bus.controller1 = self.controller1
        # 向后兼容
        self.bus.controller = self.controller1

        # 加载 ROM
        header, mapper = load_rom(rom_path)
        self.bus.mapper = mapper

        # CPU 复位
        self.cpu.reset()

        # 音频采样计数器（用于按 CPU 频率精确采样）
        self._audio_sample_counter: int = 0
        self._audio_sample_rate: int = CPU_FREQ // AUDIO_FREQ

    def run(self) -> None:
        """启动模拟器主循环。"""
        pygame.init()
        screen = pygame.display.set_mode((self.window_width, self.window_height))
        pygame.display.set_caption("FC Emulator")
        clock = pygame.time.Clock()

        # 音频初始化
        pygame.mixer.init(frequency=AUDIO_FREQ, size=-16, channels=2, buffer=512)
        self._audio_channel = pygame.mixer.Channel(0)

        running = True
        while running:
            # 事件处理
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False

            # 轮询键盘输入
            self.controller1.poll_keyboard()

            # 执行一帧（约 29780 CPU cycles for NTSC）
            self._run_frame()

            # 渲染
            self._render(screen)

            # 播放音频
            self._play_audio()

            clock.tick(FPS)

        pygame.quit()

    def _run_frame(self) -> None:
        """执行一个完整帧（89340 PPU cycles = 29780 CPU cycles）。"""
        for _ in range(PPU_CYCLES_PER_FRAME):
            self.bus.tick()
            # 按 CPU 频率采样音频
            if self.system_clock % 3 == 0:
                self._audio_sample_counter += 1
                if self._audio_sample_counter >= self._audio_sample_rate:
                    self._audio_sample_counter = 0
                    self.apu.output_buffer.append(0.0)

    @property
    def system_clock(self) -> int:
        return self.bus.system_clock

    def _render(self, screen: pygame.Surface) -> None:
        """将 PPU 帧缓冲区渲染到屏幕。"""
        buffer = self.ppu.get_frame_buffer()
        # frame_buffer 为 RGB 排列的 bytearray，reshape 为 (256, 240, 3)
        pixels = np.frombuffer(buffer, dtype=np.uint8).reshape(
            (SCREEN_WIDTH, SCREEN_HEIGHT, 3)
        )
        surface = pygame.surfarray.make_surface(pixels)
        if self.scale != 1:
            surface = pygame.transform.scale(surface, (self.window_width, self.window_height))
        screen.blit(surface, (0, 0))
        pygame.display.flip()

    def _play_audio(self) -> None:
        """将 APU 音频缓冲区输出到扬声器。"""
        samples = self.apu.get_audio_buffer()
        if not samples:
            return
        # float [-1.0, 1.0] → int16
        arr = np.clip(samples, -1.0, 1.0)
        pcm = (arr * 32767).astype(np.int64).astype(np.int16)
        # stereo: 复制单声道到左右两声道
        pcm = np.column_stack((pcm, pcm))
        sound = pygame.sndarray.make_sound(pcm)
        self._audio_channel.queue(sound)


def _get_bundled_rom_dir() -> str:
    """获取打包后的 rom 目录路径（PyInstaller 单文件解压目录或源码目录）。"""
    # PyInstaller 单文件模式：解压到 sys._MEIPASS
    base = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).resolve().parent.parent))
    return str(base / "rom")


def main() -> None:
    """命令行入口。"""
    # PyInstaller --windowed 模式无控制台，把错误写到日志文件
    log_path = pathlib.Path(getattr(sys, "_MEIPASS", ".")).parent / "fc-emu.log"
    logging.basicConfig(
        filename=str(log_path),
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        _main()
    except Exception:
        logging.exception("fc-emu crashed")
        # 同时弹一个消息框让用户知道
        pygame.init()
        pygame.display.set_mode((1, 1))
        tb = traceback.format_exc()
        print(tb, file=sys.stderr)
        sys.exit(1)


def _main() -> None:
    if len(sys.argv) >= 2:
        rom_path = sys.argv[1]
    else:
        # 无参数时自动查找 rom 目录下的第一个 .nes 文件
        rom_dir = _get_bundled_rom_dir()
        nes_files = sorted(pathlib.Path(rom_dir).glob("*.nes"))
        if not nes_files:
            print(f"用法: python -m fc_emu.main <rom文件> [缩放倍数]")
            print(f"未在 {rom_dir} 找到 .nes 文件")
            sys.exit(1)
        rom_path = str(nes_files[0])
        print(f"自动加载: {rom_path}")

    scale = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_SCALE
    emu = Emulator(rom_path, scale=scale)
    emu.run()


if __name__ == "__main__":
    main()
