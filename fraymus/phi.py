"""Phi-harmonic primitives shared across Fraymus components."""

from __future__ import annotations

import math

PHI = 1.618033988749895
INV_PHI = 1.0 / PHI

RESONANCE_FREQUENCIES_HZ = (
    369.0,
    432.0,
    528.0,
    639.0,
    741.0,
    852.0,
    963.0,
    1033.0,
    1618.0,
    6603.0,
    27971.0,
)


def xi(v: float) -> float:
    """Phi-harmonic dissonance of a scalar.

    ``xi(v) = |v*PHI - round(v*PHI)|`` in ``[0, 0.5]``. Zero means the value
    lands on an integer multiple of ``1/PHI``; ``0.5`` is maximally off-lattice.

    Note that this is neither scale nor translation invariant: ``xi(v)`` and
    ``xi(k*v)`` are unrelated. Callers that need a geometric quantity must
    normalize their inputs first.
    """
    p = v * PHI
    return abs(p - round(p))


def resonance(v: float) -> float:
    """``1 - 2*xi(v)``, mapped to ``[0, 1]`` where 1 is perfect resonance."""
    return 1.0 - 2.0 * xi(v)


def phi_decay(distance: float) -> float:
    """``PHI ** -distance`` - the relational falloff used by the E(t) protocol."""
    return math.pow(PHI, -distance)
