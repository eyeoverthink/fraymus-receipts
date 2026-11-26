"""``fraymus`` command line: encode, decode, inspect, verify, bench."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import babel, hypervector


def _cmd_encode(args: argparse.Namespace) -> int:
    source = Path(args.input)
    data = source.read_bytes()
    host = Path(args.host).read_bytes() if args.host else None
    module = babel.encode(
        data,
        source.name,
        copyright_notice=args.copyright,
        agent=args.agent,
        host_module=host,
    )
    out = Path(args.output) if args.output else source.with_suffix(source.suffix + ".wasm")
    out.write_bytes(module)
    overhead = len(module) - len(data)
    print(f"encoded {source} -> {out}")
    print(f"  original {len(data)} bytes, module {len(module)} bytes (+{overhead} envelope)")
    print(f"  section  fraymus.{babel._extension(source.name)}")
    return 0


def _safe_output_name(filename: str) -> str:
    """The manifest is attacker-controlled: keep only a plain basename."""
    name = Path(filename.replace("\\", "/")).name
    if not name or name in {".", ".."}:
        return "decoded.bin"
    return name


def _cmd_decode(args: argparse.Namespace) -> int:
    module = Path(args.input).read_bytes()
    data, manifest = babel.decode(module)
    out = Path(args.output) if args.output else Path(_safe_output_name(manifest.filename))
    if out.exists() and not args.force:
        print(f"refusing to overwrite {out}; pass --output or --force", file=sys.stderr)
        return 1
    out.write_bytes(data)
    print(f"decoded {args.input} -> {out}")
    print(f"  sha256 verified: {manifest.sha256}")
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    module = Path(args.input).read_bytes()
    artifact = babel.read(module)
    info = artifact.manifest.as_dict()
    # The digest is of the vector stored in the section, not a recomputed one:
    # inspect reports what the artifact carries. `verify` is what recomputes.
    info["hypervector_sha256"] = hashlib.sha256(artifact.hypervector).hexdigest()
    info["hypervector_prefix"] = artifact.hypervector[:8].hex()
    print(json.dumps(info, indent=2))
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    module = Path(args.input).read_bytes()
    try:
        _, manifest = babel.decode(module)
    except ValueError as exc:
        print(f"FAIL {args.input}: {exc}", file=sys.stderr)
        return 1
    runtime = "not checked"
    try:
        import wasmtime

        wasmtime.Module(wasmtime.Engine(), module)
        runtime = "wasmtime: loads"
    except ImportError:
        runtime = "wasmtime not installed"
    print(f"OK {args.input}")
    print(f"  sha256 {manifest.sha256}")
    print("  hypervector matches payload")
    print(f"  {runtime}")
    return 0


def _cmd_similarity(args: argparse.Namespace) -> int:
    a = hypervector.encode(Path(args.a).read_bytes())
    b = hypervector.encode(Path(args.b).read_bytes())
    print(f"hamming    {hypervector.hamming(a, b)} / {hypervector.DIMENSIONS} bits")
    print(f"similarity {hypervector.similarity(a, b):.4f}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fraymus", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("encode", help="wrap any file in a WASM module")
    p.add_argument("input")
    p.add_argument("-o", "--output")
    p.add_argument("--host", help="existing .wasm module to attach the section to")
    p.add_argument("--copyright", default=babel.DEFAULT_COPYRIGHT)
    p.add_argument("--agent", default="babel")
    p.set_defaults(func=_cmd_encode)

    p = sub.add_parser("decode", help="recover the original file, verifying its hash")
    p.add_argument("input")
    p.add_argument("-o", "--output")
    p.add_argument("-f", "--force", action="store_true", help="overwrite an existing output file")
    p.set_defaults(func=_cmd_decode)

    p = sub.add_parser("inspect", help="print the manifest and lineage")
    p.add_argument("input")
    p.set_defaults(func=_cmd_inspect)

    p = sub.add_parser("verify", help="check hash, hypervector, and runtime loadability")
    p.add_argument("input")
    p.set_defaults(func=_cmd_verify)

    p = sub.add_parser("similarity", help="hypervector distance between two files")
    p.add_argument("a")
    p.add_argument("b")
    p.set_defaults(func=_cmd_similarity)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
