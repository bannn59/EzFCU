# FC 模拟器开发计划

## 模块依赖关系

```
Cartridge (ROM 解析)
    ↓
Mapper (bank 切换)
    ↓
Bus (系统总线) ←── Controller (手柄输入) [独立]
    ↓
CPU (6502 处理器)
    ↓
PPU (图形处理)  →  APU (音频处理) [可并行]
    ↓
Main (主循环集成)
```

---

## 模块清单与完成状态

| # | 模块 | 文件 | 状态 | 优先级 |
|---|------|------|------|--------|
| 1 | Cartridge + Mapper | `cartridge.py`, `mapper/` | ✅ 完成 | P0 |
| 2 | CPU (6502) | `cpu.py` | ✅ 完成 | P0 |
| 3 | Bus (系统总线) | `bus.py` | ✅ 完成 | P0 |
| 4 | PPU (图形) | `ppu.py` | ✅ 完成 | P0 |
| 5 | Controller (输入) | `controller.py` | ✅ 完成 | P1 |
| 6 | APU (音频) | `apu.py` | ✅ 完成 | P2 |
| 7 | Main (集成) | `main.py` | ✅ 完成 | P1 |
| 8 | 汇编器 | `assembler.py` | ✅ 完成 | P1 |

状态说明：⬜ 未开始 → 🟡 进行中 → ✅ 完成

---

## 模块 1：Cartridge + Mapper

**目标**：加载 iNES ROM，正确解析 header，通过 Mapper 读取 PRG/CHR 数据。

### 1.1 Cartridge（ROM 加载）
- [x] iNES header 解析（magic、PRG/CHR 大小、mapper ID、mirroring）
- [x] PRG ROM / CHR ROM 数据提取
- [x] CHR RAM 支持（CHR 大小为 0 时）
- [x] Trainer 数据跳过
- [x] Mapper 实例创建（分发到对应 mapper）

### 1.2 Mapper 基类
- [x] 抽象接口定义（cpu_read/write, ppu_read/write）
- [x] IRQ 接口（irq_pending, irq_clear, scanline）

### 1.3 Mapper 4 (MMC3)
- [x] PRG RAM（8KB @ $6000-$7FFF）
- [x] Bank select / bank data 寄存器（$8000, $8001）
- [x] PRG bank 切换（$8000-$FFFF, 两种模式）
- [x] CHR bank 切换（2KB×2 + 1KB×4）
- [x] Mirroring 控制（$A000）
- [x] IRQ 计数器（$C000/$C001/$E000/$E001）
- [x] scanline() 实现（扫描线计数递减，到 0 触发 IRQ）

### 验证方式
```bash
uv run pytest tests/test_cartridge.py -v
```
- [x] 能正确加载 `rom/mla.nes` 并输出 mapper 信息
- [x] Mapper4 PRG 读取返回正确 bank 数据
- [x] Mapper4 CHR 读取返回正确 bank 数据
- [x] Mapper4 IRQ 计数器在 scanline 调用后正确递减

---

## 模块 2：CPU (6502)

**目标**：实现完整的 6502 指令集，能执行 RESET 向量后的代码。

### 2.1 寻址模式
- [x] Immediate ($00)
- [x] Zero Page ($00)
- [x] Zero Page,X ($00,X)
- [x] Absolute ($0000)
- [x] Absolute,X ($0000,X)
- [x] Absolute,Y ($0000,Y)
- [x] Indirect ($0000)
- [x] (Indirect,X) / ($00,X)
- [x] (Indirect,Y) / ($00),Y
- [x] Relative (branch)
- [x] Accumulator
- [x] Implied

### 2.2 指令实现
- [x] 算术：ADC, SBC
- [x] 逻辑：AND, ORA, EOR, BIT
- [x] 移位：ASL, LSR, ROL, ROR
- [x] 跳转：JMP, JSR, RTS, RTI
- [x] 分支：BCC, BCS, BEQ, BNE, BMI, BPL, BVC, BVS
- [x] 传送：LDA, LDX, LDY, STA, STX, STY, TAX, TAY, TXA, TYA, TSX, TXS
- [x] 栈：PHA, PHP, PLA, PLP
- [x] 标志：CLC, CLD, CLI, CLV, SEC, SED, SEI
- [x] 比较：CMP, CPX, CPY
- [x] 增减：INC, DEC, INX, DEX, INY, DEY
- [x] 杂项：NOP, BRK
- [x] 非法/未定义指令（至少处理为 NOP）

### 2.3 中断
- [x] NMI 中断处理（压栈 PC/STATUS，跳转 NMI 向量）
- [x] IRQ 中断处理（检查 I 标志，压栈，跳转 IRQ 向量）
- [x] RESET 处理（读取 $FFFC-$FFFD）
- [x] BRK 指令

### 2.4 时钟
- [x] 每条指令的 cycle 数正确
- [x] 跨页访问 +1 cycle
- [x] 分支成功 +1 cycle

### 验证方式
```bash
uv run pytest tests/test_cpu.py -v
```
- [x] 通过 nestest.nes 测试 ROM（输出日志与预期对比）
- [x] 每条指令有对应单元测试
- [x] cycle 计数与文档一致

---

## 模块 3：Bus (系统总线)

**目标**：正确映射 CPU/PPU/APU/Cartridge 的地址空间。

### 3.1 CPU 侧地址映射
- [x] $0000-$07FF：2KB 内部 RAM
- [x] $0800-$1FFF：RAM 镜像
- [x] $2000-$2007：PPU 寄存器
- [x] $2008-$3FFF：PPU 寄存器镜像
- [x] $4000-$4017：APU/IO 寄存器
- [x] $4018-$401F：通常未使用
- [x] $4020-$FFFF：Mapper 空间（Cartridge）

### 3.2 PPU 侧地址映射
- [x] $0000-$1FFF：CHR ROM/RAM（通过 Mapper）
- [x] $2000-$2FFF：Nametable（通过 Mapper mirroring）
- [x] $3000-$3EFF：Nametable 镜像
- [x] $3F00-$3FFF：调色板 RAM

### 3.3 DMA
- [x] OAM DMA 写入 $4014 时触发
- [x] DMA 传输 256 字节到 PPU OAM
- [x] DMA 期间 CPU 暂停（约 513-514 cycles）

### 验证方式
```bash
uv run pytest tests/test_bus.py -v
```
- [x] RAM 读写和镜像正确
- [x] PPU 寄存器访问正确转发
- [x] Mapper 空间访问正确转发

---

## 模块 4：PPU (图形处理)

**目标**：渲染 256×240 帧缓冲区，包含背景和 sprite。

### 4.1 寄存器
- [x] $2000 PPUCTRL：NMI 使能、sprite 大小、背景 pattern 表地址等
- [x] $2001 PPUMASK：渲染使能、颜色模式
- [x] $2002 PPUSTATUS：VBlank、sprite 0 hit、sprite overflow
- [x] $2003/$2004 OAMADDR/OAMDATA：sprite 属性读写
- [x] $2005 PPUSCROLL：滚动偏移（两次写入）
- [x] $2006/$2007 PPUADDR/PPUDATA：VRAM 地址和数据读写

### 4.2 背景渲染
- [x] Nametable 读取（tile index）
- [x] Attribute table 读取（调色板选择）
- [x] Pattern table 读取（8×8 像素数据）
- [x] Fine X/Y scrolling
- [x] 地址计算（loopy v/t 寄存器逻辑）

### 4.3 Sprite 渲染
- [x] OAM 数据解析（Y, tile, attr, X）
- [x] 8×8 sprite 渲染
- [x] 8×16 sprite 渲染
- [x] Sprite 优先级（前/后背景）
- [x] Sprite 0 hit 检测
- [x] Sprite overflow 标志

### 4.4 调色板
- [x] 调色板 RAM 读写（32 字节）
- [x] 通用背景色处理（$3F10/$3F14/$3F18/$3F1C 镜像到 $3F00/$3F04/$3F08/$3F0C）
- [x] 标准 NES 调色板（64 色 RGB 映射）

### 4.5 时序
- [x] Scanline 0-239：可见扫描线（渲染）
- [x] Scanline 240：idle
- [x] Scanline 241：设置 VBlank 标志，触发 NMI
- [x] Scanline 261（-1）：pre-render scanline
- [x] 每条扫描线 341 PPU cycles

### 验证方式
```bash
uv run pytest tests/test_ppu.py -v
```
- [x] 寄存器读写行为正确
- [x] 能渲染一个已知 tile 数据的 nametable
- [x] Sprite 能正确显示
- [x] 无花屏/错位

---

## 模块 5：Controller (手柄输入)

**目标**：键盘映射为 NES 手柄，支持标准读取协议。

### 实现内容
- [x] 按键映射（方向键、Z/X/Enter/RShift）
- [x] Strobe 写入（$4016 bit 0）
- [x] 串行读取（移位寄存器, 8 按键顺序: A/B/Select/Start/Up/Down/Left/Right）
- [x] Open bus 行为（超出 8 按键后返回 $40）
- [x] 第二个手柄端口（$4017）
- [x] Strobe 同时锁存两个手柄
- [x] 程序化按键设置（set_buttons, 便于测试）
- [x] 消抖处理
- [x] 可配置按键映射（可选）

### 验证方式
```bash
uv run pytest tests/test_controller.py -v
```
- [x] strobe=1 时读取始终返回 bit 0
- [x] strobe 0→1→0 后串行读取 8 位正确
- [x] 按键状态能正确更新
- [x] 超出 8 按键后返回 open bus ($40)
- [x] 重新 strobe 重置读取位置
- [x] $4016/$4017 双手柄独立读取
- [x] Bus 写入 $4016 同时 strobe 两个手柄

---

## 模块 6：APU (音频处理)

**目标**：生成 NES 音频，输出到 Pygame mixer。

### 6.1 帧计数器
- [x] 4-step 模式（每 4 帧触发一次）
- [x] 5-step 模式
- [x] Quarter frame（envelope, length counter, linear counter）
- [x] Half frame（sweep, length counter）

### 6.2 Pulse 通道（方波）
- [x] 占空比（12.5%, 25%, 50%, 75%）
- [x] 频率（timer + length counter）
- [x] Envelope（衰减）
- [x] Sweep（频率扫描）

### 6.3 Triangle 通道
- [x] 32 步序列输出
- [x] 线性计数器
- [x] 长度计数器

### 6.4 Noise 通道
- [x] 伪随机序列生成
- [x] Envelope
- [x] 长度计数器

### 6.5 音频输出
- [x] 44100Hz 采样
- [x] 混合输出到 Pygame mixer
- [x] 缓冲区管理（避免卡顿）

### 验证方式
```bash
uv run pytest tests/test_apu.py -v
```
- [x] 各通道能产生正确频率的波形
- [x] 播放音频无明显杂音/卡顿
- [x] 马里奥 BGM 和音效可辨识

---

## 模块 7：Main (集成)

**目标**：将所有模块组装成可运行的模拟器。

### 实现内容
- [x] 一帧时序：29780 CPU cycles × 3 PPU cycles/cycle
- [x] CPU-PPU 同步（每个 CPU cycle 推进 3 PPU cycles）
- [x] VBlank → NMI 触发
- [x] Mapper IRQ → CPU IRQ 触发
- [x] 帧缓冲区渲染到 Pygame 窗口
- [x] 音频输出集成
- [x] 命令行参数（ROM 路径、缩放倍数）
- [x] 帧率控制（60 FPS）

### 验证方式
- [x] `uv run python -m fc_emu.main rom/mla.nes` 能启动窗口
- [x] 标题画面正确显示
- [x] 键盘控制马里奥移动和跳跃
- [x] 音频正常播放
- [x] 连续运行 5 分钟不崩溃

---

## 模块 8：汇编器

**目标**：将 6502 汇编源码转为二进制，用于 CPU 单元测试和开发调试。

### 8.1 寻址模式支持
- [x] 隐含寻址 (Implied)
- [x] 累加器寻址 (Accumulator)
- [x] 立即寻址 (Immediate)
- [x] 零页寻址 (Zero Page)
- [x] 零页,X / 零页,Y
- [x] 绝对寻址 (Absolute)
- [x] 绝对,X / 绝对,Y
- [x] 间接寻址 (Indirect)
- [x] (Indirect,X) / (Indirect),Y
- [x] 相对寻址 (Relative, 分支指令)

### 8.2 指令表
- [x] 完整 56 条指令 opcode 表
- [x] TAX, TAY, TXA, TYA, TSX, TXS 传送指令

### 8.3 标签管理
- [x] 标签定义（`label:` 格式）
- [x] 标签地址收集
- [x] 前向引用支持
- [x] 重复标签检测
- [x] 未定义标签报错

### 8.4 伪指令
- [x] DB（字节数据，支持字符串）
- [x] DW（字数据，小端序）

### 8.5 表达式求值
- [x] 递归下降解析器
- [x] 运算符：`+ - * / | & ^ << >>`
- [x] 括号支持
- [x] 字面量：`$hex`, `decimal`, `%binary`, `'char'`
- [x] 高低字节提取

### 8.6 两级扫描
- [x] Pass1：收集标签，计算地址
- [x] Pass2：解析表达式，生成机器码

### 8.7 输出
- [x] `assemble()` 返回 `bytearray`
- [x] `get_listing()` 返回 listing 文本

### 验证方式
```bash
uv run pytest tests/test_assembler.py -v
uv run ruff check fc_emu/assembler.py
uv run mypy fc_emu/assembler.py
```
- [x] 57 个测试全部通过
- [x] 覆盖所有寻址模式、标签、伪指令、表达式、完整程序、listing、错误处理

---

## 开发顺序

```
Step 1  ─  Cartridge + Mapper 4  ─  可独立测试（mock ROM 数据）
Step 2  ─  Bus 基础框架          ─  可独立测试（读写映射）
Step 3  ─  CPU 全指令集          ─  可用 nestest.nes 验证
Step 4  ─  汇编器                ─  可独立测试，用于 CPU 测试和调试
Step 5  ─  PPU 寄存器 + 渲染     ─  需要 Bus，但可 mock Mapper
Step 6  ─  Controller            ─  完全独立，可随时开发
Step 7  ─  APU                   ─  完全独立，可随时开发
Step 8  ─  集成 + 主循环         ─  最后组装
```

> Step 5 和 Step 6 与其他模块无强依赖，可在任意阶段并行开发。

---

## 测试覆盖目标

| 模块 | 测试类型 | 最低覆盖率 |
|------|----------|-----------|
| Cartridge | 单元测试 | header 解析 100% |
| Mapper 4 | 单元测试 | bank 切换 + IRQ 80% |
| CPU | 单元测试 + ROM 测试 | 指令集 90% |
| Bus | 单元测试 | 地址映射 100% |
| PPU | 单元测试 | 寄存器读写 80% |
| Controller | 单元测试 | 读写协议 100% |
| APU | 单元测试 | 各通道 60% |
