"""Taostats live-data adapter (Bittensor explorer API, v1).

Verified against the public OpenAPI spec at
https://api.taostats.io/openapi.json on 2026-12-19:
  GET /v1/subnets/metagraph?netuid=N&page=&limit=   (per-neuron snapshot)
  GET /v1/validators/weights?netuid=N&page=&limit=  (validator weights)
Every request needs an API key in the `Authorization` header (no Bearer
prefix). A free key is available from https://taostats.io/pro/api-keys
(sign-up required). Without a key the API returns HTTP 401
"Authorization Token is missing" — probed 2026-12-19. The retired
/api/.../v1 endpoints return HTTP 410; this adapter uses /v1 only.

Honest status: conversion + pagination are unit-tested against a
fixture shaped exactly like the published spec. A live end-to-end fetch
has NOT been run yet because it needs a personal API key; set
TAOSTATS_API_KEY and run `python3 -m subnetscope fetch --netuid 1`.

Field notes from the spec: stake/emission are RAO decimal strings
(1 TAO/alpha = 1e9 RAO); incentive/consensus/validator_trust/dividends
are normalised 0..1 strings. There is no per-neuron `trust` field in
the v1 metagraph response, so trust is left 0 for live snapshots.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.taostats.io"
RAO = 1_000_000_000


class TaostatsError(RuntimeError):
    pass


def _get(path: str, params: dict, api_key: str, opener=None, timeout=30):
    url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(
        url, headers={"Authorization": api_key, "Accept": "application/json"})
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise TaostatsError(f"Taostats HTTP {exc.code} for {path}: {body}") from exc
    except urllib.error.URLError as exc:
        raise TaostatsError(f"Taostats request failed for {path}: {exc}") from exc


def _paged(path: str, params: dict, api_key: str, opener=None,
           limit: int = 200, max_pages: int = 20) -> list:
    rows, page = [], 1
    while page <= max_pages:
        data = _get(path, {**params, "page": page, "limit": limit},
                    api_key, opener=opener)
        batch = data.get("data") or []
        rows.extend(batch)
        pagination = data.get("pagination") or {}
        if not batch or pagination.get("next_page") is None:
            break
        page = int(pagination["next_page"])
    return rows


def _rao(value) -> float:
    try:
        return float(value) / RAO
    except (TypeError, ValueError):
        return 0.0


def _num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def row_to_neuron(row: dict) -> dict:
    """One /v1/subnets/metagraph row -> SubnetScope neuron dict."""
    return {
        "uid": int(row.get("uid", 0)),
        "hotkey": row.get("hotkey", ""),
        "coldkey": row.get("coldkey", ""),
        "stake": round(_rao(row.get("total_alpha_stake")), 6),
        "incentive": _num(row.get("incentive")),
        "emission": round(_rao(row.get("emission")), 6),
        "trust": 0.0,  # not present in the v1 metagraph response
        "consensus": _num(row.get("consensus")),
        "validator_trust": _num(row.get("validator_trust")),
        "dividends": _num(row.get("dividends")),
        "is_validator": bool(row.get("validator_permit", False)),
        "weights": {},
        "active": bool(row.get("active", True)),
        "in_danger": bool(row.get("in_danger", False)),
        "is_immune": bool(row.get("is_immune", False)),
        "updated": row.get("updated"),
        "registered_at_block": row.get("registered_at_block"),
    }


def normalise_weights(raw) -> dict:
    """Validator weights arrive as a dict {uid: w}, a list indexed by
    uid, or a list of {uid, weight} objects depending on API version;
    accept all three."""
    out = {}
    if isinstance(raw, dict):
        items = raw.items()
        for uid, w in items:
            if _num(w) > 0:
                out[str(int(uid))] = _num(w)
    elif isinstance(raw, list):
        for i, entry in enumerate(raw):
            if isinstance(entry, dict):
                uid = entry.get("uid", i)
                w = entry.get("weight", entry.get("value", 0))
            else:
                uid, w = i, entry
            if _num(w) > 0:
                out[str(int(uid))] = _num(w)
    return out


def rows_to_snapshot(rows: list, netuid: int, weight_rows: list | None = None) -> dict:
    neurons = [row_to_neuron(r) for r in rows]
    if weight_rows:
        by_uid = {n["uid"]: n for n in neurons}
        for wr in weight_rows:
            target = by_uid.get(int(wr.get("uid", -1)))
            if target is not None:
                target["weights"] = normalise_weights(wr.get("weights"))
    block = max((int(r.get("block_number", 0)) for r in rows), default=0)
    return {"netuid": netuid, "block": block,
            "name": f"SN{netuid}-taostats", "source": "taostats-v1",
            "neurons": neurons}


def fetch_snapshot(netuid: int, api_key: str | None = None,
                   with_weights: bool = True, opener=None) -> dict:
    """Fetch a live metagraph snapshot for one subnet.

    Raises TaostatsError with setup instructions when no key is set —
    the API has no keyless tier (HTTP 401, verified 2026-12-19)."""
    key = api_key or os.environ.get("TAOSTATS_API_KEY", "")
    if not key:
        raise TaostatsError(
            "TAOSTATS_API_KEY is not set. The Taostats API requires a "
            "(free) API key: sign up at https://taostats.io/pro/api-keys, "
            "then `export TAOSTATS_API_KEY=<your key>`. "
            "Offline analysis needs no key: python3 -m subnetscope demo")
    rows = _paged("/v1/subnets/metagraph", {"netuid": netuid}, key, opener=opener)
    if not rows:
        raise TaostatsError(f"Taostats returned no neurons for netuid={netuid}")
    weight_rows = (_paged("/v1/validators/weights", {"netuid": netuid},
                          key, opener=opener) if with_weights else None)
    return rows_to_snapshot(rows, netuid, weight_rows)
