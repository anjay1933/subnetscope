"""Deterministic sample-data generator + incentive-mechanism stress tests.

Lets subnet teams test their incentive design locally before mainnet:
inject weight-copying validators, Sybil miner splits, and whale
concentration, then check whether SubnetScope detectors catch them.
"""
from __future__ import annotations

import copy
import random

from .core import analyze, parse_snapshot


def generate_snapshot(seed=42, n_miners=64, n_validators=8, netuid=1):
    rng = random.Random(seed)
    neurons = []
    # miners: log-normal quality -> incentive
    quality = [rng.lognormvariate(0, 0.7) for _ in range(n_miners)]
    total_q = sum(quality)
    for i in range(n_miners):
        inc = quality[i] / total_q * 0.82  # 82% to miners
        neurons.append({
            "uid": i, "hotkey": f"5Miner{i:03d}", "stake": round(rng.uniform(0, 50), 2),
            "incentive": round(inc, 6),
            "emission": round(inc * 7200 * rng.uniform(0.97, 1.03), 3),
            "trust": round(min(1, quality[i] / 2), 3),
            "consensus": round(min(1, quality[i] / 2.2), 3),
            "validator_trust": 0, "dividends": 0, "is_validator": False,
            "weights": {},
        })
    # validators: stake-weighted, weights ~ miner quality + noise
    for v in range(n_validators):
        uid = n_miners + v
        weights = {}
        for i in range(n_miners):
            if rng.random() < 0.45:  # each validator scores a subset
                continue
            w = quality[i] * rng.lognormvariate(0, 0.55)
            weights[str(i)] = round(w, 5)
        s = sum(weights.values())
        weights = {k: round(val / s, 6) for k, val in weights.items()}
        neurons.append({
            "uid": uid, "hotkey": f"5Validator{v:03d}",
            "stake": round(rng.uniform(5000, 60000), 2),
            "incentive": 0, "emission": round(rng.uniform(40, 160), 3),
            "trust": 0, "consensus": 0,
            "validator_trust": round(rng.uniform(0.85, 1.0), 3),
            "dividends": round(rng.uniform(40, 160), 3),
            "is_validator": True, "weights": weights,
        })
    return {"netuid": netuid, "block": 5_000_000, "name": f"SN{netuid}-sample",
            "neurons": neurons}


def inject_weight_copy(snapshot, src_validator_uid=None):
    """Make the last validator copy another validator's weights exactly."""
    snap = copy.deepcopy(snapshot)
    vals = [n for n in snap["neurons"] if n["is_validator"]]
    src = vals[0] if src_validator_uid is None else next(
        n for n in vals if n["uid"] == src_validator_uid)
    dst = vals[-1]
    dst["weights"] = copy.deepcopy(src["weights"])
    return snap, {"attack": "weight_copy", "src": src["uid"], "dst": dst["uid"]}


def inject_sybil_split(snapshot, n_sybils=6):
    """Split the top miner into n identical Sybil identities."""
    snap = copy.deepcopy(snapshot)
    miners = [n for n in snap["neurons"] if not n["is_validator"]]
    top = max(miners, key=lambda n: n["incentive"])
    share = top["incentive"] / n_sybils
    next_uid = max(n["uid"] for n in snap["neurons"]) + 1
    sybil_uids = []
    # validators that supported the top miner now support every sybil equally
    supporters = [v for v in snap["neurons"]
                  if v["is_validator"] and str(top["uid"]) in v["weights"]]
    for k in range(n_sybils):
        uid = top["uid"] if k == 0 else next_uid + k - 1
        sybil_uids.append(uid)
        if k == 0:
            top["incentive"] = round(share, 6)
            top["emission"] = round(share * 7200, 3)
        else:
            snap["neurons"].append({
                "uid": uid, "hotkey": f"5Sybil{k:03d}", "stake": 0,
                "incentive": round(share, 6), "emission": round(share * 7200, 3),
                "trust": top["trust"], "consensus": top["consensus"],
                "validator_trust": 0, "dividends": 0, "is_validator": False,
                "weights": {},
            })
            for v in supporters:
                v["weights"][str(uid)] = v["weights"][str(top["uid"])] / n_sybils
    for v in supporters:
        v["weights"][str(top["uid"])] /= n_sybils
    return snap, {"attack": "sybil_split", "uids": sybil_uids}


def inject_whale(snapshot, share=0.55):
    """Give one miner a dominant share of incentive."""
    snap = copy.deepcopy(snapshot)
    miners = [n for n in snap["neurons"] if not n["is_validator"]]
    top = max(miners, key=lambda n: n["incentive"])
    rest = sum(n["incentive"] for n in miners) - top["incentive"]
    scale = (0.82 * (1 - share)) / rest if rest else 0
    for n in miners:
        n["incentive"] = round(0.82 * share if n is top else n["incentive"] * scale, 6)
        n["emission"] = round(n["incentive"] * 7200, 3)
    return snap, {"attack": "whale", "uid": top["uid"], "share": share}


SCENARIOS = {"weight_copy": inject_weight_copy,
             "sybil_split": inject_sybil_split,
             "whale": inject_whale}


def stress_test(snapshot):
    """Run baseline + every attack scenario; report detection + health delta."""
    meta, neurons = parse_snapshot(snapshot)
    baseline = analyze(meta, neurons)
    results = {"baseline_health": baseline["health"]}
    for name, fn in SCENARIOS.items():
        attacked, info = fn(snapshot)
        m2, n2 = parse_snapshot(attacked)
        report = analyze(m2, n2)
        detected = bool(
            (name == "weight_copy" and report["anomalies"]["weight_copy_pairs"]) or
            (name == "sybil_split" and report["anomalies"]["sybil_clusters"]) or
            (name == "whale" and report["metrics"]["top1_incentive_share"] > 0.4))
        results[name] = {
            "injected": info, "detected": detected,
            "health": report["health"],
            "health_delta": round(report["health"]["score"] - baseline["health"]["score"], 1),
        }
    return results
