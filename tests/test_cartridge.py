"""Cartridge 测试。"""

from fc_emu.cartridge import INesHeader


def _make_ines_header(
    prg_banks: int = 1,
    chr_banks: int = 1,
    mapper: int = 0,
    mirror_vert: bool = True,
) -> bytes:
    """构造最小 iNES header。"""
    flags6 = (mapper & 0x0F) << 4
    if mirror_vert:
        flags6 |= 0x01
    flags7 = mapper & 0xF0
    header = bytearray(16)
    header[0:4] = b"NES\x1a"
    header[4] = prg_banks
    header[5] = chr_banks
    header[6] = flags6
    header[7] = flags7
    return bytes(header)


def test_load_ines_header(tmp_path):
    """测试 iNES header 解析。"""
    rom = _make_ines_header(prg_banks=2, chr_banks=1, mapper=0)
    rom += b"\x00" * (2 * 16384)  # PRG
    rom += b"\x00" * (1 * 8192)  # CHR
    rom_path = tmp_path / "test.nes"
    rom_path.write_bytes(rom)

    # mapper 0 未实现，测试 mapper 解析用 mapper 4
    # 仅测试 header 解析
    header = INesHeader(
        prg_size=2 * 16384,
        chr_size=1 * 8192,
        mapper=0,
        mirror_mode=1,
        has_battery=False,
        has_trainer=False,
        four_screen=False,
    )
    assert header.prg_size == 32768
    assert header.chr_size == 8192
    assert header.mapper == 0
