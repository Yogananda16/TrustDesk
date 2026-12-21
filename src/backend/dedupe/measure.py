"""Score the matcher against the generator's answer key.

python -m backend.dedupe.measure --seed 42
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from backend.dedupe.matcher import THRESHOLD, Candidate, find_duplicates


@dataclass(frozen=True)
class Measurement:
    proposed: int
    true_pairs: int
    found: int
    lookalikes_proposed: int
    lookalike_pairs: int
    missed_kinds: dict[str, int]  # duplicate kind -> pairs missed that involved it
    false_pairs: tuple[Candidate, ...]

    @property
    def precision(self) -> float:
        return self.found / self.proposed if self.proposed else 1.0

    @property
    def recall(self) -> float:
        return self.found / self.true_pairs if self.true_pairs else 1.0


def measure(dataset, threshold: float = THRESHOLD) -> Measurement:
    candidates = find_duplicates(dataset.alumni, threshold)
    truth = {
        tuple(sorted((t["original_id"], t["duplicate_id"]))): t for t in dataset.duplicate_truth
    }
    lookalikes = {(t["id_a"], t["id_b"]) for t in dataset.lookalike_truth}
    proposed = {(c.id_a, c.id_b) for c in candidates}
    missed: dict[str, int] = {}
    for pair, entry in truth.items():
        if pair not in proposed:
            for kind in entry["kinds"].split("|"):
                missed[kind] = missed.get(kind, 0) + 1
    return Measurement(
        proposed=len(proposed),
        true_pairs=len(truth),
        found=len(proposed & truth.keys()),
        lookalikes_proposed=len(proposed & lookalikes),
        lookalike_pairs=len(lookalikes),
        missed_kinds=missed,
        false_pairs=tuple(c for c in candidates if (c.id_a, c.id_b) not in truth),
    )


def main() -> None:
    from data.generators.generate import generate

    parser = argparse.ArgumentParser(description="Measure the duplicate matcher.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--alumni", type=int, default=5000)
    parser.add_argument("--threshold", type=float, default=THRESHOLD)
    args = parser.parse_args()
    m = measure(generate(args.seed, args.alumni), args.threshold)
    print(f"seed {args.seed}, threshold {args.threshold}")
    print(f"proposed {m.proposed}; real duplicates found {m.found} of {m.true_pairs}")
    print(f"precision {m.precision:.3f}, recall {m.recall:.3f}")
    print(f"lookalikes proposed {m.lookalikes_proposed} of {m.lookalike_pairs}")
    print(f"missed, by kind: {m.missed_kinds}")
    for c in m.false_pairs[:10]:
        print(f"  wrong pair {c.id_a}/{c.id_b} score {c.score}: {'; '.join(c.reasons)}")


if __name__ == "__main__":
    main()
