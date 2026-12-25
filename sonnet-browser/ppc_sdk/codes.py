"""Action-Replay-style code format for PPC weapon commands.

A code is a block of lines, each two 8-hex-digit words::

    01000100 00000000      GIVE_ITEM     item 0x0001 → slot 0
    02000101 00000000      BIND_ACTION   item 0x0001, action 1 → slot 0
    03000101 0000000A      SET_PARAM     item 0x0001, action 1, param 0 = 10
    10000000 00000001      IF_PHASE      next line runs only in ACTION_PHASE
    20000000 00000007      STORY_EVENT   event 7
    FF000000 1A2B3C4D      END           CRC-32 of every byte above

Word 1 = opcode (8 bits) | item index (16 bits) | action index (8 bits).
Word 2 = 32-bit value whose meaning depends on the opcode.

Lines address entries in PPC's item catalog (ppc_sdk.items), not memory.
Every block must end with END carrying the CRC-32, so a typo or a
truncated paste is rejected before anything runs.
"""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass
from enum import IntEnum

MAX_LINES = 64  # including END

_LINE_RE = re.compile(r"^([0-9A-Fa-f]{8})[ \t]+([0-9A-Fa-f]{8})$")


class CodeError(ValueError):
    def __init__(self, message: str, line_no: int | None = None) -> None:
        self.line_no = line_no
        super().__init__(f"line {line_no}: {message}" if line_no else message)


class Op(IntEnum):
    GIVE_ITEM = 0x01    # value = slot (0–7)
    BIND_ACTION = 0x02  # value = slot (0–7); the slot must hold this item
    SET_PARAM = 0x03    # value = param index << 24 | param value (24 bits)
    IF_PHASE = 0x10     # value = Phase; skip the next line unless it matches
    STORY_EVENT = 0x20  # value = story event id
    END = 0xFF          # value = CRC-32 of all preceding lines


class Phase(IntEnum):
    ACTION_PHASE = 1
    MEETING_PHASE = 2
    UPDATE_CLIENT_ROLE_STATE = 3


@dataclass(frozen=True)
class CodeLine:
    op: Op
    item: int = 0
    action: int = 0
    value: int = 0

    def __post_init__(self) -> None:
        if not 0 <= self.item <= 0xFFFF:
            raise CodeError("item index out of range")
        if not 0 <= self.action <= 0xFF:
            raise CodeError("action index out of range")
        if not 0 <= self.value <= 0xFFFFFFFF:
            raise CodeError("value out of range")

    def to_bytes(self) -> bytes:
        return bytes([self.op, self.item >> 8, self.item & 0xFF, self.action]) + self.value.to_bytes(4, "big")

    def format(self) -> str:
        raw = self.to_bytes().hex().upper()
        return f"{raw[:8]} {raw[8:]}"


def set_param_value(param_index: int, value: int) -> int:
    if not 0 <= param_index <= 0xFF or not 0 <= value <= 0xFFFFFF:
        raise CodeError("SET_PARAM param index or value out of range")
    return param_index << 24 | value


def _crc(lines: list[CodeLine]) -> int:
    return zlib.crc32(b"".join(line.to_bytes() for line in lines)) & 0xFFFFFFFF


def encode(lines: list[CodeLine]) -> str:
    """Format lines as a code block and append the END/CRC line."""
    if any(line.op is Op.END for line in lines):
        raise CodeError("END is added by encode(); do not pass it")
    if not 1 <= len(lines) <= MAX_LINES - 1:
        raise CodeError(f"a block holds 1..{MAX_LINES - 1} lines before END")
    body = list(lines) + [CodeLine(Op.END, value=_crc(list(lines)))]
    return "\n".join(line.format() for line in body)


def parse(text: str) -> list[CodeLine]:
    """Parse and check a code block. Returns the lines without END."""
    raw = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not raw:
        raise CodeError("empty code")
    if len(raw) > MAX_LINES:
        raise CodeError(f"more than {MAX_LINES} lines")
    lines: list[CodeLine] = []
    for no, text_line in enumerate(raw, start=1):
        m = _LINE_RE.match(text_line)
        if not m:
            raise CodeError("expected two 8-digit hex words", no)
        data = bytes.fromhex(m.group(1) + m.group(2))
        try:
            op = Op(data[0])
        except ValueError:
            raise CodeError(f"unknown opcode {data[0]:#04x}", no) from None
        lines.append(CodeLine(op, (data[1] << 8) | data[2], data[3], int.from_bytes(data[4:], "big")))

    end = lines[-1]
    if end.op is not Op.END:
        raise CodeError("block must end with an END line", len(lines))
    body = lines[:-1]
    if any(line.op is Op.END for line in body):
        raise CodeError("END may only appear last")
    if end.value != _crc(body):
        raise CodeError("checksum mismatch (typo or truncated code)", len(lines))
    if body and body[-1].op is Op.IF_PHASE:
        raise CodeError("IF_PHASE must be followed by a line", len(body))
    return body
