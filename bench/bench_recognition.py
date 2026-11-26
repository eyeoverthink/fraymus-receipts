"""Zero-Time Recognition: how fast, and how often right?

Two claims are separable here:

* **Speed** - "under 1 millisecond". Measured as wall-clock percentiles.
* **Discrimination** - does the 11-band phi-resonance descriptor actually tell a
  known signal from a novel one? Measured as false-accept / false-reject rates
  against a nearest-descriptor threshold.

Run: python bench/bench_recognition.py [--json artifacts/recognition.json]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fraymus.phi import RESONANCE_FREQUENCIES_HZ  # noqa: E402
from fraymus.recognition import DEFAULT_SAMPLE_RATE, Recognizer, descriptor, descriptor_fft  # noqa: E402

DURATION = 0.05  # seconds
N_KNOWN = 32
N_TRIALS = 200


def make_signal(rng: np.random.Generator, freqs, noise: float = 0.0) -> np.ndarray:
    t = np.arange(int(DEFAULT_SAMPLE_RATE * DURATION)) / DEFAULT_SAMPLE_RATE
    signal = np.zeros_like(t)
    for f in freqs:
        signal += np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi))
    if noise:
        signal += rng.normal(0, noise, size=t.size)
    return signal


def run() -> dict:
    rng = np.random.default_rng(23)

    known = []
    for i in range(N_KNOWN):
        chosen = rng.choice(RESONANCE_FREQUENCIES_HZ, size=3, replace=False)
        known.append((f"pattern-{i:02d}", chosen, make_signal(rng, chosen)))

    recognizer = Recognizer(threshold=0.98)
    for label, _, signal in known:
        recognizer.learn(signal, label)

    # Latency of a single recognition decision.
    probe = known[0][2]
    fft_times, goertzel_times = [], []
    for _ in range(N_TRIALS):
        t0 = time.perf_counter()
        recognizer.recognize(probe)
        fft_times.append((time.perf_counter() - t0) * 1000.0)
    for _ in range(20):
        t0 = time.perf_counter()
        descriptor(probe)
        goertzel_times.append((time.perf_counter() - t0) * 1000.0)

    # Discrimination: replays of known patterns (with noise) vs genuinely novel input.
    hits = misses = 0
    for label, freqs, _ in known:
        for noise in (0.0, 0.1, 0.5):
            got, _ = recognizer.recognize(make_signal(rng, freqs, noise))
            if got == label:
                hits += 1
            else:
                misses += 1

    false_accepts = 0
    novel_total = 0
    for _ in range(N_KNOWN * 3):
        off_grid = rng.uniform(200, 30_000, size=3)
        got, _ = recognizer.recognize(make_signal(rng, off_grid))
        novel_total += 1
        false_accepts += got is not None

    fft_times.sort()
    return {
        "known_patterns": N_KNOWN,
        "signal_ms": DURATION * 1000,
        "latency_ms": {
            "fft_p50": fft_times[len(fft_times) // 2],
            "fft_p95": fft_times[int(len(fft_times) * 0.95)],
            "fft_max": fft_times[-1],
            "goertzel_mean": sum(goertzel_times) / len(goertzel_times),
        },
        "recall_on_known": hits / (hits + misses),
        "false_accept_rate_on_novel": false_accepts / novel_total,
        "descriptors_agree": float(
            np.dot(descriptor(probe), descriptor_fft(probe))
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default="artifacts/recognition.json")
    args = parser.parse_args()

    r = run()
    print(f"{r['known_patterns']} known patterns, {r['signal_ms']:.0f} ms signals")
    print(f"decision latency  p50 {r['latency_ms']['fft_p50']:.3f} ms   p95 {r['latency_ms']['fft_p95']:.3f} ms   max {r['latency_ms']['fft_max']:.3f} ms")
    print(f"pure Goertzel     {r['latency_ms']['goertzel_mean']:.1f} ms (unvectorized reference)")
    print(f"recall on known   {r['recall_on_known']:.1%}")
    print(f"false accepts     {r['false_accept_rate_on_novel']:.1%} on novel input")
    print(f"descriptor agreement (goertzel vs fft): {r['descriptors_agree']:.4f}")

    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=2))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
