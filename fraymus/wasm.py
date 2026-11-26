"""Minimal WebAssembly binary reader/writer.

Only what the Babel Transmuter needs: emit a valid empty module carrying custom
sections, and walk an existing module's section list. No dependency on a WASM
toolchain - the encoder is ~60 lines because the binary format's preamble and
custom-section framing are genuinely that small.
"""

from __future__ import annotations

from dataclasses import dataclass

WASM_MAGIC = b"\x00asm"
WASM_VERSION = b"\x01\x00\x00\x00"
CUSTOM_SECTION_ID = 0


def uleb128(value: int) -> bytes:
    if value < 0:
        raise ValueError("uleb128 is unsigned")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def read_uleb128(data: bytes, pos: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("truncated LEB128")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise ValueError("LEB128 too long")


def custom_section(name: str, payload: bytes) -> bytes:
    name_bytes = name.encode("utf-8")
    body = uleb128(len(name_bytes)) + name_bytes + payload
    return bytes([CUSTOM_SECTION_ID]) + uleb128(len(body)) + body


def empty_module(sections: bytes = b"") -> bytes:
    return WASM_MAGIC + WASM_VERSION + sections


@dataclass(frozen=True)
class Section:
    section_id: int
    name: str | None
    payload: bytes
    offset: int


def parse_sections(module: bytes) -> list[Section]:
    if not module.startswith(WASM_MAGIC):
        raise ValueError("not a WASM binary: bad magic")
    if module[4:8] != WASM_VERSION:
        raise ValueError(f"unsupported WASM version {module[4:8]!r}")
    pos = 8
    out: list[Section] = []
    while pos < len(module):
        section_id = module[pos]
        size, pos = read_uleb128(module, pos + 1)
        body = module[pos : pos + size]
        if len(body) != size:
            raise ValueError("truncated section")
        name = None
        payload = body
        if section_id == CUSTOM_SECTION_ID:
            name_len, name_pos = read_uleb128(body, 0)
            if name_len > len(body) - name_pos:
                raise ValueError(f"custom section name length {name_len} exceeds the section body")
            name = body[name_pos : name_pos + name_len].decode("utf-8")
            payload = body[name_pos + name_len :]
        out.append(Section(section_id, name, payload, pos))
        pos += size
    return out


def find_custom_section(module: bytes, prefix: str) -> Section | None:
    for section in parse_sections(module):
        if section.section_id == CUSTOM_SECTION_ID and section.name and section.name.startswith(prefix):
            return section
    return None


def inject_custom_section(module: bytes, name: str, payload: bytes) -> bytes:
    """Append a custom section to an existing module, keeping it valid.

    Custom sections may appear between any two known sections, so appending at
    the end is always legal.
    """
    parse_sections(module)  # validate framing before touching it
    return module + custom_section(name, payload)
