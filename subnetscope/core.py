"""Core analytics for SubnetScope.

Input snapshot format (JSON):
{
  "netuid": 1,
  "block": 1234567,
  "neurons": [
    {"uid": 0, "hotkey": "5...", "stake": 1000.0, "incentive": 0.02,
     "emission": 12.5, "trust": 0.9, "consensus": 0.8,
     "validator_trust": 0.95, "dividends": 3.1, "is_validator": true,
     "weights": {"1": 0.5, "2": 0.5}}
  ]
}
All fields except uid are optional; missing values default to 0.
Weights may be a dict {uid: weight} or a list indexed by uid.
"""
from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field


def _f(v, default=0.0):
    try:
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


@dataclass
class Neuron:
    uid: int
    hotkey: str = ""
    stake: float = 0.0
    incentive: float = 0.0
    emission: float = 0.0
    trust: float = 0.0
    consensus: float = 0.0
    validator_trust: float = 0.0
    dividends: float = 0.0
    is_validator: bool = False
    weights: dict = field(default_factory=dict)  # uid -> weight


def parse_snapshot(data: dict) -> tuple[dict, list[Neuron]]:
    meta = {"netuid": data.get("netuid"), "block": data.get("block"),
            "name": data.get("name", "")}
    neurons = []
    for raw in data.get("neurons", []):
        w = raw.get("weights") or {}
        if isinstance(w, list):
            weights = {i: _f(v) for i, v in enumerate(w) if _f(v) > 0}
        else:
            weights = {int(k): _f(v) for k, v in w.items() if _f(v) > 0}
        neurons.append(Neuron(
            uid=int(raw.get("uid", len(neurons))),
            hotkey=str(raw.get("hotkey", "")),
            stake=_f(raw.get("stake")), incentive=_f(raw.get("incentive")),
            emission=_f(raw.get("emission")), trust=_f(raw.get("trust")),
            consensus=_f(raw.get("consensus")),
            validator_trust=_f(raw.get("validator_trust")),
            dividends=_f(raw.get("dividends")),
            is_validator=bool(raw.get("is_validator", raw.get("validator_permit", False))),
            weights=weights,
        ))
    return meta, neurons


def load_snapshot(path: str) -> tuple[dict, list[Neuron]]:
    with open(path, encoding="utf-8") as fh:
        return parse_snapshot(json.load(fh))


# ---------- distribution metrics ----------

def gini(values: list[float]) -> float:
    """Gini coefficient in [0,1]; 0 = perfectly equal."""
    vals = sorted(v for v in values if v > 0)
    n = len(vals)
    if n == 0:
        return 0.0
    total = sum(vals)
    if total == 0:
        return 0.0
    cum = sum((i + 1) * v for i, v in enumerate(vals))
    return (2 * cum) / (n * total) - (n + 1) / n


def hhi(values: list[float]) -> float:
    """Herfindahl-Hirschman Index of shares, in [0,1]."""
    total = sum(values)
    if total <= 0:
        return 0.0
    return sum((v / total) ** 2 for v in values)


def top_share(values: list[float], k: int) -> float:
    total = sum(values)
    if total <= 0:
        return 0.0
    return sum(sorted(values, reverse=True)[:k]) / total


def cosine(a: dict, b: dict) -> float:
    keys = set(a) | set(b)
    if not keys:
        return 0.0
    dot = sum(a.get(k, 0.0) * b.get(k, 0.0) for k in keys)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


# ---------- anomaly detectors ----------

def weight_copy_pairs(neurons, threshold=0.98):
    """Validator pairs whose weight vectors are near-identical (copying)."""
    vals = [n for n in neurons if n.is_validator and n.weights]
    pairs = []
    for i in range(len(vals)):
        for j in range(i + 1, len(vals)):
            sim = cosine(vals[i].weights, vals[j].weights)
            if sim >= threshold:
                pairs.append({"a": vals[i].uid, "b": vals[j].uid,
                              "similarity": round(sim, 4)})
    return sorted(pairs, key=lambda p: -p["similarity"])


def emission_outliers(neurons, z=2.5):
    """Miners whose emission-per-incentive ratio is a statistical outlier."""
    ratios = []
    for n in neurons:
        if not n.is_validator and n.incentive > 0:
            ratios.append((n.uid, n.emission / n.incentive))
    if len(ratios) < 5:
        return []
    vals = [r for _, r in ratios]
    mu, sd = statistics.mean(vals), statistics.pstdev(vals)
    if sd == 0:
        return []
    med = statistics.median(vals)
    return [{"uid": uid, "ratio": round(r, 3), "z": round((r - mu) / sd, 2)}
            for uid, r in ratios
            if abs((r - mu) / sd) >= z and med > 0 and abs(r / med - 1) > 0.2]


def sybil_clusters(neurons, sim_threshold=0.95):
    """Groups of miners receiving near-identical weight patterns from the
    same validators with near-identical incentive — a Sybil-split signal.
    Simplified: cluster miners by (rounded incentive, set of validators
    that weight them)."""
    supporters = {}
    for v in neurons:
        if v.is_validator:
            for uid, w in v.weights.items():
                if w > 0:
                    supporters.setdefault(uid, set()).add(v.uid)
    groups = {}
    for n in neurons:
        if n.is_validator or n.incentive <= 0:
            continue
        key = (round(n.incentive, 6), frozenset(supporters.get(n.uid, set())))
        if len(key[1]) >= 1:
            groups.setdefault(key, []).append(n.uid)
    return [{"uids": sorted(uids), "incentive_each": key[0],
             "shared_validators": sorted(key[1])}
            for key, uids in groups.items() if len(uids) >= 3]


def analyze(meta, neurons) -> dict:
    miners = [n for n in neurons if not n.is_validator]
    validators = [n for n in neurons if n.is_validator]
    incentives = [n.incentive for n in miners]
    emissions = [n.emission for n in neurons]
    stakes = [n.stake for n in neurons]
    active = [n for n in miners if n.incentive > 0]
    copy_pairs = weight_copy_pairs(neurons)
    outliers = emission_outliers(neurons)
    sybils = sybil_clusters(neurons)

    m = {
        "neurons": len(neurons), "miners": len(miners),
        "validators": len(validators), "active_miners": len(active),
        "zero_incentive_miners": len(miners) - len(active),
        "total_emission": round(sum(emissions), 4),
        "total_stake": round(sum(stakes), 2),
        "incentive_gini": round(gini(incentives), 4),
        "emission_hhi": round(hhi(emissions), 4),
        "stake_hhi": round(hhi(stakes), 4),
        "top1_incentive_share": round(top_share(incentives, 1), 4),
        "top10_incentive_share": round(top_share(incentives, 10), 4),
        "avg_trust": round(statistics.mean([n.trust for n in miners]), 4) if miners else 0,
        "avg_consensus": round(statistics.mean([n.consensus for n in miners]), 4) if miners else 0,
    }

    # Health score: start 100, deduct for concentration / anomalies / inactivity.
    score = 100.0
    reasons = []
    if m["incentive_gini"] > 0.7:
        d = (m["incentive_gini"] - 0.7) * 60
        score -= d; reasons.append(f"high incentive inequality (Gini {m['incentive_gini']}) -{d:.1f}")
    if m["top10_incentive_share"] > 0.6:
        d = (m["top10_incentive_share"] - 0.6) * 50
        score -= d; reasons.append(f"top-10 miners take {m['top10_incentive_share']:.0%} of incentive -{d:.1f}")
    if copy_pairs:
        d = min(25, len(copy_pairs) * 8)
        score -= d; reasons.append(f"{len(copy_pairs)} weight-copying validator pair(s) -{d:.1f}")
    if sybils:
        d = min(20, len(sybils) * 7)
        score -= d; reasons.append(f"{len(sybils)} possible Sybil cluster(s) -{d:.1f}")
    if outliers:
        d = min(10, len(outliers) * 3)
        score -= d; reasons.append(f"{len(outliers)} emission outlier(s) -{d:.1f}")
    if miners and m["zero_incentive_miners"] / len(miners) > 0.4:
        d = 10
        score -= d; reasons.append(f"{m['zero_incentive_miners']} miners earn zero incentive -{d:.1f}")
    score = max(0.0, round(score, 1))
    grade = ("A" if score >= 85 else "B" if score >= 70 else
             "C" if score >= 55 else "D" if score >= 40 else "F")

    top_miners = sorted(miners, key=lambda n: -n.incentive)[:10]
    return {
        "meta": meta, "metrics": m,
        "health": {"score": score, "grade": grade, "deductions": reasons},
        "anomalies": {"weight_copy_pairs": copy_pairs,
                      "emission_outliers": outliers,
                      "sybil_clusters": sybils},
        "top_miners": [{"uid": n.uid, "incentive": round(n.incentive, 5),
                        "emission": round(n.emission, 3),
                        "trust": round(n.trust, 3)} for n in top_miners],
    }
