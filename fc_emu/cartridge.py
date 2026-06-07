"""Cartridge - iNES ROM 加载与解析。"""

from __future__ import annotations

from dataclasses import dataclass

from fc_emu.mapper.base import Mapper
from fc_emu.mapper.mapper4 import Mapper4


@dataclass
class INesHeader:
    """iNES header 信息。"""

    prg_size: int  # PRG ROM 大小（字节）
    chr_size: int  # CHR ROM 大小（字节）
    mapper: int  # Mapper 编号
    mirror_mode: int  # 0=horizontal, 1=vertical
    has_battery: bool
    has_trainer: bool
    four_screen: bool


HEADER_SIZE = 16
PRG_BANK_SIZE = 16384  # 16KB
CHR_BANK_SIZE = 8192  # 8KB
TRAINER_SIZE = 512


def load_rom(path: str) -> tuple[INesHeader, Mapper]:
    """加载 iNES ROM 文件，返回 header 和 mapper 实例。"""
    with open(path, "rb") as f:
        data = f.read()

    # 解析 header
    if data[0:4] != b"NES\x1a":
        raise ValueError(f"无效的 iNES 文件: magic = {data[0:4]}")

    header = INesHeader(
        prg_size=data[4] * PRG_BANK_SIZE,
        chr_size=data[5] * CHR_BANK_SIZE,
        mapper=(data[6] >> 4) | (data[7] & 0xF0),
        mirror_mode=data[6] & 1,
        has_battery=bool(data[6] & 2),
        has_trainer=bool(data[6] & 4),
        four_screen=bool(data[6] & 8),
    )

    offset = HEADER_SIZE
    if header.has_trainer:
        offset += TRAINER_SIZE

    prg_data = data[offset : offset + header.prg_size]
    offset += header.prg_size
    chr_data = data[offset : offset + header.chr_size]

    # CHR 为空时使用 CHR RAM
    if header.chr_size == 0:
        chr_data = b"\x00" * 8192  # 8KB CHR RAM

    # 创建 mapper
    mapper = _create_mapper(header.mapper, prg_data, chr_data)
    return header, mapper


def _create_mapper(mapper_id: int, prg_data: bytes, chr_data: bytes) -> Mapper:
    """根据 mapper ID 创建对应的 mapper 实例。"""
    if mapper_id == 4:
        return Mapper4(prg_data, chr_data)
    raise NotImplementedError(f"不支持的 mapper: {mapper_id}")
