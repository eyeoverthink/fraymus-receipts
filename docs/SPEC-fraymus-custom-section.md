# Fraymus Custom Section — Specification v1

Status: implemented and tested in this repository (`fraymus/babel.py`, `fraymus/wasm.py`).
Reference implementation roundtrips byte-exactly and the resulting modules load in Wasmtime.

## 1. Purpose

Make any file a first-class citizen of a WebAssembly module: a standard, universally
parseable binary that carries the original bytes plus provenance. Standard runtimes
ignore custom sections, so an encoded artifact stays a valid module; Fraymus tools read
the section and recover the file exactly.

The design goal is survivability. If every Fraymus tool disappears, the payload is still
recoverable by anyone with a WASM parser and this document.

## 2. Container

A Fraymus artifact is a valid WebAssembly module (`\0asm`, version `1`) containing at
least one custom section whose name begins with `fraymus.`.

```
name  := "fraymus." <ext>        ; <ext> is the lowercase source extension, or "bin"
```

The section may be attached to an empty module or appended to an existing, functional
module. Custom sections are legal between any two known sections, so appending at the end
of a module is always valid.

A module carries **at most one** Fraymus section. An encoder attaching a payload to a host
module MUST drop any existing `fraymus.*` section and preserve every other section
unchanged; a decoder reads the first `fraymus.*` section it finds. Two payloads in one
module would leave the second unreachable, so writing one is an error rather than a
variant.

## 3. Section payload layout

All integers are little-endian. Offsets are relative to the start of the custom section's
payload (i.e. after the WASM section name).

| Offset | Size | Field | Value |
|---|---|---|---|
| 0 | 4 | magic | `FRYM` (`0x46 0x52 0x59 0x4D`) |
| 4 | 2 | version | `1` (u16) |
| 6 | 4 | manifest_len | u32 |
| 10 | manifest_len | manifest | UTF-8 JSON, keys sorted, no whitespace |
| 10+manifest_len | 4 | hypervector_len | u32, `2048` in v1 |
| … | 2048 | hypervector | binary hypervector, see §5 |
| … | 8 | payload_len | u64 |
| … | payload_len | payload | the original file, verbatim |

Envelope overhead is `2048 + len(manifest) + ~30` bytes, ~2.5 KB in practice, independent
of payload size.

### 3.1 Limits a decoder MUST enforce

Every length field above is attacker-controlled, so a conforming decoder rejects the
artifact — before allocating or slicing — when any of these does not hold:

| Field | Bound |
|---|---|
| whole section | ≤ 512 MiB |
| `manifest_len` | ≤ 1 MiB **and** ≤ the bytes remaining in the section |
| `hypervector_len` | exactly 2048 in v1 |
| `payload_len` | ≤ 512 MiB **and** ≤ the bytes remaining in the section |

Bounding a declared length only against the bytes actually present is not sufficient: a
hostile module can send the bytes. The fixed ceilings are what make a decode attempt cost
a bounded amount of memory. The reference decoder raises before reading, and its `inspect`,
`decode` and `verify` paths all go through it.

## 4. Manifest

```json
{
  "filename": "HERMES-TESTIMONY.md",
  "extension": "md",
  "media_type": "text/markdown",
  "size": 15830,
  "sha256": "ca99752b…",
  "copyright": "Vaughn D. Scott / Fraymus",
  "copyright_sha256": "592a2c00…",
  "created": "2026-09-09T07:16:57+00:00",
  "lineage": [
    {"agent": "hermes", "action": "encode", "timestamp": "2026-09-09T07:16:57+00:00"}
  ]
}
```

`lineage` is append-only: every agent that handles the artifact adds an entry. Rewriting
the section preserves the payload byte-for-byte, so the hash stays stable across hops.

## 5. Hypervector

* 16,384 dimensions, 1 bit each → 2,048 bytes
* 256 chunks × 64 bits; chunk `c` covers source bytes `[N·c/256, N·(c+1)/256)`
* per chunk, `seed` is FNV-1a over the segment, seeded with the chunk index and finalized
  with the segment length:

  ```
  h := 0xCBF29CE484222325 XOR c
  for each byte b in the segment:  h := ((h XOR b) * 0x100000001B3) mod 2**64
  seed := ((h XOR segment_length) * 0x100000001B3) mod 2**64
  ```

  The hash is over the bytes in order, not over summary statistics: a seed built from a
  sum and a position-weighted sum would give `[1,0,1]` and `[0,2,0]` the same signature.
* bit `j` of chunk `c` is set iff the fractional part of `(seed + j + 1)·φ` lies within
  ¼ of an integer, computed in Q64 fixed point so results are bit-identical everywhere:

  ```
  PHI_Q64    := 29847458893032750101      ; floor(phi * 2**64), exact
  frac       := ((seed + j + 1) * PHI_Q64) mod 2**64
  dissonance := min(frac, 2**64 - frac)
  bit set    := dissonance < 2**62
  ```

  `PHI_Q64` is `floor(((1 << 64) + isqrt(5 << 128)) / 2)` — the exact floor, computed with
  integer arithmetic. It is **not** `int(phi * 2**64)` evaluated in binary64, which gives
  `29847458893032751104`, 1003 units high, and a different signature. Implementations MUST
  use the literal constant above.
* bit index `c·64 + j` is stored little-endian within the 2,048-byte vector: byte
  `index // 8`, bit `1 << (index mod 8)`

Because each chunk depends only on its own segment, the signature is **locality
sensitive**: it answers "how much of this file changed?", which a SHA-256 cannot. The
hash proves identity; the hypervector measures similarity. Both are carried because they
answer different questions.

Measured properties (`bench/bench_hypervector.py`, 40 × 8 KB random files):

| Property | Result |
|---|---|
| bit density | 0.4997 (ideal 0.5) |
| unrelated-file similarity | 0.4998 mean, 0.5667 max (chance) |
| 1-byte change | 0.9982 similarity |
| 1% of bytes replaced | 0.9938 |
| 10% replaced | 0.9505 |
| 50% replaced | 0.7500 |
| 1-byte **insertion** | 0.5589 |

The last row is a real limitation, stated plainly: insertions and deletions shift every
segment boundary, so the signature decorrelates. v1 is robust to substitution, not to
length change. A content-defined chunking rule (rolling hash boundaries) would fix this
and is the obvious v2 change.

## 6. Verification

A decoder MUST:

1. reject a module whose magic or WASM version is wrong;
2. reject a section whose `FRYM` magic or version is unknown;
3. recompute SHA-256 over the payload and compare to `manifest.sha256`;
4. recompute the hypervector over the payload and compare bit-for-bit;
5. treat every declared length as untrusted: reject a `manifest_len` or `payload_len` that
   exceeds the bytes actually present, and a `hypervector_len` that is not exactly 2048,
   *before* allocating or slicing. A forged 2⁴⁰-byte `payload_len` must fail immediately,
   not attempt the read.

Any mismatch is a hard failure. `fraymus verify` performs all four checks and additionally
loads the module in Wasmtime to prove the container is well-formed.

## 7. What this is not

* **Not compression.** The artifact is larger than the input by the envelope size.
* **Not encryption.** The payload is stored verbatim; encrypt before encoding if needed.
* **Not a safe filename.** `manifest.filename` is attacker-controlled. A decoder writing
  the payload out MUST reduce it to a bare basename (or require an explicit output path);
  `fraymus decode` does both and refuses to overwrite an existing file without `--force`.
* **Not a signature.** `copyright_sha256` hashes a notice string; it proves nothing about
  authorship. Real authorship claims need asymmetric signatures over the manifest — the
  natural v2 addition, and the reason a `signature` field is deliberately absent from v1
  rather than faked.
