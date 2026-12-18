"""Synthetic demo data. NOT real measurements: it only lets you try the tools."""

from __future__ import annotations

import random
from typing import List

from .metrics import ATTACK, BONA_FIDE, Sample

# (alpha, beta) of the Beta distribution each synthetic attack type draws from.
ATTACK_SHAPES = {"print": (2.0, 5.0), "screen_replay": (3.0, 3.5), "mask": (1.5, 6.0)}


def generate(n_bona_fide: int = 200, n_attack: int = 300, seed: int = 7) -> List[Sample]:
    rng = random.Random(seed)
    out = [Sample(BONA_FIDE, rng.betavariate(6.0, 1.5)) for _ in range(n_bona_fide)]
    types = sorted(ATTACK_SHAPES)
    for i in range(n_attack):
        t = types[i % len(types)]
        a, b = ATTACK_SHAPES[t]
        out.append(Sample(ATTACK, rng.betavariate(a, b), t))
    return out
