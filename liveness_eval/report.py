from __future__ import annotations

import json
from typing import List, Optional


def _pct(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v * 100:.2f}%"


def _num(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v:.4f}"


def to_json(report: dict) -> str:
    return json.dumps(report, indent=2)


def to_markdown(report: dict) -> str:
    c = report["counts"]
    w = report["apcer_worst"]
    lines = [
        f"# Liveness evaluation report (threshold {report['threshold']:g})",
        "",
        f"Samples: {c['bona_fide']} bona fide, {c['attack']} attack. A sample is accepted as live when score >= threshold.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| BPCER (bona fide rejected) | {_pct(report['bpcer'])} |",
        f"| APCER, worst attack type{' (' + w['attack_type'] + ')' if w['attack_type'] else ''} | {_pct(w['value'])} |",
        f"| APCER, all attacks pooled | {_pct(report['apcer_pooled'])} |",
        f"| ACER = (worst APCER + BPCER) / 2 | {_pct(report['acer'])} |",
        f"| ACER, pooled APCER variant | {_pct(report['acer_pooled'])} |",
        f"| EER (pooled attacks) | {_pct(report['eer'])}"
        + (f" at threshold {report['eer_threshold']:g}" if report["eer_threshold"] is not None else "")
        + " |",
        f"| ROC AUC | {_num(report['auc'])} |",
        "",
        "## APCER by attack type",
        "",
        "| Attack type | n | APCER |",
        "|---|---|---|",
    ]
    for t, v in report["apcer_by_type"].items():
        lines.append(f"| {t} | {v['n']} | {_pct(v['apcer'])} |")
    for n in report["notes"]:
        lines += ["", f"> Note: {n}"]
    return "\n".join(lines) + "\n"


def sweep_markdown(rows: List[dict]) -> str:
    out = ["| Threshold | APCER (worst type) | APCER (pooled) | BPCER | ACER |", "|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['threshold']:g} | {_pct(r['apcer_worst'])} | {_pct(r['apcer_pooled'])} | {_pct(r['bpcer'])} | {_pct(r['acer'])} |")
    return "\n".join(out) + "\n"
