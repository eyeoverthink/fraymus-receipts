"""Measure Phi-Scott against RDP and Visvalingam-Whyatt at equal point budgets.

The testimony claims Phi-Scott is "37% more accurate" than Ramer-Douglas-Peucker.
This script tries to reproduce that. It reports whatever it finds.

Run: python bench/bench_contour.py [--json artifacts/contour.json]
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fraymus.contour import (  # noqa: E402
    max_error,
    mean_error,
    phi_scott_indices,
    rdp_indices,
    take,
    visvalingam_indices,
)

Point = tuple[float, float]


def circle(n: int) -> list[Point]:
    return [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n)]


def rose(n: int, petals: int = 5) -> list[Point]:
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        r = math.cos(petals * t)
        pts.append((r * math.cos(t), r * math.sin(t)))
    return pts


def noisy_coastline(n: int, seed: int = 7) -> list[Point]:
    """Fractional Brownian-ish walk: the case simplification actually exists for."""
    rng = random.Random(seed)
    pts: list[Point] = [(0.0, 0.0)]
    for i in range(1, n):
        x = i / n
        y = pts[-1][1] + rng.gauss(0, 0.02) + 0.1 * math.sin(6 * math.pi * x)
        pts.append((x, y))
    return pts


def clean_and_noisy(n: int, sigma: float, seed: int) -> tuple[list[Point], list[Point]]:
    """A smooth ground-truth curve and a sampled version of it with sensor noise."""
    rng = random.Random(seed)
    clean: list[Point] = []
    noisy: list[Point] = []
    for i in range(n):
        t = 4 * math.pi * i / n
        x = t / 10
        y = math.sin(t) * math.exp(-t / 20)
        clean.append((x, y))
        noisy.append((x + rng.gauss(0, sigma), y + rng.gauss(0, sigma)))
    return clean, noisy


def spiral(n: int) -> list[Point]:
    pts = []
    for i in range(n):
        t = 6 * math.pi * i / n
        r = 0.05 * t
        pts.append((r * math.cos(t), r * math.sin(t)))
    return pts


def signature(n: int, seed: int = 3) -> list[Point]:
    """Handwriting-like contour: smooth strokes plus sensor jitter."""
    rng = random.Random(seed)
    pts = []
    for i in range(n):
        t = 4 * math.pi * i / n
        x = t / 10 + 0.02 * rng.gauss(0, 1)
        y = math.sin(t) * math.exp(-t / 20) + 0.02 * rng.gauss(0, 1)
        pts.append((x, y))
    return pts


SHAPES = {
    "circle": circle(600),
    "rose5": rose(600),
    "spiral": spiral(600),
    "coastline": noisy_coastline(600),
    "signature": signature(600),
}

ALGORITHMS = {
    "rdp": rdp_indices,
    "visvalingam": visvalingam_indices,
    "phi_scott": phi_scott_indices,
    "phi_scott_pure": lambda p, k: phi_scott_indices(p, k, blend=1.0),
}

BUDGETS = (10, 20, 40, 80)


def run() -> dict:
    results: dict = {"budgets": list(BUDGETS), "shapes": {}}
    for shape_name, points in SHAPES.items():
        shape_result: dict = {}
        for algo_name, algo in ALGORITHMS.items():
            per_budget = []
            for budget in BUDGETS:
                simplified = take(points, algo(points, budget))
                per_budget.append(
                    {
                        "budget": budget,
                        "kept": len(simplified),
                        "max_error": max_error(points, simplified),
                        "mean_error": mean_error(points, simplified),
                    }
                )
            shape_result[algo_name] = per_budget
        results["shapes"][shape_name] = shape_result

    # Phi-Scott vs RDP, as a percentage change in mean error (negative = better).
    deltas = {"phi_scott": [], "phi_scott_pure": [], "visvalingam": []}
    for shape_name, shape_result in results["shapes"].items():
        for algo in deltas:
            for base, other in zip(shape_result["rdp"], shape_result[algo]):
                if base["mean_error"] > 0:
                    deltas[algo].append(100.0 * (other["mean_error"] - base["mean_error"]) / base["mean_error"])
    results["mean_error_change_vs_rdp_pct"] = {
        algo: sum(values) / len(values) for algo, values in deltas.items() if values
    }
    return results


def run_denoising() -> dict:
    """Does resonance-weighted selection actually reject noise?

    Simplify the *noisy* samples, then score the result against the *clean*
    curve. This is the only version of the experiment where "keeps structurally
    significant points, drops noise" is a testable statement - scoring against
    the noisy input rewards reproducing the noise.
    """
    out: dict = {}
    for sigma in (0.01, 0.03, 0.06):
        clean, noisy = clean_and_noisy(400, sigma, seed=11)
        per_sigma: dict = {}
        for algo_name, algo in ALGORITHMS.items():
            errors = []
            for budget in BUDGETS:
                simplified = take(noisy, algo(noisy, budget))
                errors.append({"budget": budget, "mean_error_vs_clean": mean_error(clean, simplified)})
            per_sigma[algo_name] = errors
        out[f"sigma={sigma}"] = per_sigma
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default="artifacts/contour.json")
    args = parser.parse_args()

    results = run()

    header = f"{'shape':<12}{'budget':>7}" + "".join(f"{a:>18}" for a in ALGORITHMS)
    print(header)
    print("-" * len(header))
    for shape_name, shape_result in results["shapes"].items():
        for i, budget in enumerate(BUDGETS):
            row = f"{shape_name:<12}{budget:>7}"
            for algo in ALGORITHMS:
                row += f"{shape_result[algo][i]['mean_error']:>18.6f}"
            print(row)
    print()
    print("mean error vs RDP (negative = more accurate than RDP):")
    for algo, pct in results["mean_error_change_vs_rdp_pct"].items():
        print(f"  {algo:<16} {pct:+.1f}%")

    results["denoising"] = run_denoising()
    print()
    print("error vs the CLEAN curve after simplifying NOISY samples (lower = better):")
    header = f"{'noise':<12}{'budget':>7}" + "".join(f"{a:>18}" for a in ALGORITHMS)
    print(header)
    for sigma_key, per_sigma in results["denoising"].items():
        for i, budget in enumerate(BUDGETS):
            row = f"{sigma_key:<12}{budget:>7}"
            for algo in ALGORITHMS:
                row += f"{per_sigma[algo][i]['mean_error_vs_clean']:>18.6f}"
            print(row)

    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
