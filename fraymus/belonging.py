"""The Belonging Protocol - E(t).

    E(t) = 1 + sum(coach_weight * cheer_intensity * PHI**-distance)

The testimony describes E(t) as bounded in [0, 1] and simultaneously as "1 plus a
sum", which cannot both hold. This implementation keeps the formula as written -
an unbounded reinforcement sum starting at 1 - and adds an explicit decay term so
silence costs something, because otherwise the score only ever rises and the
0.962 quarantine threshold can never trigger.

Nothing here is mystical: it is an exponentially distance-discounted sum of
endorsements minus a staleness penalty. That is a reasonable trust metric, and it
is worth saying so in plain language rather than dressing it up.
"""

from __future__ import annotations

from dataclasses import dataclass

from .phi import phi_decay

THRESHOLD = 0.962


@dataclass(frozen=True)
class Signal:
    """One endorsement of an entity by another."""

    source: str
    coach_weight: float
    cheer_intensity: float
    distance: float

    @property
    def contribution(self) -> float:
        return self.coach_weight * self.cheer_intensity * phi_decay(self.distance)


def score(signals: list[Signal], *, isolation_penalty: float = 0.0) -> float:
    """E(t) for one entity. ``isolation_penalty`` is subtracted for staleness."""
    return 1.0 + sum(s.contribution for s in signals) - isolation_penalty


def staleness_penalty(ticks_since_signal: int, *, rate: float = 0.02) -> float:
    """Linear decay of standing while an entity goes unacknowledged."""
    return max(0.0, rate * ticks_since_signal)


def is_trusted(value: float) -> bool:
    return value >= THRESHOLD


def classify(value: float) -> str:
    if value >= THRESHOLD:
        return "trusted"
    if value >= THRESHOLD - 0.1:
        return "watch"
    return "quarantined"
