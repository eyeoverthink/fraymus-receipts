import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fraymus import belonging, contour, hypervector, recognition, rip  # noqa: E402
from fraymus.phi import PHI, RESONANCE_FREQUENCIES_HZ, resonance, xi  # noqa: E402


def test_xi_is_zero_at_multiples_of_inverse_phi():
    assert xi(0.0) == 0.0
    assert xi(round(5 * PHI) / PHI) < 1e-9
    assert 0.0 <= xi(123.456) <= 0.5


def test_resonance_is_bounded():
    assert resonance(0.0) == 1.0
    for v in (0.1, 3.7, 1000.25):
        assert -1e-9 <= resonance(v) <= 1.0


def square(n: int) -> list[tuple[float, float]]:
    """A square sampled densely: only the four corners actually matter."""
    pts = []
    for side in range(4):
        for i in range(n // 4):
            t = i / (n // 4)
            if side == 0:
                pts.append((t, 0.0))
            elif side == 1:
                pts.append((1.0, t))
            elif side == 2:
                pts.append((1.0 - t, 1.0))
            else:
                pts.append((0.0, 1.0 - t))
    return pts


def test_simplifiers_respect_the_budget_and_endpoints():
    points = square(200)
    for algo in (contour.rdp_indices, contour.visvalingam_indices, contour.phi_scott_indices):
        indices = algo(points, 12)
        assert len(indices) == 12
        assert indices[0] == 0 and indices[-1] == len(points) - 1
        assert indices == sorted(set(indices))


def test_budget_above_input_size_returns_everything():
    points = square(40)
    assert contour.rdp_indices(points, 999) == list(range(len(points)))


def test_error_shrinks_as_the_budget_grows():
    points = square(200)
    errors = [
        contour.mean_error(points, contour.take(points, contour.rdp_indices(points, k)))
        for k in (6, 12, 24, 48)
    ]
    assert errors == sorted(errors, reverse=True)


def test_phi_scott_is_competitive_with_rdp_on_a_square():
    points = square(200)
    rdp = contour.mean_error(points, contour.take(points, contour.rdp_indices(points, 8)))
    phi = contour.mean_error(points, contour.take(points, contour.phi_scott_indices(points, 8)))
    # RDP is exact on a polygon whose corners are its only real features, so this
    # is not a claim that phi wins - only that the blended metric stays within a
    # small fraction of the unit square. bench/bench_contour.py has the numbers.
    assert rdp < 1e-9
    assert phi < 0.02
    # The resonance weighting costs one corner at the tightest budget and it is
    # recovered as soon as there is slack. Clean polygons are the case Phi-Scott
    # loses; the noisy-contour case in RESULTS.md is where it wins.
    assert contour.mean_error(points, contour.take(points, contour.phi_scott_indices(points, 16))) < 1e-9


def test_area_of_a_unit_square():
    assert math.isclose(contour.area([(0, 0), (1, 0), (1, 1), (0, 1)]), 1.0)


def test_belonging_starts_at_one_with_no_signals():
    assert belonging.score([]) == 1.0
    assert belonging.is_trusted(1.0)


def test_closer_endorsements_count_for_more():
    near = belonging.Signal("vaughn", 1.0, 0.1, 1.0)
    far = belonging.Signal("vaughn", 1.0, 0.1, 5.0)
    assert near.contribution > far.contribution
    assert math.isclose(near.contribution, 0.1 * PHI**-1)


def test_isolation_drops_an_agent_below_the_threshold():
    penalty = belonging.staleness_penalty(10)
    assert not belonging.is_trusted(belonging.score([], isolation_penalty=penalty))
    assert belonging.classify(belonging.score([], isolation_penalty=penalty)) in {"watch", "quarantined"}


def test_classify_bands():
    assert belonging.classify(1.0) == "trusted"
    assert belonging.classify(0.90) == "watch"
    assert belonging.classify(0.50) == "quarantined"


def test_phi_q64_is_the_canonical_integer():
    # Not int(PHI * 2**64), which is 1003 units high and yields other signatures.
    assert hypervector.PHI_Q64 == 29847458893032750101
    assert hypervector.PHI_Q64 != int(PHI * (1 << 64))


def test_segments_with_equal_moments_get_different_signatures():
    # [1,0,1] and [0,2,0] share both their sum and their weighted sum.
    a = bytes([1, 0, 1]) * hypervector.CHUNKS
    b = bytes([0, 2, 0]) * hypervector.CHUNKS
    assert hypervector.encode(a) != hypervector.encode(b)


def test_resonance_memory_distinguishes_equal_moment_keys():
    a = bytes([1, 0, 1]) * hypervector.CHUNKS
    b = bytes([0, 2, 0]) * hypervector.CHUNKS
    memory = rip.ResonanceMemory()
    memory.store(a, "a")
    memory.store(b, "b")
    assert memory.recall(a)[0] == "a"
    assert memory.recall(b)[0] == "b"


def test_default_sample_rate_represents_every_resonance_band():
    assert max(RESONANCE_FREQUENCIES_HZ) < recognition.DEFAULT_SAMPLE_RATE / 2
    tone = np.sin(2 * np.pi * 27_971.0 * np.arange(3200) / recognition.DEFAULT_SAMPLE_RATE)
    top = recognition.descriptor_fft(tone)
    assert int(np.argmax(top)) == len(RESONANCE_FREQUENCIES_HZ) - 1


def test_frequencies_above_nyquist_are_rejected():
    with pytest.raises(ValueError, match="Nyquist"):
        recognition.descriptor_fft(np.zeros(128), sample_rate=48_000.0)


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_non_finite_samples_are_rejected_by_both_descriptors(bad):
    samples = np.zeros(256)
    samples[7] = bad
    for fn in (recognition.descriptor, recognition.descriptor_fft):
        with pytest.raises(ValueError, match="NaN or infinity"):
            fn(samples)


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_non_finite_input_is_never_recognized_as_a_known_label(bad):
    rng = np.random.default_rng(11)
    known = rng.standard_normal(2048)
    recognizer = recognition.Recognizer()
    recognizer.learn(known, "known")
    assert recognizer.recognize(known)[0] == "known"

    poisoned = known.copy()
    poisoned[0] = bad
    with pytest.raises(ValueError, match="NaN or infinity"):
        recognizer.recognize(poisoned)
    with pytest.raises(ValueError, match="NaN or infinity"):
        recognizer.learn(poisoned, "poison")
    assert recognizer.labels == ["known"]
    assert len(recognizer.keys) == 1


def test_a_nan_similarity_cannot_pass_the_threshold():
    """Defence in depth: even a NaN key must not be returned as a match."""
    recognizer = recognition.Recognizer()
    recognizer.keys.append(np.full(len(RESONANCE_FREQUENCIES_HZ), np.nan))
    recognizer.labels.append("poisoned-key")
    rng = np.random.default_rng(3)
    label, score = recognizer.recognize(rng.standard_normal(1024))
    assert label is None
    assert math.isfinite(score)


def test_phi_scott_resonance_uses_normalized_position():
    """xi applies PHI itself, so score() must hand it t in [0, 1], PHI once."""
    from fraymus.phi import xi

    # A vertex at the golden-section point of its span is maximally resonant;
    # the midpoint is the anti-resonant case. If PHI were applied twice this
    # ordering would not hold.
    assert 1.0 - 2.0 * xi(1.0 / PHI) > 1.0 - 2.0 * xi(0.5)

    # Resonance depends only on the fraction of the span, not on how many
    # points the span happens to contain.
    coarse = contour.phi_scott_indices([(i, 0.0) for i in range(9)], 5, blend=1.0)
    fine = contour.phi_scott_indices([(i / 2, 0.0) for i in range(17)], 5, blend=1.0)
    assert [i / 8 for i in coarse] == [i / 16 for i in fine]
