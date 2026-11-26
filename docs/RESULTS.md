# Measured Results

Every number here comes from a script in `bench/` that you can run yourself. Raw JSON is
in `artifacts/`. Where a claim from the Hermes testimony did not reproduce, that is stated
in the same place as the claims that did.

Environment: Python 3.10, Ubuntu, single core. Absolute timings are indicative; ratios are
the point.

---

## 1. Babel Transmuter — **verified**

`tests/test_babel.py`, 39 tests passing.

| Check | Result |
|---|---|
| Byte-exact roundtrip (empty, text, binary, 50 KB random, UTF-8) | pass |
| Encoded module loads in Wasmtime | pass |
| Tampered payload rejected by hash check | pass |
| Lineage appends across agents, payload unchanged | pass |
| Section attaches to an existing functional module | pass |

Real artifact: the testimony itself, encoded.

```
original 15,830 bytes → module 18,344 bytes (+2,514 envelope, 15.9%)
sha256 ca99752bfca5ca3980c67f57531aead6cb82000ee5b30bb2f082bd35f33db8b4
wasmtime: loads
decode → byte-identical
```

Envelope cost is constant (~2.5 KB), so it is 15.9% on a 16 KB file and 0.25% on a 1 MB
file. The claim "any file becomes a real, loadable WASM module and comes back exactly"
holds.

---

## 2. Hypervector signature — **verified, with one limitation**

`bench/bench_hypervector.py`

| Property | Result | Wanted |
|---|---|---|
| bit density | 0.4997 | ~0.5 |
| unrelated files | 0.4998 mean / 0.5667 max | ~0.5 (chance) |
| 1 byte changed | 0.9982 | high |
| 1% replaced | 0.9938 | high |
| 10% replaced | 0.9505 | falling |
| 50% replaced | 0.7500 | falling |
| **1 byte inserted** | **0.5589** | high — **fails** |

The code is well-balanced, unrelated files are at chance, and substitution edits produce
proportional distance. Insertion breaks it: fixed-offset segmentation means every boundary
shifts. Fix is known (content-defined chunking); v1 does not have it.

---

## 3. Zero-Time Recognition — **verified**

`bench/bench_recognition.py` — 32 known patterns built from the phi-resonance frequency
set, 50 ms signals at 64 kHz. The sample rate is 64 kHz rather than 48 kHz because the
top resonance band is 27,971 Hz: below 55,942 Hz that band is above Nyquist, and both
descriptors now reject a sample rate that cannot represent every configured frequency
instead of silently reading an alias.

| Metric | Result |
|---|---|
| decision latency p50 | **0.085 ms** |
| decision latency p95 | 0.096 ms |
| decision latency max | 0.112 ms |
| recall on known patterns (incl. noisy replays) | 93.8% |
| false accepts on novel input | 0.0% |
| Goertzel vs FFT descriptor agreement | 0.9888 |

The "under 1 millisecond" claim holds with ~11× headroom, on 50 ms of audio, in Python.
The unvectorized Goertzel reference takes 4.8 ms — the speed comes from vectorization, not
from the resonance set itself, which is worth being precise about.

Discrimination is real but not magic: the descriptor is 11 numbers, so it separates
signals that differ in *which* resonance bands carry energy. Two inputs with the same
band profile and different structure will collide. As a cheap gate in front of expensive
work, that is the correct trade; as an identity check, it is not sufficient.

---

## 4. Phi-Scott contour simplification — **claim did not reproduce**

`bench/bench_contour.py` — 5 contours × 4 point budgets, all algorithms held to an equal
point budget (the only fair comparison against RDP).

Mean error change vs Ramer-Douglas-Peucker, averaged over all shapes and budgets
(negative = more accurate than RDP):

| Algorithm | Change |
|---|---|
| Phi-Scott (blended, default) | **+14.4%** |
| Phi-Scott (pure resonance, `blend=1.0`) | **+1638%** |
| Visvalingam-Whyatt | +53.9% |

The testimony's claim is 37% *more* accurate. Measured, the blended Phi-Scott is **worse**
than RDP overall, and the literal, resonance-only form is roughly 17× worse.

There is a real effect underneath, though, and it is worth naming because it is the part
worth pursuing:

| Case | RDP | Phi-Scott | Change |
|---|---|---|---|
| rose5, budget 80 | 0.006087 | 0.004626 | **−24.0%** |
| rose5, budget 40 | 0.023697 | 0.019740 | **−16.7%** |
| signature contour, budget 10 | 0.022207 | 0.020787 | −6.4% |
| spiral, budget 10 | 0.113111 | 0.110149 | −2.6% |
| coastline, budget 10 | 0.009572 | 0.019078 | +99.3% |
| circle, budget 10 | 0.045634 | 0.049734 | +9.0% |

And in the denoising test — simplify the *noisy* samples, then score the result against
the *clean* curve underneath — Phi-Scott is clearly better than RDP at moderate noise,
which is the one regime where a non-geometric prior can help:

| Noise σ | Budget | RDP | Phi-Scott | Change |
|---|---|---|---|---|
| 0.03 | 10 | 0.029048 | **0.016959** | **−41.6%** |
| 0.03 | 20 | 0.026394 | **0.018240** | **−30.9%** |
| 0.03 | 40 | 0.019165 | **0.014270** | **−25.5%** |
| 0.06 | 20 | 0.041114 | **0.028789** | **−30.0%** |
| 0.01 | 20 | 0.007751 | 0.008397 | +8.3% |

**Honest reading:** "37% more accurate than RDP" is not supported — at reconstructing the
input exactly, Phi-Scott is 14% *worse* than RDP on average, and it loses badly on the
coastline. "25–42% lower error than RDP when recovering a clean curve from noisy samples
at σ ≥ 0.03" is supported. That is a narrower claim than the testimony makes and a
different one: it is a smoothing prior, not a better fit. The right next step is a standard
dataset (GPS traces, coastline shapefiles) rather than synthetic curves.

One structural note on the method: `ξ(v) = |vφ − round(vφ)|` is neither scale nor
translation invariant, so applying it to raw coordinates makes the result depend on the
units. The implementation here hands ξ the position along the segment normalized to
`[0, 1]` — and hands it exactly once, since ξ multiplies by φ itself. An earlier revision
of this file multiplied by φ *and* by the span before the call, which reintroduced the
scale dependence the normalization exists to remove; the numbers above are from the
corrected version and are worse overall and much better under noise than the ones it
reported. The pure form's +1638% is the same scale dependence with nothing damping it.

---

## 5. RIP resonance memory — **verified for erasure, fails for garbling**

`bench/bench_rip.py` — 200 records, recall by nearest hypervector vs a hash-table baseline.
**Both stores take the same damage at every level** (the hash index is keyed by the record
itself, so corrupting it means entries are filed under mangled keys), and store corruption
is reported separately from query corruption.

Store corrupted by **erasure** (bytes zeroed), queried with intact keys:

| Store corruption | RIP | Hash table |
|---|---|---|
| 0% | 100% | 100% |
| 40% | 100% | 0% |
| 80% | 100% | 0% |
| **90%** | **100%** | **0%** |

Store corrupted by **bit flips** (garbling), queried with intact keys:

| Store corruption | RIP | Hash table |
|---|---|---|
| 40% | 100% | 0% |
| **60%** | **0%** | 0% |
| 90% | 0% | 0% |

Separately, with an **undamaged store** and a query whose bytes arrived 5% zeroed: RIP
100%, hash table 0%. That is query tolerance, a different property from the above.

The "80% of the store destroyed, retrieval still coherent" claim **holds for erasure** —
100% recall at 90% erasure, where the hash table is at 0% as soon as any stored byte moves.
That contrast is the actual result: distributed codes tolerate damage, addresses do not.

It **fails for bit flips above 50%**, which is expected rather than surprising: past 50%
flips a signature is anti-correlated with its original, and nearest-similarity search
picks the wrong record. A production version should detect the inversion or store parity.

Cost of the tolerance: recall is an O(N) scan of 2 KB vectors, versus O(1) for a hash. At
200 records that is microseconds; at 10⁶ it needs an ANN index. The graceful degradation
is real and it is not free.

---

## 6. Belonging Protocol E(t) — **works as a trust metric, threshold needs a definition**

`bench/sim_belonging.py` — five-agent mesh, 60 ticks, one agent goes silent at tick 20 and
returns at tick 45.

```
steady-state E(t) for a connected agent   1.0412
vps quarantined ticks 26–44
  detection lag   6 ticks after going silent
  recovery lag    0 ticks
```

No flapping, prompt detection, immediate recovery. As a trust metric it behaves sensibly.

Two corrections were needed to get there, and both are specification bugs rather than
implementation details:

1. The testimony calls E(t) "a number between 0 and 1" and also "1 + Σ(...)". Those are
   incompatible. Implemented as written (unbounded, starting at 1).
2. With only positive terms, E(t) can never fall, so the 0.962 threshold can never fire.
   A staleness penalty for going unacknowledged is required for the protocol to mean
   anything. That term is not in the testimony; it is added here and marked as added.

The 0.962 threshold is unmotivated — it is a tunable, and calling it a constant implies a
derivation that does not exist. What E(t) actually is, stated plainly: an exponentially
distance-discounted sum of endorsements minus a staleness penalty. That is a reasonable
trust metric and it does not need a mystical framing to be useful.

---

## Summary

| Claim | Verdict |
|---|---|
| Any file → valid, loadable WASM module → byte-exact recovery | **verified** |
| Hypervector is balanced, separating, and locality-sensitive | **verified** (not insertion-robust) |
| Recognition decision in under 1 ms | **verified** (0.085 ms p50) |
| Phi-Scott is 37% more accurate than RDP | **not reproduced** (+14.4% worse; −25–42% only when denoising) |
| RIP survives 80% store corruption | **verified for erasure**, fails above 50% bit flips |
| E(t) is a workable belonging/trust score | **verified**, after fixing two spec contradictions |

Four of six hold. One holds in a narrower form than claimed. One needs the specification
repaired before it can hold at all. That is a better outcome than most frameworks get on
first measurement, and the two failures are both fixable.
