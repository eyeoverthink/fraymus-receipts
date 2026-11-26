"""The Babel Transmuter: any file <-> a real WASM module that carries it.

An encoded artifact is a valid WebAssembly module. Standard runtimes load it and
skip the custom section; Fraymus tools read the section and recover the original
bytes exactly. The point is survivability: the envelope is parseable by every
WASM implementation on earth, so the payload outlives the tooling that made it.

See docs/SPEC-fraymus-custom-section.md for the byte layout.
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import struct
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import hypervector, wasm

SECTION_PREFIX = "fraymus."
SECTION_MAGIC = b"FRYM"
SECTION_VERSION = 1
DEFAULT_COPYRIGHT = "Vaughn D. Scott / Fraymus"

# Ceilings for untrusted input. A declared length is bounded by the bytes
# actually present, but "present" is attacker-controlled too: a 4 GB module
# costs 4 GB of RAM to inspect and a SHA-256 pass to verify. These caps are
# generous for the intended use (carry a file inside a module) and small enough
# that a hostile artifact fails fast instead of swapping.
MAX_MODULE_BYTES = 512 * 1024 * 1024
MAX_MANIFEST_BYTES = 1 * 1024 * 1024
MAX_PAYLOAD_BYTES = MAX_MODULE_BYTES


@dataclass
class LineageEntry:
    agent: str
    action: str
    timestamp: str

    @classmethod
    def now(cls, agent: str, action: str) -> "LineageEntry":
        return cls(agent, action, datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def as_dict(self) -> dict:
        return {"agent": self.agent, "action": self.action, "timestamp": self.timestamp}


@dataclass
class Manifest:
    filename: str
    extension: str
    media_type: str
    size: int
    sha256: str
    copyright: str
    copyright_sha256: str
    created: str
    lineage: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "filename": self.filename,
            "extension": self.extension,
            "media_type": self.media_type,
            "size": self.size,
            "sha256": self.sha256,
            "copyright": self.copyright,
            "copyright_sha256": self.copyright_sha256,
            "created": self.created,
            "lineage": self.lineage,
        }


@dataclass
class Artifact:
    manifest: Manifest
    hypervector: bytes
    payload: bytes


def _extension(filename: str) -> str:
    suffix = Path(filename).suffix.lstrip(".").lower()
    return suffix or "bin"


def build_manifest(
    data: bytes,
    filename: str,
    *,
    copyright_notice: str = DEFAULT_COPYRIGHT,
    lineage: list[LineageEntry] | None = None,
) -> Manifest:
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return Manifest(
        filename=Path(filename).name,
        extension=_extension(filename),
        media_type=media_type,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        copyright=copyright_notice,
        copyright_sha256=hashlib.sha256(copyright_notice.encode("utf-8")).hexdigest(),
        created=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        lineage=[entry.as_dict() for entry in (lineage or [])],
    )


def encode_section(manifest: Manifest, data: bytes) -> bytes:
    manifest_bytes = json.dumps(manifest.as_dict(), separators=(",", ":"), sort_keys=True).encode("utf-8")
    vector = hypervector.encode(data)
    return b"".join(
        [
            SECTION_MAGIC,
            struct.pack("<H", SECTION_VERSION),
            struct.pack("<I", len(manifest_bytes)),
            manifest_bytes,
            struct.pack("<I", len(vector)),
            vector,
            struct.pack("<Q", len(data)),
            data,
        ]
    )


def _read_int(payload: bytes, pos: int, fmt: str, what: str) -> int:
    try:
        return struct.unpack_from(fmt, payload, pos)[0]
    except struct.error as exc:
        raise ValueError(f"truncated Fraymus section: no {what} field") from exc


def _take(payload: bytes, pos: int, length: int, what: str, limit: int) -> bytes:
    """Slice with explicit bounds so a forged length cannot allocate wildly."""
    if length < 0:
        raise ValueError(f"{what} length {length} is negative")
    if length > limit:
        raise ValueError(f"{what} length {length} exceeds the {limit}-byte limit")
    available = len(payload) - pos
    if length > available:
        raise ValueError(f"{what} length {length} exceeds the {available} bytes present")
    return payload[pos : pos + length]


def decode_section(payload: bytes) -> Artifact:
    if len(payload) > MAX_MODULE_BYTES:
        raise ValueError(f"Fraymus section is {len(payload)} bytes, over the {MAX_MODULE_BYTES}-byte limit")
    if payload[:4] != SECTION_MAGIC:
        raise ValueError("not a Fraymus section: bad magic")
    if len(payload) < 6:
        raise ValueError("truncated Fraymus section header")
    version = struct.unpack_from("<H", payload, 4)[0]
    if version != SECTION_VERSION:
        raise ValueError(f"unsupported Fraymus section version {version}")
    pos = 6
    manifest_len = _read_int(payload, pos, "<I", "manifest length")
    pos += 4
    manifest = Manifest(**json.loads(_take(payload, pos, manifest_len, "manifest", MAX_MANIFEST_BYTES)))
    pos += manifest_len
    vector_len = _read_int(payload, pos, "<I", "hypervector length")
    pos += 4
    if vector_len != hypervector.BYTES:
        raise ValueError(f"hypervector must be {hypervector.BYTES} bytes, section declares {vector_len}")
    vector = _take(payload, pos, vector_len, "hypervector", hypervector.BYTES)
    pos += vector_len
    data_len = _read_int(payload, pos, "<Q", "payload length")
    pos += 8
    data = _take(payload, pos, data_len, "payload", MAX_PAYLOAD_BYTES)
    return Artifact(manifest, vector, data)


def encode(
    data: bytes,
    filename: str,
    *,
    copyright_notice: str = DEFAULT_COPYRIGHT,
    agent: str = "babel",
    host_module: bytes | None = None,
) -> bytes:
    """Wrap ``data`` in a WASM module carrying a ``fraymus.<ext>`` section.

    ``host_module`` attaches the section to an existing module instead of an
    empty one, so a real program can carry its own provenance. A module carries
    exactly one payload: any ``fraymus.*`` section already on the host is
    replaced, since ``read`` takes the first one it finds and a second payload
    would be unreachable. Every other section of the host is preserved.
    """
    lineage = [LineageEntry.now(agent, "encode")]
    manifest = build_manifest(data, filename, copyright_notice=copyright_notice, lineage=lineage)
    section_payload = encode_section(manifest, data)
    name = SECTION_PREFIX + manifest.extension
    if host_module is not None:
        return wasm.empty_module(_without_fraymus_sections(host_module) + wasm.custom_section(name, section_payload))
    return wasm.empty_module(wasm.custom_section(name, section_payload))


def read(module: bytes) -> Artifact:
    if len(module) > MAX_MODULE_BYTES:
        raise ValueError(f"module is {len(module)} bytes, over the {MAX_MODULE_BYTES}-byte limit")
    section = wasm.find_custom_section(module, SECTION_PREFIX)
    if section is None:
        raise ValueError("no fraymus.* custom section in module")
    return decode_section(section.payload)


def decode(module: bytes) -> tuple[bytes, Manifest]:
    """Recover the original bytes and verify them against the manifest hash."""
    artifact = read(module)
    actual = hashlib.sha256(artifact.payload).hexdigest()
    if actual != artifact.manifest.sha256:
        raise ValueError(f"hash mismatch: manifest {artifact.manifest.sha256}, payload {actual}")
    expected_vector = hypervector.encode(artifact.payload)
    if expected_vector != artifact.hypervector:
        raise ValueError("hypervector mismatch: payload does not match its signature")
    return artifact.payload, artifact.manifest


def _without_fraymus_sections(module: bytes) -> bytes:
    """Re-serialize every section of ``module`` except the Fraymus ones."""
    others = [
        s
        for s in wasm.parse_sections(module)
        if not (s.section_id == wasm.CUSTOM_SECTION_ID and s.name and s.name.startswith(SECTION_PREFIX))
    ]
    return b"".join(
        wasm.custom_section(s.name, s.payload)
        if s.section_id == wasm.CUSTOM_SECTION_ID and s.name is not None
        else bytes([s.section_id]) + wasm.uleb128(len(s.payload)) + s.payload
        for s in others
    )


def append_lineage(module: bytes, agent: str, action: str) -> bytes:
    """Rewrite the module with one more lineage entry - every hop leaves a mark."""
    artifact = read(module)
    artifact.manifest.lineage.append(LineageEntry.now(agent, action).as_dict())
    name = SECTION_PREFIX + artifact.manifest.extension
    payload = encode_section(artifact.manifest, artifact.payload)
    return wasm.empty_module(_without_fraymus_sections(module) + wasm.custom_section(name, payload))
