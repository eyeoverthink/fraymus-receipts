"""E(t) as a live trust metric for a five-agent mesh.

Simulates the Fraymus mesh over 60 ticks. Agents endorse each other when they
see receipts; one agent (VPS) goes silent at tick 20 and comes back at tick 45.
The question the simulation answers: does E(t) with a 0.962 threshold produce
sensible quarantine behaviour, or does it flap?

Run: python bench/sim_belonging.py [--json artifacts/belonging.json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fraymus.belonging import THRESHOLD, Signal, classify, score, staleness_penalty  # noqa: E402

AGENTS = ["robby", "claudette", "vps", "mac", "hermes"]
COACH_WEIGHT = {"vaughn": 1.0, "claudette": 0.6, "robby": 0.4, "vps": 0.4, "mac": 0.4, "hermes": 0.4}
DISTANCE = {"vaughn": 1.0, "claudette": 2.0, "robby": 3.0, "vps": 3.0, "mac": 3.0, "hermes": 3.0}

SILENT_FROM, SILENT_UNTIL = 20, 45


def signals_for(agent: str, tick: int) -> list[Signal]:
    silent = agent == "vps" and SILENT_FROM <= tick < SILENT_UNTIL
    if silent:
        return []
    out = []
    for source in ["vaughn", *AGENTS]:
        if source == agent:
            continue
        intensity = 0.05 if source == "vaughn" else 0.02
        out.append(Signal(source, COACH_WEIGHT[source], intensity, DISTANCE[source]))
    return out


def run() -> dict:
    history: dict[str, list[dict]] = {a: [] for a in AGENTS}
    last_seen = {a: 0 for a in AGENTS}
    for tick in range(60):
        for agent in AGENTS:
            signals = signals_for(agent, tick)
            if signals:
                last_seen[agent] = tick
            penalty = staleness_penalty(tick - last_seen[agent])
            value = score(signals, isolation_penalty=penalty)
            history[agent].append({"tick": tick, "E": value, "state": classify(value)})
    return {"threshold": THRESHOLD, "history": history}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default="artifacts/belonging.json")
    args = parser.parse_args()

    results = run()
    vps = results["history"]["vps"]
    quarantined = [row["tick"] for row in vps if row["state"] == "quarantined"]
    print(f"threshold E(t) >= {THRESHOLD}")
    print(f"steady-state E(t) for a connected agent: {results['history']['hermes'][0]['E']:.4f}")
    print(f"vps silent from tick {SILENT_FROM} to {SILENT_UNTIL}")
    if quarantined:
        print(f"vps quarantined on ticks {quarantined[0]}-{quarantined[-1]} ({len(quarantined)} ticks)")
        print(f"  detection lag: {quarantined[0] - SILENT_FROM} ticks after going silent")
        print(f"  recovery lag:  {quarantined[-1] + 1 - SILENT_UNTIL} ticks after coming back")
    else:
        print("vps never quarantined - the threshold never fired")
    print()
    print(f"{'tick':>5}{'vps E(t)':>12}  state")
    for row in vps[::5]:
        print(f"{row['tick']:>5}{row['E']:>12.4f}  {row['state']}")

    out = Path(args.json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
