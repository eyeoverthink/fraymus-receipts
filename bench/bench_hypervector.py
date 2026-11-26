"""Is the phi-harmonic hypervector actually a useful signature?

Three properties are checked, because "identity fingerprint" is only meaningful
if all three hold:

1. **Balance** - roughly half the 16,384 bits set, or the code wastes capacity.
2. **Separation** - unrelated files sit near 50% similarity (chance).
3. **Locality** - a small edit produces a small change, which is the one thing a
   SHA-256 hash cannot do and the only reason to carry a hypervector alongside
   the hash at all.

Run: python bench/bench_hypervector.py [--json artifacts/hypervector.json]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fraymus import hypervector  # noqa: E402


def random_blob(rng: random.Random, size: int) -> bytes:
    return bytes(rng.randrange(256) for _ in range(size))


def run() -> dict:
    rng = random.Random(17)
    blobs = [random_blob(rng, 8192) for _ in range(40)]
    vectors = [hypervector.encode(b) for b in blobs]

    density = [
        int.from_bytes(v, "little").bit_count() / hypervector.DIMENSIONS for v in vectors
    ]

    cross = [
        hypervector.similarity(vectors[i], vectors[j])
        for i in range(len(vectors))
        for j in range(i + 1, len(vectors))
    ]

    def replace_tail(b: bytes, fraction: float) -> bytes:
        k = int(len(b) * fraction)
        return b[: len(b) - k] + random_blob(rng, k)

    edits: dict[str, list[float]] = {}
    for label, mutate in (
        ("one_byte", lambda b: b[:1000] + bytes([b[1000] ^ 0xFF]) + b[1001:]),
        ("one_percent", lambda b: replace_tail(b, 0.01)),
        ("ten_percent", lambda b: replace_tail(b, 0.10)),
        ("half", lambda b: replace_tail(b, 0.50)),
        # Length-changing edit: every segment boundary moves, so the signature
        # is expected to decorrelate completely. A real limitation, measured.
        ("insert_one_byte", lambda b: b[:1000] + b"\x00" + b[1000:]),
    ):
        sims = []
        for blob, vector in zip(blobs, vectors):
            sims.append(hypervector.similarity(vector, hypervector.encode(mutate(blob))))
        edits[label] = sims

    return {
        "dimensions": hypervector.DIMENSIONS,
        "bit_density_mean": sum(density) / len(density),
        "bit_density_min": min(density),
        "bit_density_max": max(density),
        "unrelated_similarity_mean": sum(cross) / len(cross),
        "unrelated_similarity_max": max(cross),
        "edit_similarity": {k: sum(v) / len(v) for k, v in edits.items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default="artifacts/hypervector.json")
    args = parser.parse_args()

    r = run()
    print(f"dimensions              {r['dimensions']}")
    print(f"bit density             {r['bit_density_mean']:.4f}  (want ~0.5)")
    print(f"unrelated files         {r['unrelated_similarity_mean']:.4f} mean, {r['unrelated_similarity_max']:.4f} max  (want ~0.5)")
    print("similarity after an edit (want: monotonically falling toward 0.5)")
    for label, value in r["edit_similarity"].items():
        print(f"  {label:<14} {value:.4f}")

    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=2))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
