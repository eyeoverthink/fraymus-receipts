import hashlib
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fraymus import babel, hypervector, wasm  # noqa: E402

SAMPLES = {
    "empty.bin": b"",
    "text.md": b"# hello\nfraymus\n",
    "binary.png": bytes(range(256)) * 40,
    "random.dat": bytes(random.Random(4).randrange(256) for _ in range(50_000)),
    "utf8.txt": "phi = 1.618033988749895 \u2014 \u03c6".encode("utf-8"),
}


@pytest.mark.parametrize("name,data", SAMPLES.items())
def test_roundtrip_is_byte_exact(name, data):
    module = babel.encode(data, name)
    recovered, manifest = babel.decode(module)
    assert recovered == data
    assert manifest.sha256 == hashlib.sha256(data).hexdigest()
    assert manifest.size == len(data)


@pytest.mark.parametrize("name,data", SAMPLES.items())
def test_module_loads_in_a_real_runtime(name, data):
    wasmtime = pytest.importorskip("wasmtime")
    module = babel.encode(data, name)
    wasmtime.Module(wasmtime.Engine(), module)


def test_section_is_named_for_the_extension():
    module = babel.encode(b"x", "notes.md")
    section = wasm.find_custom_section(module, babel.SECTION_PREFIX)
    assert section is not None and section.name == "fraymus.md"


def test_unknown_extension_falls_back_to_bin():
    module = babel.encode(b"x", "LICENSE")
    section = wasm.find_custom_section(module, babel.SECTION_PREFIX)
    assert section.name == "fraymus.bin"


def test_tampered_payload_is_rejected():
    module = bytearray(babel.encode(b"the original bytes", "a.txt"))
    module[-1] ^= 0xFF
    with pytest.raises(ValueError, match="hash mismatch"):
        babel.decode(bytes(module))


def test_lineage_accumulates_and_payload_survives():
    module = babel.encode(b"payload", "a.txt", agent="hermes")
    module = babel.append_lineage(module, "claudette", "verify")
    module = babel.append_lineage(module, "vps", "relay")
    recovered, manifest = babel.decode(module)
    assert recovered == b"payload"
    assert [e["agent"] for e in manifest.lineage] == ["hermes", "claudette", "vps"]


def test_can_attach_to_an_existing_module():
    host = wasm.empty_module(wasm.custom_section("name", b"\x00"))
    module = babel.encode(b"carried", "a.txt", host_module=host)
    assert babel.decode(module)[0] == b"carried"
    names = [s.name for s in wasm.parse_sections(module)]
    assert names == ["name", "fraymus.txt"]


def test_re_encoding_an_artifact_replaces_the_payload():
    first = babel.encode(b"first", "a.txt")
    second = babel.encode(b"second", "b.txt", host_module=first)
    assert babel.decode(second)[0] == b"second"
    names = [s.name for s in wasm.parse_sections(second)]
    assert names == ["fraymus.txt"]


def test_re_encoding_preserves_unrelated_host_sections():
    host = babel.encode(b"first", "a.txt", host_module=wasm.empty_module(wasm.custom_section("name", b"\x00")))
    second = babel.encode(b"second", "b.txt", host_module=host)
    names = [s.name for s in wasm.parse_sections(second)]
    assert names == ["name", "fraymus.txt"]


def test_forged_payload_length_is_rejected_without_allocating():
    module = bytearray(babel.encode(b"tiny", "a.txt"))
    index = module.rindex(b"\x04\x00\x00\x00\x00\x00\x00\x00")  # the payload length field
    module[index : index + 8] = (2**40).to_bytes(8, "little")
    with pytest.raises(ValueError, match="payload length"):
        babel.read(bytes(module))


def test_module_without_a_fraymus_section_is_an_error():
    with pytest.raises(ValueError, match="no fraymus"):
        babel.read(wasm.empty_module())


def test_non_wasm_input_is_an_error():
    with pytest.raises(ValueError, match="bad magic"):
        babel.read(b"not a wasm file at all")


def test_hypervector_shape():
    vector = hypervector.encode(b"anything")
    assert len(vector) == hypervector.BYTES == 2048
    assert hypervector.DIMENSIONS == 16384


def test_hypervector_is_deterministic():
    assert hypervector.encode(b"abc") == hypervector.encode(b"abc")
    assert hypervector.encode(b"abc") != hypervector.encode(b"abd")


def test_uleb128_roundtrip():
    for value in (0, 1, 127, 128, 300, 2**21, 2**31 - 1):
        assert wasm.read_uleb128(wasm.uleb128(value), 0)[0] == value


def test_oversized_declared_lengths_are_rejected_before_allocation():
    """A forged length must fail against a fixed ceiling, not just the bytes present.

    Bounding only against `len(payload) - pos` still lets a hostile module ask
    for as much memory as it can be bothered to actually send.
    """
    section = babel.encode_section(babel.build_manifest(b"x", "x.bin"), b"x")
    for field, limit in (("manifest", babel.MAX_MANIFEST_BYTES), ("payload", babel.MAX_PAYLOAD_BYTES)):
        forged = bytearray(section)
        offset = 6 if field == "manifest" else len(section) - 8 - 1
        width = 4 if field == "manifest" else 8
        forged[offset : offset + width] = (limit + 1).to_bytes(width, "little")
        with pytest.raises(ValueError, match="limit"):
            babel.decode_section(bytes(forged))


def test_a_section_larger_than_the_module_ceiling_is_rejected():
    with pytest.raises(ValueError, match="limit"):
        babel.decode_section(b"\0" * (babel.MAX_MODULE_BYTES + 1))


def test_a_hypervector_longer_than_the_fixed_width_is_rejected():
    section = bytearray(babel.encode_section(babel.build_manifest(b"x", "x.bin"), b"x"))
    index = section.index(hypervector.BYTES.to_bytes(4, "little"), 6)
    section[index : index + 4] = (hypervector.BYTES + 1).to_bytes(4, "little")
    with pytest.raises(ValueError, match="hypervector"):
        babel.decode_section(bytes(section))


def test_a_custom_section_name_longer_than_its_body_is_rejected():
    module = bytearray(wasm.empty_module(wasm.custom_section("fraymus.test", b"body")))
    index = module.index(b"\x0cfraymus.test")
    module[index] = 0x7F
    with pytest.raises(ValueError, match="name length"):
        wasm.parse_sections(bytes(module))


def test_inspect_reports_a_real_sha256_of_the_stored_hypervector(tmp_path, capsys):
    import json

    from fraymus import cli

    source = tmp_path / "note.txt"
    source.write_bytes(b"receipts over testimony")
    module = tmp_path / "note.wasm"
    assert cli.main(["encode", str(source), "-o", str(module)]) == 0
    capsys.readouterr()

    assert cli.main(["inspect", str(module)]) == 0
    info = json.loads(capsys.readouterr().out)
    vector = babel.read(module.read_bytes()).hypervector
    assert info["hypervector_sha256"] == hashlib.sha256(vector).hexdigest()
    assert len(info["hypervector_sha256"]) == 64
    assert info["hypervector_prefix"] == vector[:8].hex()
