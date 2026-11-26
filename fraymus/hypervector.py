"""16,384-dimension binary hypervectors with a phi-harmonic bit rule.

Layout (matches the Fraymus custom-section spec):

* 16,384 dimensions, one bit each -> 2,048 bytes
* 256 chunks of 64 dimensions (8 bytes) each
* chunk ``c`` is derived only from segment ``c`` of the source bytes

The one-chunk-per-segment mapping is what makes the signature locality
sensitive: editing a byte can only ever disturb the 64 bits of the chunk that
covers it, so Hamming distance tracks how much of a file changed rather than
whether it changed at all. That property is measured in ``bench/bench_hypervector.py``.
"""

from __future__ import annotations

from math import isqrt

CHUNKS = 256
BITS_PER_CHUNK = 64
DIMENSIONS = CHUNKS * BITS_PER_CHUNK
BYTES = DIMENSIONS // 8

# PHI in Q64 fixed point, floor((1 + sqrt(5)) / 2 * 2**64) computed exactly.
# Bits are derived with integer arithmetic so the signature is bit-identical on
# every platform. Deriving this constant from a float64 phi instead yields
# 29847458893032751104 - 1003 units high - and a different signature, so the
# canonical integer is written out literally and asserted below.
PHI_Q64 = 29847458893032750101
ONE_Q64 = 1 << 64
QUARTER_Q64 = ONE_Q64 // 4

assert PHI_Q64 == ((1 << 64) + isqrt(5 << 128)) // 2


def _segment_bounds(total: int, index: int) -> tuple[int, int]:
    start = (total * index) // CHUNKS
    end = (total * (index + 1)) // CHUNKS
    return start, end


FNV_OFFSET = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
MASK64 = 0xFFFFFFFFFFFFFFFF


def _chunk_signature(segment: bytes, index: int) -> int:
    """FNV-1a over the segment, mixed with the chunk index.

    Order- and value-sensitive: any two distinct byte sequences of practical
    length get distinct seeds. A pair of moment sums does not - [1,0,1] and
    [0,2,0] share both their total and their position-weighted total, which
    would give two different records the same signature.
    """
    h = FNV_OFFSET ^ index
    for byte in segment:
        h = ((h ^ byte) * FNV_PRIME) & MASK64
    h = ((h ^ len(segment)) * FNV_PRIME) & MASK64
    return h


def encode(data: bytes) -> bytes:
    """Return the 2,048-byte phi-harmonic hypervector for ``data``."""
    out = bytearray(BYTES)
    total = len(data)
    for c in range(CHUNKS):
        start, end = _segment_bounds(total, c)
        seed = _chunk_signature(data[start:end], c)
        for j in range(BITS_PER_CHUNK):
            frac = ((seed + j + 1) * PHI_Q64) % ONE_Q64
            dissonance = min(frac, ONE_Q64 - frac)
            if dissonance < QUARTER_Q64:
                bit_index = c * BITS_PER_CHUNK + j
                out[bit_index // 8] |= 1 << (bit_index % 8)
    return bytes(out)


def hamming(a: bytes, b: bytes) -> int:
    """Number of differing bits between two hypervectors."""
    if len(a) != len(b):
        raise ValueError("hypervectors must be the same length")
    return (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).bit_count()


def similarity(a: bytes, b: bytes) -> float:
    """Fraction of matching bits, in ``[0, 1]``."""
    return 1.0 - hamming(a, b) / (len(a) * 8)
