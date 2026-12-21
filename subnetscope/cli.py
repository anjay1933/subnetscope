"""SubnetScope CLI.

Usage:
  python -m subnetscope sample --out examples/sample.json
  python -m subnetscope analyze examples/sample.json [--html report.html]
  python -m subnetscope stress  examples/sample.json
  python -m subnetscope demo    [--html report.html]   # sample + analyze + stress
"""
from __future__ import annotations

import argparse
import json
import sys

from .core import analyze, compare_snapshots, load_snapshot, parse_snapshot
from .report import render_html
from .simulate import generate_snapshot, stress_test


def _print_report(report):
    m, h, a = report["metrics"], report["health"], report["anomalies"]
    print(f"Subnet {report['meta'].get('name') or ''} "
          f"(netuid={report['meta'].get('netuid')}, block={report['meta'].get('block')})")
    print(f"Health: {h['score']}/100  grade {h['grade']}")
    for d in h["deductions"]:
        print(f"  - {d}")
    print(f"Neurons {m['neurons']} | miners {m['miners']} "
          f"(active {m['active_miners']}) | validators {m['validators']}")
    print(f"Incentive Gini {m['incentive_gini']} | emission HHI {m['emission_hhi']} "
          f"| top10 share {m['top10_incentive_share']:.1%}")
    print(f"Anomalies: weight-copy pairs={len(a['weight_copy_pairs'])} "
          f"emission outliers={len(a['emission_outliers'])} "
          f"sybil clusters={len(a['sybil_clusters'])} "
          f"stale validators={len(a['stale_validators'])} "
          f"coldkey clusters={len(a['coldkey_concentration'])} "
          f"in-danger miners={len(a['deregistration_risk']['in_danger_uids'])}")
    if a["weight_copy_pairs"]:
        print(f"  weight-copy: {a['weight_copy_pairs']}")
    if a["sybil_clusters"]:
        print(f"  sybil: {a['sybil_clusters']}")
    for r in report.get("recommendations",[]): print(f"  -> {r}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="subnetscope", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sample", help="generate a deterministic sample snapshot")
    s.add_argument("--out", default="examples/sample.json")
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--miners", type=int, default=64)
    s.add_argument("--validators", type=int, default=8)

    a = sub.add_parser("analyze", help="analyze a snapshot JSON")
    a.add_argument("snapshot")
    a.add_argument("--html", help="also write an HTML dashboard to this path")
    a.add_argument("--json", action="store_true", help="print full JSON report")
    a.add_argument("--fail-under", type=float, help="CI gate: exit 3 if health score below this")

    t = sub.add_parser("stress", help="run incentive-mechanism stress tests")
    t.add_argument("snapshot")

    d = sub.add_parser("demo", help="sample + analyze + stress in one go")
    d.add_argument("--html", help="write HTML dashboard to this path")
    d.add_argument("--seed", type=int, default=42)

    f = sub.add_parser("fetch", help="fetch live snapshot from Taostats (needs TAOSTATS_API_KEY)")
    f.add_argument("--netuid", type=int, required=True)
    f.add_argument("--out", help="also save the raw snapshot JSON here")
    f.add_argument("--html", help="also write an HTML dashboard to this path")
    f.add_argument("--no-weights", action="store_true",
                   help="skip validator weights (faster; disables copy/Sybil detectors)")

    c = sub.add_parser("compare", help="diff two snapshots: health, movers, churn")
    c.add_argument("old")
    c.add_argument("new")

    args = p.parse_args(argv)

    if args.cmd == "sample":
        snap = generate_snapshot(seed=args.seed, n_miners=args.miners,
                                 n_validators=args.validators)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, indent=2)
        print(f"Wrote {args.out} ({len(snap['neurons'])} neurons)")
        return 0

    if args.cmd == "analyze":
        meta, neurons = load_snapshot(args.snapshot)
        report = analyze(meta, neurons)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_report(report)
        if args.html:
            with open(args.html, "w", encoding="utf-8") as fh:
                fh.write(render_html(report))
            print(f"Dashboard: {args.html}")
        if args.fail_under is not None and report["health"]["score"] < args.fail_under:
            print(f"CI gate FAILED: health {report['health']['score']} < {args.fail_under}", file=sys.stderr)
            return 3
        return 0

    if args.cmd == "stress":
        with open(args.snapshot, encoding="utf-8") as fh:
            snap = json.load(fh)
        print(json.dumps(stress_test(snap), indent=2))
        return 0

    if args.cmd == "demo":
        snap = generate_snapshot(seed=args.seed)
        meta, neurons = parse_snapshot(snap)
        report = analyze(meta, neurons)
        _print_report(report)
        print("\nStress tests (inject attack -> detected?):")
        for name, res in stress_test(snap).items():
            if name == "baseline_health":
                continue
            print(f"  {name}: detected={res['detected']} "
                  f"health {res['health']['score']} ({res['health_delta']:+})")
        if args.html:
            with open(args.html, "w", encoding="utf-8") as fh:
                fh.write(render_html(report))
            print(f"\nDashboard: {args.html}")
        return 0

    if args.cmd == "fetch":
        from .taostats import TaostatsError, fetch_snapshot
        try:
            snap = fetch_snapshot(args.netuid, with_weights=not args.no_weights)
        except TaostatsError as exc:
            print(f"fetch failed: {exc}", file=sys.stderr)
            return 2
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                json.dump(snap, fh, indent=2)
            print(f"Wrote {args.out} ({len(snap['neurons'])} neurons, "
                  f"block {snap['block']})")
        meta, neurons = parse_snapshot(snap)
        report = analyze(meta, neurons)
        _print_report(report)
        if args.html:
            with open(args.html, "w", encoding="utf-8") as fh:
                fh.write(render_html(report))
            print(f"Dashboard: {args.html}")
        return 0

    if args.cmd == "compare":
        with open(args.old, encoding="utf-8") as fh:
            old = json.load(fh)
        with open(args.new, encoding="utf-8") as fh:
            new = json.load(fh)
        print(json.dumps(compare_snapshots(old, new), indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
