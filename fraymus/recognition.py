"""Zero-Time Recognition: decide "seen before or new?" before doing the work.

The testimony describes phi-harmonic frequency analysis of the input signal
against a fixed resonance set (369 Hz ... 27971 Hz), returning in under a
millisecond. That is implementable exactly as described: a Goertzel filter bank
costs one pass over the samples with no FFT and no allocation, so the descriptor
is O(n) with a tiny constant.

The interesting question is not whether it is fast - it obviously is - but
whether an 11-number spectral descriptor separates known inputs from novel ones
well enough to gate expensive work. ``bench/bench_recognition.py`` measures both
the latency and the error rates.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .phi import RESONANCE_FREQUENCIES_HZ

# The resonance set runs to 27,971 Hz, so anything below 55,942 Hz cannot
# represent the top band: at 48 kHz it aliases to 20,029 Hz and the FFT
# descriptor silently reads the 24 kHz Nyquist bin instead.
DEFAULT_SAMPLE_RATE = 64_000.0


def _check_nyquist(sample_rate: float, frequencies: tuple[float, ...]) -> None:
    highest = max(frequencies)
    if highest >= sample_rate / 2.0:
        raise ValueError(
            f"{highest:g} Hz is at or above Nyquist for {sample_rate:g} Hz; "
            f"sample at more than {2 * highest:g} Hz"
        )


def _finite(samples: np.ndarray) -> np.ndarray:
    """Reject NaN/inf before they turn into a NaN descriptor.

    A NaN similarity fails ``>= threshold`` *and* ``< threshold``, so an
    unchecked non-finite input reaches the recognizer as a match against
    whichever key argmax happens to return.
    """
    x = np.asarray(samples, dtype=np.float64)
    if x.size and not np.isfinite(x).all():
        raise ValueError("samples contain NaN or infinity")
    return x


def descriptor(
    samples: np.ndarray,
    sample_rate: float = DEFAULT_SAMPLE_RATE,
    frequencies: tuple[float, ...] = RESONANCE_FREQUENCIES_HZ,
) -> np.ndarray:
    """Normalized energy at each resonance frequency, via Goertzel.

    Returns a unit vector so loudness does not masquerade as identity.
    """
    _check_nyquist(sample_rate, frequencies)
    x = _finite(samples)
    x = x - x.mean() if x.size else x
    n = x.size
    if n == 0:
        return np.zeros(len(frequencies))
    out = np.empty(len(frequencies))
    for i, freq in enumerate(frequencies):
        omega = 2.0 * math.pi * freq / sample_rate
        coeff = 2.0 * math.cos(omega)
        s1 = s2 = 0.0
        for value in x:
            s0 = value + coeff * s1 - s2
            s2, s1 = s1, s0
        out[i] = math.sqrt(max(s1 * s1 + s2 * s2 - coeff * s1 * s2, 0.0))
    norm = np.linalg.norm(out)
    return out / norm if norm else out


def descriptor_fft(
    samples: np.ndarray,
    sample_rate: float = DEFAULT_SAMPLE_RATE,
    frequencies: tuple[float, ...] = RESONANCE_FREQUENCIES_HZ,
) -> np.ndarray:
    """Same descriptor via one real FFT - faster in Python, identical intent."""
    _check_nyquist(sample_rate, frequencies)
    x = _finite(samples)
    if x.size == 0:
        return np.zeros(len(frequencies))
    x = x - x.mean()
    spectrum = np.abs(np.fft.rfft(x))
    bins = np.fft.rfftfreq(x.size, d=1.0 / sample_rate)
    out = np.array([spectrum[np.abs(bins - f).argmin()] for f in frequencies])
    norm = np.linalg.norm(out)
    return out / norm if norm else out


@dataclass
class Recognizer:
    """Known-pattern gate. Above ``threshold`` similarity, skip the real work."""

    threshold: float = 0.98
    keys: list[np.ndarray] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)

    def learn(self, samples: np.ndarray, label: str, sample_rate: float = DEFAULT_SAMPLE_RATE) -> None:
        self.keys.append(descriptor_fft(samples, sample_rate))
        self.labels.append(label)

    def recognize(
        self, samples: np.ndarray, sample_rate: float = DEFAULT_SAMPLE_RATE
    ) -> tuple[str | None, float]:
        """``(label, similarity)``; label is ``None`` when the input reads as novel."""
        if not self.keys:
            return None, 0.0
        probe = descriptor_fft(samples, sample_rate)
        sims = np.array([float(probe @ key) for key in self.keys])
        sims = np.where(np.isfinite(sims), sims, -np.inf)
        best = int(sims.argmax())
        score = float(sims[best]) if math.isfinite(sims[best]) else 0.0
        if not score >= self.threshold:
            return None, score
        return self.labels[best], score
