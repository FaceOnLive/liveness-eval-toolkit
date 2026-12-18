"""Adapter: score labelled image folders with the FaceOnLive Identity Hub.

For your OWN labelled test sets. It sends one ``POST /api/v1/face/liveness``
per image, with a delay between calls, and writes ``label,score,attack_type``.
Needs the optional ``httpx`` extra (``pip install liveness-eval-toolkit[hub]``).
"""

from __future__ import annotations

import csv
import os
import sys
import time
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def _images(folder: Path) -> List[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)


def collect(bona_fide_dir: str, attack_dir: str) -> List[Tuple[str, str, Path]]:
    """Return ``(label, attack_type, path)``. Images directly inside the attack
    folder get type ``unspecified``; each sub-folder names an attack type."""
    items: List[Tuple[str, str, Path]] = [("bona_fide", "", p) for p in _images(Path(bona_fide_dir))]
    root = Path(attack_dir)
    items += [("attack", "unspecified", p) for p in _images(root)]
    for sub in sorted(d for d in root.iterdir() if d.is_dir()):
        items += [("attack", sub.name, p) for p in _images(sub)]
    return items


def endpoint(hub: str) -> str:
    base = hub.rstrip("/")
    if not base.endswith("/api/v1"):
        base += "/api/v1"
    return base + "/face/liveness"


def score_folder(
    bona_fide_dir: str,
    attack_dir: str,
    hub: str,
    key: str,
    out: str,
    delay: float = 0.5,
    client=None,
    log=sys.stderr,
) -> Tuple[int, int]:
    """Score every image and write a CSV. Returns ``(scored, skipped)``.

    ``client`` is any object with ``post(url, headers=, files=)`` returning an
    httpx-like response (used for tests); by default an ``httpx.Client``.
    Images the hub cannot score (HTTP error, no face) are skipped and reported,
    never silently counted as a pass or a fail.
    """
    if client is None:
        try:
            import httpx
        except ImportError:
            raise SystemExit("score-folder needs httpx: pip install 'liveness-eval-toolkit[hub]'") from None
        client = httpx.Client(timeout=60)
    url = endpoint(hub)
    headers = {"Authorization": f"Bearer {key}"}
    items = collect(bona_fide_dir, attack_dir)
    scored = skipped = 0
    with open(out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["label", "score", "attack_type"])
        for i, (label, kind, path) in enumerate(items):
            if i:
                time.sleep(delay)
            try:
                with open(path, "rb") as img:
                    resp = client.post(url, headers=headers, files={"image": (path.name, img, "application/octet-stream")})
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:120]}")
                body = resp.json()
                score = float(body["score"])
            except Exception as exc:  # noqa: BLE001 - report and continue
                skipped += 1
                print(f"skipped {path.name}: {exc}", file=log)
                continue
            writer.writerow([label, f"{score:.6f}", kind])
            scored += 1
    return scored, skipped
