"""Contour simplification: Ramer-Douglas-Peucker, Visvalingam-Whyatt, Phi-Scott.

All three reduce a polyline to ``k`` points so they can be compared at an equal
point budget. That equal-budget comparison is the whole point: an accuracy claim
against RDP is meaningless unless both algorithms are allowed the same number of
vertices.
"""

from __future__ import annotations

import heapq
import math

from .phi import xi

Point = tuple[float, float]


def _perpendicular_distance(p: Point, a: Point, b: Point) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def rdp_indices(points: list[Point], budget: int) -> list[int]:
    """RDP run as a priority queue so it stops at exactly ``budget`` points."""
    n = len(points)
    if budget >= n:
        return list(range(n))
    keep = {0, n - 1}
    heap: list[tuple[float, int, int, int]] = []

    def push(lo: int, hi: int) -> None:
        if hi - lo < 2:
            return
        best_i, best_d = -1, -1.0
        for i in range(lo + 1, hi):
            d = _perpendicular_distance(points[i], points[lo], points[hi])
            if d > best_d:
                best_i, best_d = i, d
        if best_i >= 0:
            heapq.heappush(heap, (-best_d, best_i, lo, hi))

    push(0, n - 1)
    while heap and len(keep) < budget:
        _, i, lo, hi = heapq.heappop(heap)
        keep.add(i)
        push(lo, i)
        push(i, hi)
    return sorted(keep)


def visvalingam_indices(points: list[Point], budget: int) -> list[int]:
    """Drop the vertex with the smallest triangle area until ``budget`` remain."""
    n = len(points)
    if budget >= n:
        return list(range(n))
    alive = list(range(n))
    while len(alive) > budget:
        worst_pos, worst_area = -1, math.inf
        for pos in range(1, len(alive) - 1):
            a, b, c = points[alive[pos - 1]], points[alive[pos]], points[alive[pos + 1]]
            area = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2.0
            if area < worst_area:
                worst_pos, worst_area = pos, area
        del alive[worst_pos]
    return alive


def phi_scott_indices(points: list[Point], budget: int, *, blend: float = 0.5) -> list[int]:
    """Phi-Scott: RDP's geometric error re-weighted by phi-harmonic resonance.

    The testimony defines importance through ``xi(v) = |v*PHI - round(v*PHI)|``
    alone. Taken literally that is scale dependent - multiply every coordinate by
    ten and a different set of points becomes "resonant" - so the pure form is
    kept available via ``blend=1.0`` for measurement, while the default blends
    resonance into the scale-free geometric error:

        importance = perpendicular_distance ** (1 - blend) * resonance ** blend

    where ``resonance = 1 - 2*xi(t)`` and ``t`` is the vertex's position along
    the segment it splits, normalized to ``[0, 1]``. ``xi`` applies PHI itself,
    so ``t`` is handed over unscaled: a vertex sitting at a golden-ratio
    fraction of the segment scores 1, one at the anti-resonant midpoint scores
    0. Normalizing first is what makes the phi term mean anything under scaling.
    """
    n = len(points)
    if budget >= n:
        return list(range(n))
    keep = {0, n - 1}
    heap: list[tuple[float, int, int, int]] = []

    def score(i: int, lo: int, hi: int) -> float:
        d = _perpendicular_distance(points[i], points[lo], points[hi])
        span = max(hi - lo, 1)
        t = (i - lo) / span
        chord = math.hypot(points[hi][0] - points[lo][0], points[hi][1] - points[lo][1])
        resonance = 1.0 - 2.0 * xi(t)
        if blend >= 1.0:
            return resonance * chord
        geometric = max(d, 1e-12)
        return geometric ** (1.0 - blend) * max(resonance, 1e-12) ** blend

    def push(lo: int, hi: int) -> None:
        if hi - lo < 2:
            return
        best_i, best_s = -1, -math.inf
        for i in range(lo + 1, hi):
            s = score(i, lo, hi)
            if s > best_s:
                best_i, best_s = i, s
        if best_i >= 0:
            heapq.heappush(heap, (-best_s, best_i, lo, hi))

    push(0, n - 1)
    while heap and len(keep) < budget:
        _, i, lo, hi = heapq.heappop(heap)
        keep.add(i)
        push(lo, i)
        push(i, hi)
    return sorted(keep)


def take(points: list[Point], indices: list[int]) -> list[Point]:
    return [points[i] for i in indices]


def max_error(original: list[Point], simplified: list[Point]) -> float:
    """Largest distance from any original vertex to the simplified polyline."""
    worst = 0.0
    for p in original:
        best = math.inf
        for a, b in zip(simplified, simplified[1:]):
            best = min(best, _perpendicular_distance(p, a, b))
        worst = max(worst, best)
    return worst


def mean_error(original: list[Point], simplified: list[Point]) -> float:
    total = 0.0
    for p in original:
        best = math.inf
        for a, b in zip(simplified, simplified[1:]):
            best = min(best, _perpendicular_distance(p, a, b))
        total += best
    return total / len(original)


def area(points: list[Point]) -> float:
    s = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0
