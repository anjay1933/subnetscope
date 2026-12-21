# SubnetScope

**Bittensor subnet health & incentive-anomaly toolkit** — Track 2 (Tools &
Infrastructure), 2026 Bittensor Global Hackathon.

Subnet owners and validators currently eyeball dashboards to answer basic
questions: *Is emission concentrating? Is a validator copying weights? Did a
miner split into Sybils? Is our incentive mechanism gameable?* SubnetScope
turns a metagraph snapshot into a single health score with named deductions,
concrete anomaly evidence, and a local stress-test harness that injects
attacks into your incentive design **before** mainnet. Offline analysis needs
no chain access and no API key; an optional Taostats adapter fetches live
subnets with a free API key. No dependencies (Python 3.10+ standard library
only).

## Quick start

```bash
git clone <this-repo> && cd bittensor-hackathon

# 1) One-command demo: generate sample subnet, analyze it, stress-test it
python3 -m subnetscope demo --html examples/report.html
# open examples/report.html in a browser

# 2) Analyze your own snapshot
python3 -m subnetscope sample --out examples/sample.json   # or bring your own
python3 -m subnetscope analyze examples/sample.json --html report.html
python3 -m subnetscope analyze examples/sample.json --json

# 3) Stress-test an incentive design (inject attacks, check detection)
python3 -m subnetscope stress examples/sample.json

# 4) Live snapshot via Taostats (free key: https://taostats.io/pro/api-keys)
export TAOSTATS_API_KEY=<your key>
python3 -m subnetscope fetch --netuid 1 --out snap.json --html report.html

# 5) Diff two snapshots over time (health, incentive movers, UID churn)
python3 -m subnetscope compare yesterday.json today.json

# Tests
python3 -m unittest discover -s tests -v
```

Demo output (deterministic sample, seed 42):

```
Health: 100.0/100  grade A
Neurons 72 | miners 64 (active 64) | validators 8
Incentive Gini 0.3939 | emission HHI 0.0211 | top10 share 38.5%
Anomalies: weight-copy pairs=0 emission outliers=0 sybil clusters=0

Stress tests (inject attack -> detected?):
  weight_copy: detected=True health 92.0 (-8.0)
  sybil_split: detected=True health 93.0 (-7.0)
  whale:       detected=True health 94.7 (-5.3)
```

## What it computes

| Area | Metrics / detectors |
|---|---|
| Concentration | Incentive Gini, emission HHI, stake HHI, top-1 / top-10 incentive share |
| Activity | Active vs zero-incentive miners, avg trust / consensus |
| Weight copying | Cosine similarity ≥ 0.98 between validator weight vectors |
| Sybil split | ≥3 miners, identical incentive, identical supporting-validator set |
| Emission anomalies | Emission-per-incentive ratio outliers (z ≥ 2.5 **and** >20% from median) |
| Stale validators | Permit holders with no weight update for >1000 blocks (live data) |
| Coldkey concentration | One coldkey behind ≥3 miner UIDs / >30% of miner incentive |
| Deregistration risk | `in_danger` miners + zero-incentive, non-immune miners |
| Snapshot diff | `compare`: health delta, top incentive movers, new/gone UIDs |
| Health score | 0–100, grade A–F, every deduction named with its point cost |

## Stress tests (testing-framework angle)

`stress` injects three attacks into a snapshot and verifies detection +
health-score impact: **weight-copy** (a validator clones another's weights),
**sybil_split** (top miner splits into 6 identical identities), **whale**
(one miner takes 55% of incentive). Subnet teams can run this against their
own mechanism parameters in CI before deploying incentive changes.

## Input format

Any JSON snapshot with a `neurons` list (see `examples/sample.json`):
`uid`, `hotkey`, `stake`, `incentive`, `emission`, `trust`, `consensus`,
`validator_trust`, `dividends`, `is_validator`, and `weights`
(`{uid: weight}` dict or list), plus optional live fields `coldkey`,
`updated`, `active`, `in_danger`, `is_immune`, `registered_at_block`.
`fetch` builds exactly this format from the Taostats v1 API
(`/v1/subnets/metagraph` + `/v1/validators/weights`, spec verified
2026-12-19); RAO amounts are converted to alpha/TAO units. The API has
no keyless tier (HTTP 401 without a key, probed 2026-12-19) and the
retired `/api/...` endpoints return HTTP 410, so the adapter targets
`/v1` only. Note: the v1 metagraph response has no per-neuron `trust`
field, so trust is 0 for live snapshots.

## Project layout

```
subnetscope/
  core.py       metrics, anomaly detectors, health score, snapshot diff
  simulate.py   deterministic sample generator + attack injection + stress test
  taostats.py   Taostats v1 live adapter (free API key required)
  report.py     self-contained HTML dashboard (no external assets)
  cli.py        sample / analyze / stress / demo / fetch / compare commands
tests/          18 unit tests (metrics, detectors, pipeline, HTML, adapter, diff)
examples/       sample.json, report.html, taostats-fixture.json, screenshots/
PITCH.md        hackathon pitch / go-to-market summary
```

## Honest status

Prototype built during the hackathon. Working today: offline analysis,
6 anomaly detectors, stress tests, snapshot diff, HTML dashboard, 18 tests,
and a Taostats v1 adapter whose conversion/pagination are unit-tested
against a fixture shaped like the published API spec
(`examples/taostats-fixture.json`, synthetic values, labelled as such).
Not yet verified: a live end-to-end `fetch`, because it needs a personal
(free) Taostats API key — with a key set, the command above is the test.
Not yet built: scheduled snapshots / time-series storage, alerting
webhooks. Sample data is synthetic and labelled as such; no live-subnet
health claims are made.

## License

MIT

## v3 (2026-12-21)
- Actionable `recommendations[]` in every report (copy/Sybil/stale/coldkey/concentration).
- Validator stake concentration metrics (`validator_stake_hhi`, top validator share).
- CI gate: `python3 -m subnetscope analyze snap.json --fail-under 70` (exit 3 below threshold) + GitHub Actions workflow running tests, demo, and gate on every push.
