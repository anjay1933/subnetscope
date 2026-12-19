# SubnetScope

**Bittensor subnet health & incentive-anomaly toolkit** — Track 2 (Tools &
Infrastructure), 2026 Bittensor Global Hackathon.

Subnet owners and validators currently eyeball dashboards to answer basic
questions: *Is emission concentrating? Is a validator copying weights? Did a
miner split into Sybils? Is our incentive mechanism gameable?* SubnetScope
turns a metagraph snapshot into a single health score with named deductions,
concrete anomaly evidence, and a local stress-test harness that injects
attacks into your incentive design **before** mainnet — no chain access, no
API key, no dependencies (Python 3.10+ standard library only).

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
(`{uid: weight}` dict or list). Exporting from a live metagraph with the
Bittensor SDK is a ~15-line script; SubnetScope deliberately stays
dependency-free and offline so it runs anywhere, including CI.

## Project layout

```
subnetscope/
  core.py       metrics, anomaly detectors, health score
  simulate.py   deterministic sample generator + attack injection + stress test
  report.py     self-contained HTML dashboard (no external assets)
  cli.py        sample / analyze / stress / demo commands
tests/          10 unit tests (metrics, detectors, pipeline, HTML)
examples/       sample.json + report.html (generated)
PITCH.md        hackathon pitch / go-to-market summary
```

## Honest status

Prototype built during the hackathon. Working today: offline analysis,
anomaly detection, stress tests, HTML dashboard, tests. Not yet: live chain
fetching (needs Bittensor SDK / Taostats key — planned adapter), historical
time-series, alerting webhooks. Sample data is synthetic and labelled as
such; no live-subnet claims are made.

## License

MIT
