"""Does resonance-addressed memory really "degrade gracefully"?

The testimony claims that with 80% of stored data corrupted, RIP still retrieves
coherently. This measures recall accuracy as corruption rises, against a hash
table baseline.

Both stores take the same damage at every level, and the two failure modes are
reported separately: a corrupted *store* queried with intact keys, and an intact
store queried with damaged keys. Damaging only one of the two - or only the
queries - measures something other than what the claim is about.

Run: python bench/bench_rip.py [--json artifacts/rip.json]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fraymus.rip import HashMemory, ResonanceMemory  # noqa: E402

CORRUPTION_LEVELS = (0.0, 0.2, 0.4, 0.6, 0.8, 0.9)
MODES = ("zero", "flip")
N_RECORDS = 200


def make_corpus(n: int, seed: int = 5) -> list[tuple[bytes, str]]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        body = bytes(rng.randrange(256) for _ in range(512))
        out.append((body, f"record-{i:03d}"))
    return out


def run() -> dict:
    corpus = make_corpus(N_RECORDS)
    results: dict = {"records": N_RECORDS, "modes": {}}

    for mode in MODES:
        rows = []
        for level in CORRUPTION_LEVELS:
            rng = random.Random(99)
            resonance = ResonanceMemory()
            hashed = HashMemory()
            for key, value in corpus:
                resonance.store(key, value)
                hashed.store(key, value)
            resonance.corrupt(level, rng, mode=mode)
            hashed.corrupt(level, rng, mode=mode)

            # Store damaged at `level`, queried with the original intact keys.
            resonance_store = 0
            hash_store = 0
            # Store intact, queried with keys that arrived 5% zeroed.
            resonance_query = 0
            hash_query = 0
            intact_resonance = ResonanceMemory()
            intact_hash = HashMemory()
            for key, value in corpus:
                intact_resonance.store(key, value)
                intact_hash.store(key, value)

            for key, value in corpus:
                resonance_store += resonance.recall(key)[0] == value
                hash_store += hashed.recall(key)[0] == value

                damaged = bytearray(key)
                for index in rng.sample(range(len(damaged)), len(damaged) // 20):
                    damaged[index] = 0
                damaged = bytes(damaged)

                resonance_query += intact_resonance.recall(damaged)[0] == value
                hash_query += intact_hash.recall(damaged)[0] == value

            rows.append(
                {
                    "corruption": level,
                    "resonance_store_corrupted": resonance_store / N_RECORDS,
                    "hash_store_corrupted": hash_store / N_RECORDS,
                    "resonance_damaged_query": resonance_query / N_RECORDS,
                    "hash_damaged_query": hash_query / N_RECORDS,
                }
            )
        results["modes"][mode] = rows
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default="artifacts/rip.json")
    args = parser.parse_args()

    results = run()
    for mode, rows in results["modes"].items():
        print(f"corruption mode: {mode}")
        print(f"{'store corrupted':>16}{'RIP':>10}{'hash':>10}{'RIP dmg q':>14}{'hash dmg q':>14}")
        for row in rows:
            print(
                f"{row['corruption']:>15.0%}"
                f"{row['resonance_store_corrupted']:>10.0%}"
                f"{row['hash_store_corrupted']:>10.0%}"
                f"{row['resonance_damaged_query']:>14.0%}"
                f"{row['hash_damaged_query']:>14.0%}"
            )
        print()

    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
