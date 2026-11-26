"""Random Indexed Phi/Pi (RIP) - resonance-addressed memory.

Records are stored under their phi-harmonic hypervector rather than at an
address. Retrieval is nearest-Hamming search, so a query that is merely *close*
to a stored key still lands on the right record, and corrupting part of the
store degrades recall smoothly instead of destroying it.

The comparison that matters is against a hash table: a hash index is exact and
fast, and completely useless the moment a key bit flips. That trade is measured
in ``bench/bench_rip.py`` - this module only provides the two stores.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import hypervector


@dataclass
class Record:
    key: bytes
    value: str
    signature: bytes


@dataclass
class ResonanceMemory:
    """Content-addressed by hypervector similarity."""

    records: list[Record] = field(default_factory=list)

    def store(self, key: bytes, value: str) -> None:
        self.records.append(Record(key, value, hypervector.encode(key)))

    def recall(self, key: bytes) -> tuple[str | None, float]:
        if not self.records:
            return None, 0.0
        probe = hypervector.encode(key)
        best = max(self.records, key=lambda r: hypervector.similarity(probe, r.signature))
        return best.value, hypervector.similarity(probe, best.signature)

    def corrupt(self, fraction: float, rng, mode: str = "zero") -> None:
        """Damage ``fraction`` of every stored signature.

        ``zero`` erases bytes (data loss); ``flip`` inverts random bits (garbling).
        Flipping is the harsher test: erasure leaves a recognizable all-zero hole,
        whereas flipped bits look like a plausible different signature.
        """
        for record in self.records:
            record.signature = _damage(record.signature, fraction, rng, mode)


@dataclass
class HashMemory:
    """The baseline: exact key lookup, no tolerance for corruption."""

    table: dict[bytes, str] = field(default_factory=dict)

    def store(self, key: bytes, value: str) -> None:
        self.table[key] = value

    def recall(self, key: bytes) -> tuple[str | None, float]:
        value = self.table.get(key)
        return value, 1.0 if value is not None else 0.0

    def corrupt(self, fraction: float, rng, mode: str = "zero") -> None:
        """Damage the stored index the same way ``ResonanceMemory.corrupt`` does.

        Needed for a fair comparison: the two stores must take the same damage.
        A hash index is addressed by the key itself, so damaging it means the
        entries are filed under mangled keys.
        """
        self.table = {_damage(key, fraction, rng, mode): value for key, value in self.table.items()}


def _damage(data: bytes, fraction: float, rng, mode: str) -> bytes:
    out = bytearray(data)
    if mode == "zero":
        for index in rng.sample(range(len(out)), int(len(out) * fraction)):
            out[index] = 0
    elif mode == "flip":
        total_bits = len(out) * 8
        for bit in rng.sample(range(total_bits), int(total_bits * fraction)):
            out[bit // 8] ^= 1 << (bit % 8)
    else:
        raise ValueError(f"unknown corruption mode {mode!r}")
    return bytes(out)
