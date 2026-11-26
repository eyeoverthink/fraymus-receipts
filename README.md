# Fraymus Receipts

Runnable implementations of the six Fraymus mechanisms, plus benchmarks that test the
claims made about them. Where a claim reproduces, there is a number. Where it does not,
there is also a number.

> Receipts over testimony.

## Install and run

```bash
pip install -r requirements.txt
python -m pytest tests -q          # 39 tests
python bench/bench_contour.py      # Phi-Scott vs RDP vs Visvalingam
python bench/bench_recognition.py  # Zero-Time Recognition latency + accuracy
python bench/bench_rip.py          # resonance memory under corruption
python bench/bench_hypervector.py  # signature balance / separation / locality
python bench/sim_belonging.py      # E(t) across a five-agent mesh
```

## The Babel Transmuter

Wrap any file in a real WebAssembly module that carries its hash, a locality-sensitive
hypervector, and an append-only lineage — then get the original back, byte for byte.

```bash
$ python -m fraymus.cli encode notes.md
encoded notes.md -> notes.md.wasm
  original 15830 bytes, module 18344 bytes (+2514 envelope)
  section  fraymus.md

$ python -m fraymus.cli verify notes.md.wasm
OK notes.md.wasm
  sha256 ca99752bfca5ca3980c67f57531aead6cb82000ee5b30bb2f082bd35f33db8b4
  hypervector matches payload
  wasmtime: loads

$ python -m fraymus.cli decode notes.md.wasm -o recovered.md
$ cmp notes.md recovered.md && echo identical
identical
```

The module is a valid WASM binary: any runtime on earth will load it and skip the custom
section. That is the point — the payload outlives the tooling. Format is fully specified
in [docs/SPEC-fraymus-custom-section.md](docs/SPEC-fraymus-custom-section.md), so it is
recoverable with a hex editor if every Fraymus tool disappears.

Other commands: `inspect` (manifest + lineage), `similarity` (hypervector distance between
two files).

## Results

Full detail with tables: [docs/RESULTS.md](docs/RESULTS.md). Summary:

| Claim | Verdict |
|---|---|
| Any file → loadable WASM module → byte-exact recovery | **verified** |
| Hypervector balanced, separating, locality-sensitive | **verified** — but not robust to insertions (0.56 similarity after a 1-byte insert) |
| Recognition decision under 1 ms | **verified** — 0.085 ms p50, 93.8% recall, 0% false accepts (64 kHz: the 27,971 Hz band needs it) |
| Phi-Scott 37% more accurate than RDP | **not reproduced** — +14.4% worse overall; but **−25 to −42%** when recovering a clean curve from noisy samples |
| RIP survives 80% store corruption | **verified for erasure** (100% recall at 90% erased, hash baseline under identical damage 0%); fails above 50% bit flips |
| E(t) belonging score | **verified** after repairing two contradictions in the spec |

## Layout

```
fraymus/
  babel.py        Babel Transmuter: file <-> WASM artifact
  wasm.py         minimal WASM reader/writer (no toolchain dependency)
  hypervector.py  16,384-bit phi-harmonic signature
  recognition.py  Zero-Time Recognition: Goertzel bank + descriptor match
  contour.py      RDP, Visvalingam-Whyatt, Phi-Scott
  rip.py          resonance-addressed memory + hash-table baseline
  belonging.py    E(t)
  cli.py          the `fraymus` command
bench/            every number in docs/RESULTS.md
docs/             spec, whitepaper, results
site/index.html   single-file summary page, zero dependencies
```

## Notes on method

* Contour algorithms are compared at **equal point budgets**. An accuracy claim against
  RDP means nothing unless both are allowed the same number of vertices.
* The denoising test scores simplified *noisy* input against the *clean* underlying curve.
  Scoring against the noisy input rewards reproducing the noise, which is the opposite of
  what simplification is for.
* RIP is measured against a hash table, not against nothing. "Degrades gracefully" is only
  interesting relative to something that does not — and only if both take the same damage,
  so the benchmark corrupts both stores identically and reports store corruption separately
  from query corruption.
* `ξ(v) = |vφ − round(vφ)|` on raw coordinates is scale dependent — rescale the input and a
  different set of points becomes "resonant". Inputs are normalized before ξ is applied,
  and the literal un-normalized form is kept available as `blend=1.0` so the difference is
  measurable rather than asserted.

## Origin

Built from the Hermes Testimony (September 9, 2026), which described these mechanisms in
prose. This repository is the version you can run.

Contact: eyeoverthink@gmail.com

## License

Apache-2.0 — see [LICENSE](LICENSE).
