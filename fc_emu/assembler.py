"""汇编器 - 将 6502 汇编源码转为二进制。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum, auto


class AddrMode(Enum):
    """6502 寻址模式。"""

    IMP = auto()  # 隐含寻址
    ACC = auto()  # 累加器寻址
    IMM = auto()  # 立即寻址
    ZP = auto()  # 零页寻址
    ZPX = auto()  # 零页,X
    ZPY = auto()  # 零页,Y
    ABS = auto()  # 绝对寻址
    ABX = auto()  # 绝对,X
    ABY = auto()  # 绝对,Y
    IND = auto()  # 间接寻址
    IDX = auto()  # (间接,X)
    IDY = auto()  # (间接),Y
    REL = auto()  # 相对寻址（分支指令内部使用）


# 每种寻址模式的指令字节数
_MODE_BYTES: dict[AddrMode, int] = {
    AddrMode.IMP: 1,
    AddrMode.ACC: 1,
    AddrMode.IMM: 2,
    AddrMode.ZP: 2,
    AddrMode.ZPX: 2,
    AddrMode.ZPY: 2,
    AddrMode.ABS: 3,
    AddrMode.ABX: 3,
    AddrMode.ABY: 3,
    AddrMode.IND: 3,
    AddrMode.IDX: 2,
    AddrMode.IDY: 2,
    AddrMode.REL: 2,
}

# 分支指令集合
_BRANCH_OPS = {"BCC", "BCS", "BEQ", "BMI", "BNE", "BPL", "BVC", "BVS"}

# 完整 6502 指令表: { mnemonic: { addr_mode_str: opcode } }
_OPCODES: dict[str, dict[str, int]] = {
    # 算术/逻辑
    "ADC": {"#": 0x69, "zpg": 0x65, "zpx": 0x75, "abs": 0x6D, "abx": 0x7D, "aby": 0x79, "idx": 0x61, "idy": 0x71},
    "AND": {"#": 0x29, "zpg": 0x25, "zpx": 0x35, "abs": 0x2D, "abx": 0x3D, "aby": 0x39, "idx": 0x21, "idy": 0x31},
    "ASL": {"acc": 0x0A, "zpg": 0x06, "zpx": 0x16, "abs": 0x0E, "abx": 0x1E},
    "BIT": {"zpg": 0x24, "abs": 0x2C},
    "CMP": {"#": 0xC9, "zpg": 0xC5, "zpx": 0xD5, "abs": 0xCD, "abx": 0xDD, "aby": 0xD9, "idx": 0xC1, "idy": 0xD1},
    "CPX": {"#": 0xE0, "zpg": 0xE4, "abs": 0xEC},
    "CPY": {"#": 0xC0, "zpg": 0xC4, "abs": 0xCC},
    "DEC": {"zpg": 0xC6, "zpx": 0xD6, "abs": 0xCE, "abx": 0xDE},
    "DEX": {"imp": 0xCA},
    "DEY": {"imp": 0x88},
    "EOR": {"#": 0x49, "zpg": 0x45, "zpx": 0x55, "abs": 0x4D, "abx": 0x5D, "aby": 0x59, "idx": 0x41, "idy": 0x51},
    "INC": {"zpg": 0xE6, "zpx": 0xF6, "abs": 0xEE, "abx": 0xFE},
    "INX": {"imp": 0xE8},
    "INY": {"imp": 0xC8},
    "LDA": {"#": 0xA9, "zpg": 0xA5, "zpx": 0xB5, "abs": 0xAD, "abx": 0xBD, "aby": 0xB9, "idx": 0xA1, "idy": 0xB1},
    "LDX": {"#": 0xA2, "zpg": 0xA6, "zpy": 0xB6, "abs": 0xAE, "aby": 0xBE},
    "LDY": {"#": 0xA0, "zpg": 0xA4, "zpx": 0xB4, "abs": 0xAC, "abx": 0xBC},
    "LSR": {"acc": 0x4A, "zpg": 0x46, "zpx": 0x56, "abs": 0x4E, "abx": 0x5E},
    "ORA": {"#": 0x09, "zpg": 0x05, "zpx": 0x15, "abs": 0x0D, "abx": 0x1D, "aby": 0x19, "idx": 0x01, "idy": 0x11},
    "ROL": {"acc": 0x2A, "zpg": 0x26, "zpx": 0x36, "abs": 0x2E, "abx": 0x3E},
    "ROR": {"acc": 0x6A, "zpg": 0x66, "zpx": 0x76, "abs": 0x6E, "abx": 0x7E},
    "SBC": {"#": 0xE9, "zpg": 0xE5, "zpx": 0xF5, "abs": 0xED, "abx": 0xFD, "aby": 0xF9, "idx": 0xE1, "idy": 0xF1},
    "STA": {"zpg": 0x85, "zpx": 0x95, "abs": 0x8D, "abx": 0x9D, "aby": 0x99, "idx": 0x81, "idy": 0x91},
    "STX": {"zpg": 0x86, "zpy": 0x96, "abs": 0x8E},
    "STY": {"zpg": 0x84, "zpx": 0x94, "abs": 0x8C},
    # 分支
    "BCC": {"rel": 0x90},
    "BCS": {"rel": 0xB0},
    "BEQ": {"rel": 0xF0},
    "BMI": {"rel": 0x30},
    "BNE": {"rel": 0xD0},
    "BPL": {"rel": 0x10},
    "BVC": {"rel": 0x50},
    "BVS": {"rel": 0x70},
    # 跳转/调用
    "JMP": {"abs": 0x4C, "ind": 0x6C},
    "JSR": {"abs": 0x20},
    "RTS": {"imp": 0x60},
    "RTI": {"imp": 0x40},
    # 栈操作
    "PHA": {"imp": 0x48},
    "PHP": {"imp": 0x08},
    "PLA": {"imp": 0x68},
    "PLP": {"imp": 0x28},
    # 传输指令
    "TAX": {"imp": 0xAA},
    "TAY": {"imp": 0xA8},
    "TXA": {"imp": 0x8A},
    "TYA": {"imp": 0x98},
    "TSX": {"imp": 0xBA},
    "TXS": {"imp": 0x9A},
    # 标志位操作
    "CLC": {"imp": 0x18},
    "CLD": {"imp": 0xD8},
    "CLI": {"imp": 0x58},
    "CLV": {"imp": 0xB8},
    "SEC": {"imp": 0x38},
    "SED": {"imp": 0xF8},
    "SEI": {"imp": 0x78},
    # 系统
    "BRK": {"imp": 0x00},
    "NOP": {"imp": 0xEA},
    # 未官方文档化但常用
    "KIL": {"imp": 0x02},  # 也叫 JAM/HLT
}


@dataclass
class TokenLine:
    """解析后的源码行。"""

    line_no: int
    label: str | None = None
    mnemonic: str | None = None
    operand: str | None = None
    comment: str = ""
    is_pseudo: bool = False  # DB, DW


@dataclass
class AssembledLine:
    """汇编结果行（用于 listing）。"""

    line_no: int
    addr: int
    bytes: list[int] = field(default_factory=list)
    source: str = ""
    needs_fixup: bool = False  # 前向引用需要修正


class AssembleError(Exception):
    """汇编错误。"""

    def __init__(self, message: str, line_no: int = 0) -> None:
        self.line_no = line_no
        super().__init__(f"第 {line_no} 行: {message}" if line_no else message)


class Assembler:
    """6502 汇编器。"""

    def __init__(self) -> None:
        self._labels: dict[str, int] = {}
        self._listing: list[AssembledLine] = []
        self._origin: int = 0

    # ── 公开接口 ──────────────────────────────────────────────

    def assemble(self, source: str, origin: int = 0x0000) -> bytearray:
        """两级扫描汇编，返回二进制数据。"""
        self._origin = origin
        self._labels.clear()
        self._listing.clear()

        lines = self._tokenize(source)
        self._pass1(lines)
        return self._pass2(lines)

    def get_listing(self) -> str:
        """返回 listing 文本。"""
        out: list[str] = []
        for al in self._listing:
            addr_str = f"{al.addr:04X}"
            if al.bytes:
                hex_str = " ".join(f"{b:02X}" for b in al.bytes)
                hex_str = hex_str.ljust(12)
            else:
                hex_str = " " * 12
            fixup = " *" if al.needs_fixup else "  "
            src = al.source.rstrip()
            out.append(f"{addr_str}    {hex_str}{fixup} {src}")
        return "\n".join(out)

    # ── 分词 ──────────────────────────────────────────────────

    def _tokenize(self, source: str) -> list[TokenLine]:
        """将源码解析为结构化行。"""
        result: list[TokenLine] = []
        for line_no, raw in enumerate(source.splitlines(), 1):
            tl = self._parse_line(line_no, raw)
            if tl is not None:
                result.append(tl)
        return result

    def _parse_line(self, line_no: int, raw: str) -> TokenLine | None:
        """解析单行源码。"""
        # 分离注释
        comment = ""
        code = raw
        for sep in (";", "//"):
            idx = raw.find(sep)
            if idx >= 0:
                comment = raw[idx:]
                code = raw[:idx]
                break

        code = code.strip()
        if not code:
            return None  # 空行（含纯注释行）

        tl = TokenLine(line_no=line_no, comment=comment)

        # 提取标签
        if code.startswith(".") or (code[0].isalpha() or code[0] == "_"):
            # 检查是否是 label: 格式
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)", code)
            if m:
                tl.label = m.group(1)
                code = m.group(2).strip()
            elif code.startswith("."):
                # .label: 格式
                m = re.match(r"^\.([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)", code)
                if m:
                    tl.label = "." + m.group(1)
                    code = m.group(2).strip()

        if not code:
            # 只有标签的行
            return tl

        # 提取指令和操作数
        parts = code.split(None, 1)
        tl.mnemonic = parts[0].upper()
        if len(parts) > 1:
            tl.operand = parts[1].strip()

        # 标记伪指令
        if tl.mnemonic in ("DB", "DW", "BYTE", "WORD"):
            tl.is_pseudo = True
            if tl.mnemonic == "BYTE":
                tl.mnemonic = "DB"
            elif tl.mnemonic == "WORD":
                tl.mnemonic = "DW"

        return tl

    # ── 第一级扫描 ────────────────────────────────────────────

    def _pass1(self, lines: list[TokenLine]) -> None:
        """收集标签地址，计算每行大小。"""
        addr = self._origin
        for tl in lines:
            if tl.label:
                key = tl.label.upper()
                if key in self._labels:
                    raise AssembleError(f"标签重复定义: {tl.label}", tl.line_no)
                self._labels[key] = addr

            if tl.mnemonic is None:
                continue

            if tl.is_pseudo:
                addr += self._pseudo_size(tl)
            elif tl.mnemonic in _OPCODES:
                if tl.mnemonic in _BRANCH_OPS:
                    addr += 2
                elif tl.operand is None:
                    # 隐含/累加器
                    addr += 1
                else:
                    addr += self._estimate_size(tl.mnemonic, tl.operand)
            else:
                raise AssembleError(f"未知指令: {tl.mnemonic}", tl.line_no)

    def _pseudo_size(self, tl: TokenLine) -> int:
        """计算伪指令占用字节数。"""
        if tl.operand is None:
            raise AssembleError(f"{tl.mnemonic} 需要操作数", tl.line_no)
        if tl.mnemonic == "DB":
            return self._db_size(tl.operand)
        elif tl.mnemonic == "DW":
            return len(self._split_operands(tl.operand)) * 2
        return 0

    def _db_size(self, operand: str) -> int:
        """计算 DB 操作数的字节数。"""
        parts = self._split_operands(operand)
        size = 0
        for p in parts:
            p = p.strip()
            if p.startswith('"') and p.endswith('"'):
                size += len(p) - 2  # 去掉引号
            elif p.startswith("'") and p.endswith("'"):
                size += len(p) - 2
            else:
                size += 1
        return size

    def _estimate_size(self, mnemonic: str, operand: str) -> int:
        """估算指令大小（用于 pass1）。"""
        operand = operand.strip()

        # 立即寻址
        if operand.startswith("#"):
            return 2

        # 间接寻址
        if "(" in operand:
            if operand.endswith("),Y") or operand.endswith("), y"):
                return 2  # IDY
            elif operand.startswith("(") and ",X)" in operand.lower():
                return 2  # IDX
            else:
                return 3  # IND

        # 带寄存器后缀
        upper = operand.upper()
        if upper.endswith(",X") or upper.endswith(", Y"):
            # 去掉后缀看地址大小
            addr_part = operand[: operand.rfind(",")].strip()
            if self._is_likely_zp(addr_part):
                return 2
            return 3
        if upper.endswith(",Y") or upper.endswith(", Y"):
            addr_part = operand[: operand.rfind(",")].strip()
            if self._is_likely_zp(addr_part):
                return 2
            return 3

        # 标签引用 — 假设绝对地址（3字节），标签值在 pass2 修正
        if not operand.startswith("$"):
            return 3

        # 数字地址
        addr_val = self._parse_number(operand)
        if addr_val is not None and addr_val <= 0xFF:
            return 2
        return 3

    def _is_likely_zp(self, addr_str: str) -> bool:
        """判断地址是否可能是零页。"""
        addr_str = addr_str.strip()
        if addr_str.startswith("$"):
            try:
                val = int(addr_str[1:], 16)
                return val <= 0xFF
            except ValueError:
                return False
        # 标签 — 无法在 pass1 确定，先假设绝对
        return False

    # ── 第二级扫描 ────────────────────────────────────────────

    def _pass2(self, lines: list[TokenLine]) -> bytearray:
        """生成机器码。"""
        result = bytearray()
        addr = self._origin

        for tl in lines:
            al = AssembledLine(line_no=tl.line_no, addr=addr, source=self._reconstruct_source(tl))

            if tl.mnemonic is None:
                continue

            if tl.is_pseudo:
                data = self._assemble_pseudo(tl)
                al.bytes = list(data)
                result.extend(data)
                addr += len(data)
            elif tl.mnemonic in _OPCODES:
                code = self._assemble_instruction(tl, addr)
                al.bytes = list(code)

                # 检查分支指令是否需要修正
                if tl.mnemonic in _BRANCH_OPS and tl.operand:
                    target = self._eval_expr(tl.operand, tl.line_no)
                    offset = target - (addr + 2)
                    if not (-128 <= offset <= 127):
                        raise AssembleError(f"分支目标超出范围: {offset}", tl.line_no)

                result.extend(code)
                addr += len(code)
            else:
                raise AssembleError(f"未知指令: {tl.mnemonic}", tl.line_no)

            self._listing.append(al)

        return result

    def _reconstruct_source(self, tl: TokenLine) -> str:
        """重建源码行（用于 listing）。"""
        parts: list[str] = []
        if tl.label:
            parts.append(f"{tl.label}:")
        if tl.mnemonic:
            parts.append(tl.mnemonic)
            if tl.operand is not None:
                parts.append(tl.operand)
        return " ".join(parts)

    def _assemble_instruction(self, tl: TokenLine, current_addr: int) -> bytes:
        """汇编单条指令。"""
        mnemonic = tl.mnemonic
        assert mnemonic is not None
        modes = _OPCODES[mnemonic]

        # 分支指令特殊处理
        if mnemonic in _BRANCH_OPS:
            if tl.operand is None:
                raise AssembleError(f"{mnemonic} 需要目标地址", tl.line_no)
            target = self._eval_expr(tl.operand, tl.line_no)
            offset = target - (current_addr + 2)
            if not (-128 <= offset <= 127):
                raise AssembleError(f"分支目标超出范围: 偏移 {offset}", tl.line_no)
            return bytes([modes["rel"], offset & 0xFF])

        # 无操作数
        if tl.operand is None:
            if "imp" in modes:
                return bytes([modes["imp"]])
            elif "acc" in modes:
                return bytes([modes["acc"]])
            else:
                raise AssembleError(f"{mnemonic} 需要操作数", tl.line_no)

        operand = tl.operand.strip()

        # 累加器寻址
        if operand.upper() == "A" and "acc" in modes:
            return bytes([modes["acc"]])

        # 立即寻址
        if operand.startswith("#"):
            if "#" not in modes:
                raise AssembleError(f"{mnemonic} 不支持立即寻址", tl.line_no)
            val = self._eval_expr(operand[1:], tl.line_no)
            return bytes([modes["#"], val & 0xFF])

        # 间接寻址 (xxx,X) / (xxx),Y / (xxxx)
        if "(" in operand:
            return self._assemble_indirect(mnemonic, modes, operand, tl.line_no)

        # 带索引寄存器
        if operand.upper().endswith(",X"):
            addr_part = operand[:-2].strip()
            val = self._eval_expr(addr_part, tl.line_no)
            if "zpx" in modes and val <= 0xFF:
                return bytes([modes["zpx"], val & 0xFF])
            elif "abx" in modes:
                return bytes([modes["abx"], val & 0xFF, (val >> 8) & 0xFF])
            else:
                raise AssembleError(f"{mnemonic} 不支持 ,X 寻址", tl.line_no)

        if operand.upper().endswith(",Y"):
            addr_part = operand[:-2].strip()
            val = self._eval_expr(addr_part, tl.line_no)
            if "zpy" in modes and val <= 0xFF:
                return bytes([modes["zpy"], val & 0xFF])
            elif "aby" in modes:
                return bytes([modes["aby"], val & 0xFF, (val >> 8) & 0xFF])
            else:
                raise AssembleError(f"{mnemonic} 不支持 ,Y 寻址", tl.line_no)

        # 普通地址
        val = self._eval_expr(operand, tl.line_no)

        # 优先选择零页（当值 <= 0xFF 且支持零页模式时）
        if "zpg" in modes and val <= 0xFF:
            return bytes([modes["zpg"], val & 0xFF])
        elif "abs" in modes:
            return bytes([modes["abs"], val & 0xFF, (val >> 8) & 0xFF])
        elif "zpg" in modes:
            # 只有零页模式
            return bytes([modes["zpg"], val & 0xFF])
        else:
            raise AssembleError(f"{mnemonic} 不支持该寻址模式", tl.line_no)

    def _assemble_indirect(
        self, mnemonic: str, modes: dict[str, int], operand: str, line_no: int
    ) -> bytes:
        """汇编间接寻址指令。"""
        inner = operand.strip()

        # (addr,X) — IDX
        if inner.startswith("(") and inner.upper().endswith(",X)"):
            if "idx" not in modes:
                raise AssembleError(f"{mnemonic} 不支持 (间接,X) 寻址", line_no)
            addr_str = inner[1 : inner.upper().rfind(",X)")].strip()
            val = self._eval_expr(addr_str, line_no)
            return bytes([modes["idx"], val & 0xFF])

        # (addr),Y — IDY
        if inner.startswith("(") and inner.upper().endswith("),Y"):
            if "idy" not in modes:
                raise AssembleError(f"{mnemonic} 不支持 (间接),Y 寻址", line_no)
            addr_str = inner[1 : inner.upper().find(")")].strip()
            val = self._eval_expr(addr_str, line_no)
            return bytes([modes["idy"], val & 0xFF])

        # (addr) — IND
        if inner.startswith("(") and inner.endswith(")"):
            if "ind" not in modes:
                raise AssembleError(f"{mnemonic} 不支持间接寻址", line_no)
            addr_str = inner[1:-1].strip()
            val = self._eval_expr(addr_str, line_no)
            return bytes([modes["ind"], val & 0xFF, (val >> 8) & 0xFF])

        raise AssembleError(f"无法解析间接寻址: {operand}", line_no)

    # ── 伪指令汇编 ───────────────────────────────────────────

    def _assemble_pseudo(self, tl: TokenLine) -> bytearray:
        """汇编伪指令。"""
        assert tl.operand is not None
        if tl.mnemonic == "DB":
            return self._assemble_db(tl.operand, tl.line_no)
        elif tl.mnemonic == "DW":
            return self._assemble_dw(tl.operand, tl.line_no)
        raise AssembleError(f"未知伪指令: {tl.mnemonic}", tl.line_no)

    def _assemble_db(self, operand: str, line_no: int) -> bytearray:
        """汇编 DB 伪指令。"""
        result = bytearray()
        parts = self._split_operands(operand)
        for p in parts:
            p = p.strip()
            if p.startswith('"') and p.endswith('"'):
                result.extend(p[1:-1].encode("ascii"))
            elif p.startswith("'") and p.endswith("'"):
                s = p[1:-1]
                if len(s) == 1:
                    result.append(ord(s))
                else:
                    result.extend(s.encode("ascii"))
            else:
                val = self._eval_expr(p, line_no)
                result.append(val & 0xFF)
        return result

    def _assemble_dw(self, operand: str, line_no: int) -> bytearray:
        """汇编 DW 伪指令。"""
        result = bytearray()
        parts = self._split_operands(operand)
        for p in parts:
            val = self._eval_expr(p.strip(), line_no)
            result.extend([val & 0xFF, (val >> 8) & 0xFF])  # 小端序
        return result

    # ── 表达式求值 ────────────────────────────────────────────

    def _eval_expr(self, expr: str, line_no: int = 0) -> int:
        """递归下降表达式求值。"""
        expr = expr.strip()
        pos = [0]

        def peek() -> str | None:
            while pos[0] < len(expr) and expr[pos[0]] == " ":
                pos[0] += 1
            if pos[0] < len(expr):
                return expr[pos[0]]
            return None

        def consume() -> str:
            while pos[0] < len(expr) and expr[pos[0]] == " ":
                pos[0] += 1
            if pos[0] < len(expr):
                ch = expr[pos[0]]
                pos[0] += 1
                return ch
            return ""

        def parse_or() -> int:
            left = parse_xor()
            while peek() == "|":
                consume()
                left |= parse_xor()
            return left

        def parse_xor() -> int:
            left = parse_and()
            while peek() == "^":
                consume()
                left ^= parse_and()
            return left

        def parse_and() -> int:
            left = parse_shift()
            while peek() == "&":
                consume()
                left &= parse_shift()
            return left

        def parse_shift() -> int:
            left = parse_add()
            while True:
                if pos[0] + 1 < len(expr) and expr[pos[0] : pos[0] + 2] == "<<":
                    pos[0] += 2
                    left <<= parse_add()
                elif pos[0] + 1 < len(expr) and expr[pos[0] : pos[0] + 2] == ">>":
                    pos[0] += 2
                    left >>= parse_add()
                else:
                    break
            return left

        def parse_add() -> int:
            left = parse_mul()
            while True:
                if peek() == "+":
                    consume()
                    left += parse_mul()
                elif peek() == "-":
                    consume()
                    left -= parse_mul()
                else:
                    break
            return left

        def parse_mul() -> int:
            left = parse_unary()
            while True:
                if peek() == "*":
                    consume()
                    left *= parse_unary()
                elif peek() == "/":
                    consume()
                    divisor = parse_unary()
                    if divisor == 0:
                        raise AssembleError("除零错误", line_no)
                    left //= divisor
                else:
                    break
            return left

        def parse_unary() -> int:
            if peek() == "-":
                consume()
                return -parse_primary()
            elif peek() == "~":
                consume()
                return ~parse_primary()
            elif peek() == "<":
                consume()
                # 低字节
                val = parse_primary()
                return val & 0xFF
            elif peek() == ">":
                consume()
                # 高字节
                val = parse_primary()
                return (val >> 8) & 0xFF
            return parse_primary()

        def parse_primary() -> int:
            while peek() == " ":
                consume()

            if peek() is None:
                raise AssembleError("表达式为空", line_no)

            # 括号
            if peek() == "(":
                consume()
                val = parse_or()
                if peek() == ")":
                    consume()
                return val

            # 十六进制 $xx 或 $xxxx
            if peek() == "$":
                consume()
                hex_str = ""
                while pos[0] < len(expr) and expr[pos[0]] in "0123456789abcdefABCDEF":
                    hex_str += expr[pos[0]]
                    pos[0] += 1
                if not hex_str:
                    raise AssembleError("无效的十六进制数", line_no)
                return int(hex_str, 16)

            # 二进制 %xxxx
            if peek() == "%":
                consume()
                bin_str = ""
                while pos[0] < len(expr) and expr[pos[0]] in "01":
                    bin_str += expr[pos[0]]
                    pos[0] += 1
                if not bin_str:
                    raise AssembleError("无效的二进制数", line_no)
                return int(bin_str, 2)

            # 字符 'x'
            if peek() == "'":
                consume()
                if pos[0] < len(expr):
                    ch = expr[pos[0]]
                    pos[0] += 1
                    if peek() == "'":
                        consume()
                    return ord(ch)
                raise AssembleError("无效的字符常量", line_no)

            # 十进制数字
            p = peek()
            if p is not None and p.isdigit():
                num_str = ""
                while pos[0] < len(expr) and expr[pos[0]].isdigit():
                    num_str += expr[pos[0]]
                    pos[0] += 1
                return int(num_str)

            # 标签
            p = peek()
            if p is not None and (p.isalpha() or p == "_" or p == "."):
                label = ""
                while pos[0] < len(expr) and (
                    expr[pos[0]].isalnum() or expr[pos[0]] in "_."  # noqa: SIM109
                ):
                    label += expr[pos[0]]
                    pos[0] += 1
                label_upper = label.upper()
                if label_upper in self._labels:
                    return self._labels[label_upper]
                # .label 也尝试
                if label.startswith("."):
                    dot_upper = label.upper()
                    if dot_upper in self._labels:
                        return self._labels[dot_upper]
                raise AssembleError(f"未定义的标签: {label}", line_no)

            raise AssembleError(f"无法解析表达式: {expr[pos[0]:]}", line_no)

        return parse_or()

    # ── 辅助方法 ──────────────────────────────────────────────

    def _split_operands(self, operand: str) -> list[str]:
        """按逗号分割操作数，但不分割字符串内的逗号。"""
        result: list[str] = []
        current = ""
        in_string = False
        string_char = ""
        for ch in operand:
            if in_string:
                current += ch
                if ch == string_char:
                    in_string = False
            elif ch in ('"', "'"):
                in_string = True
                string_char = ch
                current += ch
            elif ch == ",":
                result.append(current)
                current = ""
            else:
                current += ch
        if current:
            result.append(current)
        return result

    @staticmethod
    def _parse_number(s: str) -> int | None:
        """尝试解析数字。"""
        s = s.strip()
        if s.startswith("$"):
            try:
                return int(s[1:], 16)
            except ValueError:
                return None
        if s.startswith("%"):
            try:
                return int(s[1:], 2)
            except ValueError:
                return None
        try:
            return int(s)
        except ValueError:
            return None
