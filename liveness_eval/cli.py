from __future__ import annotations

import argparse
import os
import sys

from . import hub as hubmod
from . import report as rep
from .metrics import evaluate, frange, load_csv, sweep
from .synthetic import generate


def _write_csv(samples, fh):
    fh.write("label,score,attack_type\n")
    for s in samples:
        fh.write(f"{s.label},{s.score:.6f},{s.attack_type or ''}\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="liveness-eval", description="APCER / BPCER / ACER / EER / AUC from labelled liveness scores.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("report", help="metrics at one threshold")
    r.add_argument("csv")
    r.add_argument("--threshold", type=float, default=0.5)
    r.add_argument("--format", choices=["md", "json"], default="md")

    s = sub.add_parser("sweep", help="metrics over a range of thresholds")
    s.add_argument("csv")
    s.add_argument("--start", type=float, default=0.0)
    s.add_argument("--stop", type=float, default=1.0)
    s.add_argument("--step", type=float, default=0.1)
    s.add_argument("--format", choices=["md", "json"], default="md")

    g = sub.add_parser("gen-synthetic", help="write synthetic demo scores (not real measurements)")
    g.add_argument("--bona-fide", type=int, default=200)
    g.add_argument("--attack", type=int, default=300)
    g.add_argument("--seed", type=int, default=7)
    g.add_argument("--out", help="output CSV (default: stdout)")

    f = sub.add_parser("score-folder", help="score labelled image folders with a FaceOnLive Identity Hub (needs httpx)")
    f.add_argument("bona_fide_dir")
    f.add_argument("attack_dir", help="images directly inside = 'unspecified'; sub-folder names = attack types")
    f.add_argument("--hub", required=True, help="hub base URL, e.g. http://127.0.0.1:8090")
    f.add_argument("--key-env", default="HUB_KEY", help="name of the environment variable holding the hub API key")
    f.add_argument("--out", default="scores.csv")
    f.add_argument("--delay", type=float, default=0.5, help="seconds between requests (default 0.5)")

    args = ap.parse_args(argv)
    try:
        if args.cmd == "report":
            result = evaluate(load_csv(args.csv), args.threshold)
            print(rep.to_json(result) if args.format == "json" else rep.to_markdown(result), end="" if args.format == "md" else "\n")
        elif args.cmd == "sweep":
            rows = sweep(load_csv(args.csv), frange(args.start, args.stop, args.step))
            if args.format == "json":
                import json

                print(json.dumps(rows, indent=2))
            else:
                print(rep.sweep_markdown(rows), end="")
        elif args.cmd == "gen-synthetic":
            samples = generate(args.bona_fide, args.attack, args.seed)
            if args.out:
                with open(args.out, "w", encoding="utf-8") as fh:
                    _write_csv(samples, fh)
            else:
                _write_csv(samples, sys.stdout)
        elif args.cmd == "score-folder":
            key = os.environ.get(args.key_env)
            if not key:
                print(f"environment variable {args.key_env} is not set", file=sys.stderr)
                return 2
            scored, skipped = hubmod.score_folder(args.bona_fide_dir, args.attack_dir, args.hub, key, args.out, args.delay)
            print(f"scored {scored}, skipped {skipped} -> {args.out}")
            return 0 if scored else 1
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
