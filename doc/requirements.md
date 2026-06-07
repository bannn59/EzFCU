# FC 模拟器需求文档

## 1. 项目目标

构建一个基于 Python 的 NES/Famicom 模拟器，能够流畅运行 `rom/mla.nes`（超级马里奥系列 ROM），实现 CPU、PPU、APU 的基本模拟，支持键盘输入和音频输出。

### 成功标准
- 启动 ROM 后能正确显示标题画面
- 键盘控制马里奥完成 World 1-1 关卡
- 游戏运行 5 分钟内不崩溃
- 有基本音频输出（BGM + 音效）
- 帧率稳定 ≥ 30 FPS

---

## 2. ROM 信息

| 属性 | 值 |
|---|---|
| 文件 | `rom/mla.nes` |
| 格式 | iNES 1.0 |
| PRG ROM | 256 KB (16 × 16KB banks) |
| CHR ROM | 128 KB (16 × 8KB banks) |
| Mapper | 4 (MMC3) |
| Mirroring | Horizontal |
| Trainer | 无 |
| Battery SRAM | 无 |

> Mapper 4 (MMC3) 是较复杂的 mapper，支持 IRQ 计数、可切换的 PRG/CHR bank。许多马里奥系列游戏使用此 mapper。

---

## 3. 功能需求

### 3.1 CPU (6502)
- 实现完整的 6502 指令集（约 151 条官方指令，含所有寻址模式）
- 支持中断：NMI、IRQ、RESET
- 正确实现 cycle 计数（至少 scanline 级精度）
- 支持 DMA 传输（OAM DMA）

### 3.2 PPU (Picture Processing Unit)
- 256×240 像素输出
- 背景渲染：nametable、attribute table、fine scrolling
- Sprite 渲染：8×8 / 8×16 sprite，最多 64 个 sprite，每行最多 8 个
- Sprite 0 hit 检测
- VBlank NMI 触发
- 寄存器：PPUCTRL ($2000)、PPUMASK ($2001)、PPUSTATUS ($2002)、OAMADDR/OAMDATA ($2003/$2004)、PPUSCROLL ($2005)、PPUADDR/PPUDATA ($2006/$2007)
- 双缓冲渲染（先渲染到 buffer，VBlank 时一次性输出）

### 3.3 APU (Audio Processing Unit)
- 2 个方波通道（pulse wave）
- 1 个三角波通道
- 1 个噪声通道
- 1 个 DPCM 通道（可选）
- 帧计数器（quarter frame / half frame）
- 音频输出到 Pygame mixer（44100Hz, 16-bit, mono/stereo）

### 3.4 Mapper 4 (MMC3)
- 8KB PRG bank 切换（$8000-$FFFF 可映射到不同 bank）
- 2KB + 1KB CHR bank 切换
- IRQ 计数器（扫描线计数，每条扫描线递减，到 0 时触发 IRQ）
- 寄存器：bank select ($8000)、bank data ($8001)、mirroring ($A000)、PRG RAM protect ($A001)、IRQ latch ($C000)、IRQ reload ($C001)、IRQ enable/disable ($E000/$E001)

### 3.5 总线 (Bus)
- CPU 内存映射：$0000-$07FF 内部 RAM，$2000-$2007 PPU 寄存器，$4000-$4017 APU/IO 寄存器，$4020-$FFFF Cartridge 空间
- PPU 内存映射：$0000-$1FFF CHR ROM，$2000-$3FFF nametable，$3F00-$3FFF palette

### 3.6 输入 (Controller)
- 模拟标准 NES 手柄
- 按键映射：方向键（十字键）、Z（A）、X（B）、Enter（Start）、右Shift（Select）
- 支持按键状态读取（shift register 方式，$4016/$4017）

### 3.7 Cartridge
- iNES header 解析
- PRG/CHR ROM 加载
- Mapper 抽象接口，支持扩展其他 mapper

---

## 4. 非功能需求

### 4.1 性能
- 目标帧率：60 FPS（NTSC），最低可接受 30 FPS
- 音频缓冲延迟 < 100ms
- CPU 占用合理，不影响系统其他程序

### 4.2 代码质量
- 全部使用类型注解（Python 3.14+）
- 通过 mypy 类型检查
- 通过 ruff lint 检查
- 模块化设计，各组件低耦合

### 4.3 可测试性
- CPU 指令可通过单元测试验证
- PPU 渲染输出可与预期对比
- 总线读写逻辑可独立测试

### 4.4 依赖
- Python ≥ 3.14
- pygame-ce（Community Edition，渲染/音频/输入）
- 开发工具：pytest, mypy, ruff

---

## 5. 模块架构

```
fc_emu/
├── __init__.py
├── main.py         # 入口：Pygame 初始化、主循环、帧同步
├── cpu.py          # 6502 CPU：寄存器、指令解码执行、中断处理
├── ppu.py          # PPU：渲染管线、寄存器、OAM
├── apu.py          # APU：音频通道、帧计数器、mixer 输出
├── bus.py          # 系统总线：内存映射、CPU/PPU/APU 互联
├── cartridge.py    # ROM 加载、iNES 解析
├── controller.py   # 手柄输入（键盘映射）
└── mapper/
    ├── __init__.py
    ├── base.py     # Mapper 抽象基类
    └── mapper4.py  # MMC3 mapper 实现
tests/
├── test_cpu.py     # CPU 指令测试
├── test_ppu.py     # PPU 测试
└── test_bus.py     # 总线读写测试
```

---

## 6. 里程碑计划

| 里程碑 | 内容 | 验证方式 |
|---|---|---|
| M1 | Cartridge + Bus + CPU 骨架 | ROM 加载成功，CPU 能执行 RESET 向量 |
| M2 | 完整 6502 CPU 实现 | 通过 nestest.nes 等测试 ROM |
| M3 | PPU 基本渲染 | 能显示 nametable 内容（无需 sprite） |
| M4 | Mapper 4 (MMC3) | 能正确切换 bank，IRQ 正常触发 |
| M5 | 输入 + 完整 PPU | 能看到标题画面，可按键进入游戏 |
| M6 | APU 音频 | 有 BGM 和音效输出 |
| M7 | 集成优化 | 可流畅游玩 World 1-1 |

---

## 7. 验收标准

1. **启动**：运行 `uv run python -m fc_emu.main rom/mla.nes` 能打开窗口
2. **标题画面**：正确显示游戏标题画面，无花屏/错位
3. **可玩性**：使用键盘控制马里奥移动、跳跃、吃蘑菇等基本操作
4. **音频**：标题画面 BGM 正常播放，游戏中跳跃等音效正确
5. **稳定性**：连续游玩 5 分钟不崩溃、不卡死
6. **帧率**：实际帧率 ≥ 30 FPS

---

## 8. 测试策略

### 单元测试
- CPU 指令：针对每条指令编写测试用例，验证寄存器状态、标志位、cycle 数
- PPU 寄存器：验证读写行为、状态切换
- 总线：验证内存映射正确性

### 集成测试
- 使用已知测试 ROM（如 nestest.nes）验证 CPU 正确性
- 对比 PPU 输出的帧与预期画面

### 手动测试
- 运行目标 ROM，逐步验证各里程碑
