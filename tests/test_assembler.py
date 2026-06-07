"""汇编器测试。"""

from __future__ import annotations

import pytest

from fc_emu.assembler import AssembleError, Assembler


@pytest.fixture
def asm() -> Assembler:
    return Assembler()


# ── 寻址模式测试 ──────────────────────────────────────────────


class TestAddrModes:
    """各种寻址模式的汇编正确性测试。"""

    def test_implied(self, asm: Assembler) -> None:
        """隐含寻址: NOP, BRK, RTI 等。"""
        code = asm.assemble("NOP\nBRK\nRTI")
        assert code == bytes([0xEA, 0x00, 0x40])

    def test_accumulator(self, asm: Assembler) -> None:
        """累加器寻址: ASL A, LSR A。"""
        code = asm.assemble("ASL A\nLSR A")
        assert code == bytes([0x0A, 0x4A])

    def test_immediate(self, asm: Assembler) -> None:
        """立即寻址: LDA #$xx。"""
        code = asm.assemble("LDA #$42\nLDX #$00")
        assert code == bytes([0xA9, 0x42, 0xA2, 0x00])

    def test_zero_page(self, asm: Assembler) -> None:
        """零页寻址: LDA $xx。"""
        code = asm.assemble("LDA $10\nSTA $20")
        assert code == bytes([0xA5, 0x10, 0x85, 0x20])

    def test_zero_page_x(self, asm: Assembler) -> None:
        """零页,X: LDA $xx,X。"""
        code = asm.assemble("LDA $10,X\nSTA $20,X")
        assert code == bytes([0xB5, 0x10, 0x95, 0x20])

    def test_zero_page_y(self, asm: Assembler) -> None:
        """零页,Y: LDX $xx,Y。"""
        code = asm.assemble("LDX $10,Y\nSTX $20,Y")
        assert code == bytes([0xB6, 0x10, 0x96, 0x20])

    def test_absolute(self, asm: Assembler) -> None:
        """绝对寻址: JMP $xxxx。"""
        code = asm.assemble("JMP $1234\nSTA $2000")
        assert code == bytes([0x4C, 0x34, 0x12, 0x8D, 0x00, 0x20])

    def test_absolute_x(self, asm: Assembler) -> None:
        """绝对,X: LDA $xxxx,X。"""
        code = asm.assemble("LDA $1234,X")
        assert code == bytes([0xBD, 0x34, 0x12])

    def test_absolute_y(self, asm: Assembler) -> None:
        """绝对,Y: LDA $xxxx,Y。"""
        code = asm.assemble("LDA $1234,Y")
        assert code == bytes([0xB9, 0x34, 0x12])

    def test_indirect(self, asm: Assembler) -> None:
        """间接寻址: JMP ($xxxx)。"""
        code = asm.assemble("JMP ($1234)")
        assert code == bytes([0x6C, 0x34, 0x12])

    def test_indexed_indirect(self, asm: Assembler) -> None:
        """(间接,X): LDA ($xx,X)。"""
        code = asm.assemble("LDA ($10,X)")
        assert code == bytes([0xA1, 0x10])

    def test_indirect_indexed(self, asm: Assembler) -> None:
        """(间接),Y: LDA ($xx),Y。"""
        code = asm.assemble("LDA ($10),Y")
        assert code == bytes([0xB1, 0x10])

    def test_branch(self, asm: Assembler) -> None:
        """分支指令: BEQ/BNE 等。"""
        code = asm.assemble("BEQ $0602", origin=0x0600)
        # offset = 0x0602 - (0x0600 + 2) = 0
        assert code == bytes([0xF0, 0x00])

    def test_branch_backward(self, asm: Assembler) -> None:
        """向后分支。"""
        code = asm.assemble("LDA #$01\nBNE $0600", origin=0x0600)
        # LDA #$01 at $0600 (2 bytes), BNE at $0602
        # offset = $0600 - ($0602 + 2) = -4
        assert code[2] == 0xD0  # BNE opcode
        assert code[3] == (-4 & 0xFF)  # offset = 0xFC


# ── 标签测试 ──────────────────────────────────────────────────


class TestLabels:
    """标签和前向引用测试。"""

    def test_simple_label(self, asm: Assembler) -> None:
        """基本标签使用。"""
        code = asm.assemble("start:\nLDA #$0A\nSTA $10", origin=0x0600)
        assert code == bytes([0xA9, 0x0A, 0x85, 0x10])

    def test_label_reference(self, asm: Assembler) -> None:
        """标签作为地址引用。"""
        code = asm.assemble("loop:\nLDA #$00\nJMP loop", origin=0x0600)
        # JMP loop → JMP $0600, starts at byte 2
        assert code[2:] == bytes([0x4C, 0x00, 0x06])

    def test_forward_reference(self, asm: Assembler) -> None:
        """前向引用。"""
        code = asm.assemble("JMP end\nLDA #$01\nend:\nNOP", origin=0x0600)
        # JMP end → JMP $0605
        assert code[0] == 0x4C
        assert code[1] == 0x05  # low byte
        assert code[2] == 0x06  # high byte

    def test_forward_branch(self, asm: Assembler) -> None:
        """前向分支引用。"""
        code = asm.assemble("BEQ skip\nLDA #$01\nskip:\nNOP", origin=0x0600)
        # BEQ skip at $0600, skip = $0604
        # offset = $0604 - ($0602) = 2
        assert code[0] == 0xF0
        assert code[1] == 0x02

    def test_branch_backward_with_label(self, asm: Assembler) -> None:
        """向后分支标签。"""
        code = asm.assemble("loop:\nNOP\nBNE loop", origin=0x0600)
        # NOP at $0600, BNE at $0601
        # offset = $0600 - ($0601 + 2) = -3
        assert code[1] == 0xD0
        assert code[2] == (-3 & 0xFF)

    def test_duplicate_label_error(self, asm: Assembler) -> None:
        """重复标签报错。"""
        with pytest.raises(AssembleError, match="标签重复定义"):
            asm.assemble("label:\nNOP\nlabel:\nNOP")

    def test_undefined_label_error(self, asm: Assembler) -> None:
        """未定义标签报错。"""
        with pytest.raises(AssembleError, match="未定义的标签"):
            asm.assemble("JMP nowhere")

    def test_label_with_dot(self, asm: Assembler) -> None:
        """点号标签。"""
        code = asm.assemble(".loop:\nNOP\nBNE .loop", origin=0x0600)
        assert code[1] == 0xD0


# ── 伪指令测试 ────────────────────────────────────────────────


class TestPseudo:
    """DB/DW 伪指令测试。"""

    def test_db_hex(self, asm: Assembler) -> None:
        """DB 十六进制字节。"""
        code = asm.assemble("DB $48, $65, $6C, $6C, $6F")
        assert code == b"Hello"

    def test_db_string(self, asm: Assembler) -> None:
        """DB 字符串。"""
        code = asm.assemble('DB "Hello"')
        assert code == b"Hello"

    def test_db_char(self, asm: Assembler) -> None:
        """DB 单字符。"""
        code = asm.assemble("DB 'A'")
        assert code == bytes([0x41])

    def test_db_mixed(self, asm: Assembler) -> None:
        """DB 混合数据。"""
        code = asm.assemble('DB $01, "AB", $02')
        assert code == bytes([0x01, 0x41, 0x42, 0x02])

    def test_dw_little_endian(self, asm: Assembler) -> None:
        """DW 小端序。"""
        code = asm.assemble("DW $1234")
        assert code == bytes([0x34, 0x12])

    def test_dw_multiple(self, asm: Assembler) -> None:
        """DW 多个值。"""
        code = asm.assemble("DW $0001, $0002")
        assert code == bytes([0x01, 0x00, 0x02, 0x00])

    def test_db_with_label_ref(self, asm: Assembler) -> None:
        """DB 引用标签地址。"""
        code = asm.assemble("data:\nDB $41\naddr:\nDW data", origin=0x0600)
        # data = $0600, addr = $0601
        assert code[1:] == bytes([0x00, 0x06])  # DW $0600 小端


# ── 表达式测试 ────────────────────────────────────────────────


class TestExpressions:
    """表达式计算测试。"""

    def test_hex_literal(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$FF")
        assert code == bytes([0xA9, 0xFF])

    def test_decimal_literal(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #255")
        assert code == bytes([0xA9, 0xFF])

    def test_binary_literal(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #%10101010")
        assert code == bytes([0xA9, 0xAA])

    def test_char_literal(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #'A'")
        assert code == bytes([0xA9, 0x41])

    def test_addition(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$0A+$05")
        assert code == bytes([0xA9, 0x0F])

    def test_subtraction(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$10-$05")
        assert code == bytes([0xA9, 0x0B])

    def test_bitwise_or(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$0F|$F0")
        assert code == bytes([0xA9, 0xFF])

    def test_bitwise_and(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$FF&$0F")
        assert code == bytes([0xA9, 0x0F])

    def test_bitwise_xor(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$FF^$0F")
        assert code == bytes([0xA9, 0xF0])

    def test_shift_left(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$01<<4")
        assert code == bytes([0xA9, 0x10])

    def test_shift_right(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$80>>4")
        assert code == bytes([0xA9, 0x08])

    def test_parentheses(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #($0A+$05)*2")
        assert code == bytes([0xA9, 0x1E])

    def test_high_byte(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$1234>>8")
        assert code == bytes([0xA9, 0x12])

    def test_low_byte(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #$1234&$FF")
        assert code == bytes([0xA9, 0x34])

    def test_label_in_expression(self, asm: Assembler) -> None:
        code = asm.assemble("data:\nDB $01\nLDA #data", origin=0x0600)
        assert code[1] == 0xA9  # LDA immediate
        assert code[2] == 0x00  # data 低字节 = $0600 & $FF = $00

    def test_complex_expression(self, asm: Assembler) -> None:
        code = asm.assemble("LDA #($01+$02)*$03-$01")
        # (1+2)*3-1 = 8
        assert code == bytes([0xA9, 0x08])


# ── 完整程序测试 ──────────────────────────────────────────────


class TestFullPrograms:
    """完整程序汇编测试。"""

    def test_simple_program(self, asm: Assembler) -> None:
        """简单程序: 设置累加器并循环。"""
        source = """\
    LDA #$00
    TAX
loop:
    CLC
    ADC #$01
    CMP #$0A
    BNE loop
    BRK
"""
        code = asm.assemble(source, origin=0x0600)
        assert code[0] == 0xA9  # LDA #imm
        assert code[2] == 0xAA  # TAX
        assert code[3] == 0x18  # CLC
        assert code[4] == 0x69  # ADC #imm
        assert code[6] == 0xC9  # CMP #imm
        assert code[8] == 0xD0  # BNE
        assert code[9] == 0xF9  # offset = $0603 - $060A = -7
        assert code[10] == 0x00  # BRK

    def test_program_with_data(self, asm: Assembler) -> None:
        """带数据段的程序。"""
        source = """\
    LDA data
    BRK
data:
    DB $42
"""
        code = asm.assemble(source, origin=0x0600)
        # LDA data (零页: data=$0604, 但 > $FF 所以用绝对)
        assert code[0] == 0xAD  # LDA abs
        assert code[1] == 0x04  # low byte of data
        assert code[2] == 0x06  # high byte of data

    def test_program_with_forward_refs(self, asm: Assembler) -> None:
        """多个前向引用。"""
        source = """\
    JMP start
msg:
    DB "Hi"
start:
    LDA #$00
    JSR sub
    BRK
sub:
    RTS
"""
        code = asm.assemble(source, origin=0x0600)
        # JMP start → $0605
        assert code[0] == 0x4C
        assert code[1] == 0x05
        assert code[2] == 0x06

    def test_decimal_string(self, asm: Assembler) -> None:
        """DB 中的十进制数字。"""
        code = asm.assemble("DB 65, 66, 67")
        assert code == b"ABC"


# ── Listing 输出测试 ──────────────────────────────────────────


class TestListing:
    """Listing 文件输出测试。"""

    def test_basic_listing(self, asm: Assembler) -> None:
        source = "LDA #$0A\nSTA $10"
        asm.assemble(source, origin=0x0600)
        listing = asm.get_listing()
        assert "0600" in listing
        assert "A9 0A" in listing
        assert "LDA #$0A" in listing
        assert "0602" in listing
        assert "85 10" in listing
        assert "STA $10" in listing

    def test_listing_with_label(self, asm: Assembler) -> None:
        source = "loop:\nNOP\nJMP loop"
        asm.assemble(source, origin=0x0600)
        listing = asm.get_listing()
        assert "NOP" in listing
        assert "JMP loop" in listing

    def test_listing_with_db(self, asm: Assembler) -> None:
        source = 'DB "Hello"'
        asm.assemble(source, origin=0x0600)
        listing = asm.get_listing()
        assert "48 65 6C 6C 6F" in listing


# ── 错误处理测试 ──────────────────────────────────────────────


class TestErrors:
    """错误情况测试。"""

    def test_unknown_instruction(self, asm: Assembler) -> None:
        with pytest.raises(AssembleError, match="未知指令"):
            asm.assemble("FOO $10")

    def test_missing_operand(self, asm: Assembler) -> None:
        with pytest.raises(AssembleError, match="需要操作数"):
            asm.assemble("LDA")

    def test_branch_out_of_range(self, asm: Assembler) -> None:
        """分支超出范围。"""
        # 创建一个足够大的程序使分支超出范围
        source = "BEQ far\n" + "NOP\n" * 130 + "far:\nNOP"
        with pytest.raises(AssembleError, match="分支目标超出范围"):
            asm.assemble(source, origin=0x0600)

    def test_invalid_hex(self, asm: Assembler) -> None:
        with pytest.raises(AssembleError, match="无效的十六进制数"):
            asm.assemble("LDA #$$$")

    def test_db_needs_operand(self, asm: Assembler) -> None:
        with pytest.raises(AssembleError, match="需要操作数"):
            tl = asm._tokenize("DB")[0]
            asm._pseudo_size(tl)
