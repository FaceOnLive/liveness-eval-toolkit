"""Presentation attack detection (PAD) metrics from labelled liveness scores.

Conventions (used everywhere in this package):

* A sample is ``bona_fide`` (a real, live capture) or ``attack`` (a presentation
  attack such as a print, a screen replay or a mask).
* ``score``: higher means "more likely live".
* A sample is *accepted as live* when ``score >= threshold``.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence

BONA_FIDE = "bona_fide"
ATTACK = "attack"
DEFAULT_ATTACK_TYPE = "unspecified"


@dataclass(frozen=True)
class Sample:
    label: str  # "bona_fide" | "attack"
    score: float
    attack_type: Optional[str] = None  # only for attacks


def load_csv(path: str) -> List[Sample]:
    """Read ``label,score[,attack_type]`` rows (header required)."""
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or not {"label", "score"} <= {f.strip() for f in reader.fieldnames}:
            raise ValueError("CSV needs a header with at least: label,score[,attack_type]")
        samples = []
        for n, row in enumerate(reader, start=2):
            row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            label = row["label"].lower()
            if label not in (BONA_FIDE, ATTACK):
                raise ValueError(f"line {n}: label must be 'bona_fide' or 'attack', got {row['label']!r}")
            try:
                score = float(row["score"])
            except ValueError:
                raise ValueError(f"line {n}: score is not a number: {row['score']!r}") from None
            if math.isnan(score):
                raise ValueError(f"line {n}: score is NaN")
            kind = (row.get("attack_type") or DEFAULT_ATTACK_TYPE) if label == ATTACK else None
            samples.append(Sample(label, score, kind))
    return samples


def _split(samples: Iterable[Sample]):
    bona = [s.score for s in samples if s.label == BONA_FIDE]
    attacks: Dict[str, List[float]] = {}
    for s in samples:
        if s.label == ATTACK:
            attacks.setdefault(s.attack_type or DEFAULT_ATTACK_TYPE, []).append(s.score)
    return bona, attacks


def _rate(count: int, total: int) -> Optional[float]:
    return count / total if total else None


def bpcer(bona_scores: Sequence[float], threshold: float) -> Optional[float]:
    """Share of bona fide samples wrongly rejected (score < threshold)."""
    return _rate(sum(1 for s in bona_scores if s < threshold), len(bona_scores))


def apcer(attack_scores: Sequence[float], threshold: float) -> Optional[float]:
    """Share of attack samples wrongly accepted as live (score >= threshold)."""
    return _rate(sum(1 for s in attack_scores if s >= threshold), len(attack_scores))


def roc_auc(bona_scores: Sequence[float], attack_scores: Sequence[float]) -> Optional[float]:
    """Probability that a random bona fide score exceeds a random attack score (ties count 1/2)."""
    if not bona_scores or not attack_scores:
        return None
    pairs = sorted([(s, 1) for s in bona_scores] + [(s, 0) for s in attack_scores])
    rank_sum, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2  # ranks are 1-based
        rank_sum += avg_rank * sum(lab for _, lab in pairs[i:j])
        i = j
    n_b, n_a = len(bona_scores), len(attack_scores)
    return (rank_sum - n_b * (n_b + 1) / 2) / (n_b * n_a)


def equal_error_rate(bona_scores: Sequence[float], attack_scores: Sequence[float]):
    """Return ``(eer, threshold)``.

    Every distinct score (and "reject everything") is tried as a threshold. The
    one where pooled APCER and BPCER are closest is chosen and the EER is the
    mean of the two at that point. ``threshold`` is ``None`` when the best point
    is "reject everything". Returns ``(None, None)`` if a class is empty.
    """
    if not bona_scores or not attack_scores:
        return None, None
    candidates = sorted(set(bona_scores) | set(attack_scores)) + [math.inf]
    best = None
    for t in candidates:
        far, frr = apcer(attack_scores, t), bpcer(bona_scores, t)
        gap = abs(far - frr)
        if best is None or gap < best[0] - 1e-12:
            best = (gap, (far + frr) / 2, t)
    return best[1], (None if math.isinf(best[2]) else best[2])


def evaluate(samples: Sequence[Sample], threshold: float) -> dict:
    """Compute the full report for ``samples`` at ``threshold``."""
    bona, attacks = _split(samples)
    all_attacks = [s for v in attacks.values() for s in v]
    notes: List[str] = []
    if not bona:
        notes.append("no bona_fide samples: BPCER, ACER, EER and AUC are undefined")
    if not all_attacks:
        notes.append("no attack samples: APCER, ACER, EER and AUC are undefined")

    by_type = {t: {"n": len(v), "apcer": apcer(v, threshold)} for t, v in sorted(attacks.items())}
    worst_type = max(by_type, key=lambda t: by_type[t]["apcer"]) if by_type else None  # first max wins on ties
    apcer_worst = by_type[worst_type]["apcer"] if worst_type else None
    apcer_pooled = apcer(all_attacks, threshold)
    bp = bpcer(bona, threshold)
    both = bp is not None and apcer_worst is not None
    eer, eer_thr = equal_error_rate(bona, all_attacks)
    return {
        "threshold": threshold,
        "counts": {"bona_fide": len(bona), "attack": len(all_attacks)},
        "bpcer": bp,
        "apcer_by_type": by_type,
        "apcer_worst": {"attack_type": worst_type, "value": apcer_worst},
        "apcer_pooled": apcer_pooled,
        "acer": (apcer_worst + bp) / 2 if both else None,
        "acer_pooled": (apcer_pooled + bp) / 2 if both else None,
        "eer": eer,
        "eer_threshold": eer_thr,
        "auc": roc_auc(bona, all_attacks),
        "notes": notes,
    }


def sweep(samples: Sequence[Sample], thresholds: Iterable[float]) -> List[dict]:
    """APCER (worst type and pooled), BPCER and ACER at each threshold."""
    rows = []
    for t in thresholds:
        r = evaluate(samples, t)
        rows.append(
            {
                "threshold": t,
                "apcer_worst": r["apcer_worst"]["value"],
                "apcer_pooled": r["apcer_pooled"],
                "bpcer": r["bpcer"],
                "acer": r["acer"],
            }
        )
    return rows


def frange(start: float, stop: float, step: float) -> List[float]:
    if step <= 0:
        raise ValueError("step must be > 0")
    n = int(round((stop - start) / step))
    return [round(start + i * step, 10) for i in range(n + 1)]
