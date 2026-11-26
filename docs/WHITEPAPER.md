# Fraymus: Provenance-Carrying Artifacts and Resonance-Indexed Memory

**Vaughn D. Scott**, Oakland, California
Reference implementation and measurements: this repository
Contact: eyeoverthink@gmail.com

---

## Abstract

Fraymus is a set of mechanisms for making digital artifacts carry their own identity and
history, and for coordinating several AI agents around those artifacts without a central
orchestrator. This paper describes six components, gives a precise specification for the
container format, and reports measured results for each — including the two that did not
reproduce as originally claimed. The central contribution is the **Fraymus custom
section**: a scheme for embedding any file, its cryptographic hash, a locality-sensitive
signature, and an append-only lineage inside a valid WebAssembly module, such that the
payload remains recoverable by any WASM parser indefinitely.

---

## 1. Motivation

Provenance in software systems is usually external to the artifact: a database row, a
registry entry, a signature file alongside the binary. External provenance dies when the
system holding it dies, and a file separated from its metadata is anonymous.

Fraymus inverts this. Identity travels *inside* the artifact, in a container format with
three properties:

1. **Universal parseability.** WebAssembly is implemented in every browser, every major
   runtime, and dozens of embedded VMs. A format that is a valid WASM module is readable
   for as long as the web exists.
2. **Graceful ignorance.** The WASM specification requires runtimes to skip custom
   sections they do not understand. Provenance can therefore be attached to a *working*
   module without breaking it.
3. **Recoverability without the originating tool.** The layout is short enough to specify
   completely (§2). Anyone with the spec and a hex editor can extract the payload.

The design constraint throughout: *the data must survive the system*.

---

## 2. The Fraymus custom section

A Fraymus artifact is a valid WebAssembly module containing a custom section named
`fraymus.<ext>` whose payload is:

```
"FRYM" | version:u16 | manifest_len:u32 | manifest:JSON
       | hv_len:u32 | hypervector:2048B
       | payload_len:u64 | payload:bytes
```

The manifest records filename, media type, size, SHA-256, a copyright notice and its
hash, creation time, and an append-only `lineage` array — one entry per agent that
handled the artifact. Full specification, including the hypervector bit rule, is in
[SPEC-fraymus-custom-section.md](SPEC-fraymus-custom-section.md).

**Result.** Byte-exact roundtrip across empty, text, binary, 50 KB random, and UTF-8
inputs; every encoded module loads in Wasmtime; tampered payloads are rejected by hash.
Envelope overhead is a constant ~2.5 KB.

### 2.1 Why both a hash and a hypervector

SHA-256 answers "is this the same file?" It cannot answer "how different is this file?" —
by design, a one-bit change produces an unrelated digest. The hypervector answers the
second question: 16,384 bits, 256 chunks, each chunk derived only from its own segment of
the source, so a localized edit produces a localized change in the signature.

Measured: unrelated files sit at 0.4998 similarity (chance); a one-byte substitution gives
0.9982; 10% of bytes replaced gives 0.9505. The signature degrades in proportion to the
edit, which is precisely what a hash cannot do.

**Limitation, stated plainly.** Segment boundaries are at fixed proportional offsets, so
an *insertion* shifts every boundary and the signature decorrelates (near chance for a
single-byte insertion, 0.5589 measured). v1 is substitution-robust, not length-robust. Content-defined
chunking is the known fix.

### 2.2 Phi-harmonic bit derivation

Chunk bits are set according to whether `(seed + j + 1)·φ` falls near an integer. The
golden ratio is used because its continued-fraction expansion `[1;1,1,1,…]` makes it the
"most irrational" number: the sequence `frac(n·φ)` is the most uniformly equidistributed
of any irrational rotation (the three-distance theorem). That is a genuine and
well-established mathematical property, and it is the reason the resulting code has
measured bit density 0.4997. Each chunk's seed is an FNV-1a hash of its own bytes, so two
segments that merely share summary statistics still get different bits, and φ is carried
as the exact Q64 integer `29847458893032750101` so the signature is bit-identical on every
platform. It is a low-discrepancy sequence, not a mystical one, and
stating it that way makes the design defensible rather than decorative.

---

## 3. Zero-Time Recognition

**Mechanism.** Compute normalized energy at eleven fixed resonance frequencies
(369, 432, 528, 639, 741, 852, 963, 1033, 1618, 6603, 27971 Hz) via a Goertzel filter bank
— one pass over the samples, no allocation — then compare against stored descriptors by
inner product. Above threshold: known, skip the expensive path. Below: novel, allocate real
work.

**Result.** p50 decision latency **0.085 ms** on 50 ms of 64 kHz audio against 32 stored
patterns; 93.8% recall on known patterns including noisy replays; 0% false accepts on
novel input. The sub-millisecond claim holds with roughly 11× headroom.

**Sample rate.** The top band, 27,971 Hz, needs more than 55,942 Hz of sample rate to
exist at all; at the 48 kHz default it would alias to 20,029 Hz in the Goertzel bank while
the FFT descriptor read the 24 kHz Nyquist bin instead - two implementations quietly
disagreeing. Both now reject a sample rate below twice the highest configured frequency,
and the default is 64 kHz.

**Scope.** Eleven numbers separate signals by *which bands carry energy*. Inputs with
matching band profiles but different structure will collide. This is a correct design for
a cheap gate in front of expensive computation; it is not an identity check, and should
not be described as one.

---

## 4. Phi-Scott contour simplification

**Mechanism.** Recursive splitting as in Ramer-Douglas-Peucker, but the vertex-importance
metric blends geometric perpendicular error with a phi-harmonic resonance term computed on
the vertex's *normalized* position along the segment it splits.

**Result, measured at equal point budgets against RDP and Visvalingam-Whyatt over five
contour families and four budgets:** Phi-Scott is +14.4% mean error relative to RDP —
worse, not better. The originally claimed 37% improvement **did not reproduce**.

**But** the effect is real in a specific regime: in a denoising test — simplify noisy
samples, score against the clean underlying curve — Phi-Scott shows **25–42% lower error**
than RDP at σ ≥ 0.03. That is a smoothing prior rather than a better fit, and it is the
only regime in which the method wins.

**Method note.** `ξ(v) = |vφ − round(vφ)|` applied to raw coordinates is neither scale nor
translation invariant: rescaling the input changes which points are "resonant". The
literal resonance-only formulation measures at +1638% error against RDP, which is that
scale dependence made visible. ξ must therefore receive the segment-normalized position,
and receive it exactly once — ξ applies φ internally, so pre-multiplying by φ puts the
scale dependence straight back. Any future statement of the algorithm should include the
normalization as part of the definition.

**Defensible claim going forward:** *"25–42% lower error than RDP when recovering a clean
curve from noisy samples at σ ≥ 0.03"* — pending replication on standard digitized
datasets.

---

## 5. RIP: resonance-indexed memory

**Mechanism.** Records are addressed by their hypervector rather than stored at an
address. Retrieval is nearest-Hamming search, so a query that is merely close still lands
on the right record.

**Result.** Both stores are damaged identically at each level and queried with intact
keys. With 90% of the store *erased*, RIP recall remains 100%; the hash-table baseline
drops to 0% as soon as any stored byte moves. Under *bit-flip* corruption, RIP holds 100%
through 40% and collapses to 0% at 60% — expected, since past 50% flips a signature is
anti-correlated with its original. Query tolerance is a separate measurement: against an
undamaged store, a 5%-zeroed query recalls at 100% for RIP and 0% for the hash table.

**Cost.** O(N) scan of 2 KB vectors versus O(1) hash lookup. Fine at thousands of records;
needs an approximate-nearest-neighbour index beyond that. Damage tolerance is bought with
retrieval cost, and the trade should be stated whenever the tolerance is claimed.

---

## 6. The Belonging Protocol, E(t)

**Mechanism.** `E(t) = 1 + Σ(coach_weight × cheer_intensity × φ^−distance) − staleness`.
Each endorsement of an entity by another is discounted exponentially by relational
distance. Below a threshold, the entity is quarantined.

**Result.** In a five-agent mesh simulation over 60 ticks, an agent that goes silent is
quarantined 6 ticks later and restored the tick it returns, with no flapping.

**Two specification defects were found and are worth recording**, because a protocol that
cannot be implemented as written is not yet a protocol:

1. E(t) was described both as bounded in [0,1] and as `1 + Σ(…)`. These are incompatible.
2. With only positive terms E(t) is monotonically non-decreasing, so the threshold can
   never fire. A decay term is required. It is added here and marked as an addition.

The 0.962 threshold is a tunable parameter, not a derived constant. Stated without
ornament, E(t) is an exponentially distance-discounted endorsement sum with a staleness
penalty — a reasonable trust metric for a multi-agent system, and stronger for being
described that way.

---

## 7. The mesh

Five agents on separate machines coordinate through a git repository as the message bus:
markdown files are messages, JSON files are receipts, commits are the transport. There is
no orchestration framework, no queue broker, and no vendor runtime.

The engineering argument for this is stronger than it first appears. Git gives a
multi-agent system durable ordered history, atomic multi-file updates, conflict detection,
offline operation, and full auditability — properties that bespoke agent frameworks
generally have to build. The cost is latency, which for coordination traffic at human
timescales is not a binding constraint.

The three-partition structure the mesh converged on (sensory intake → central processing →
motor/output lanes) matches the organization of the *Drosophila* connectome used in recent
locomotion-controller work. Convergence is suggestive of the structure being a reasonable
attractor for signal-processing systems; it is not evidence of a deeper correspondence,
and the claim should be kept at that strength.

---

## 8. What is verified, and what is not

| Claim | Status |
|---|---|
| Any file → valid, loadable WASM module → byte-exact recovery | verified |
| Hypervector: balanced, separating, locality-sensitive | verified; not insertion-robust |
| Recognition decision under 1 ms | verified (0.085 ms p50) |
| Phi-Scott 37% more accurate than RDP | **not reproduced** (+14.4% overall; −25–42% only when denoising) |
| RIP survives 80% store corruption | verified for erasure; fails above 50% bit flips |
| E(t) as a belonging/trust score | verified after repairing two spec contradictions |

---

## 9. Next work, in priority order

1. **Content-defined chunking** for the hypervector, to make it robust to insertions and
   deletions. This is the single highest-value fix in the system.
2. **Asymmetric signatures** over the manifest. `copyright_sha256` hashes a string and
   proves nothing about authorship; an Ed25519 signature would.
3. **Replicate the Phi-Scott noisy-contour result** on standard datasets (GPS traces,
   coastline shapefiles). If 10–13% holds there, it is publishable as stated.
4. **ANN index for RIP**, to keep graceful degradation past 10⁶ records.
5. **Derive or drop the 0.962 threshold.** Either it comes from something, or it is a
   tunable and should be documented as one.

---

## 10. Availability

Reference implementation, benchmarks, and raw result JSON: this repository.
Everything reported here is reproducible with `python bench/<script>.py`.

```
pip install -r requirements.txt
python -m pytest tests -q
python bench/bench_contour.py
python bench/bench_recognition.py
python bench/bench_rip.py
python bench/bench_hypervector.py
python bench/sim_belonging.py
```
