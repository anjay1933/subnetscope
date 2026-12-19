# SubnetScope — Pitch (Track 2: Tools & Infrastructure)

## Problem
Every subnet team must answer: is emission concentrating, is a validator
copying weights, did a miner Sybil-split, and is our incentive mechanism
gameable? Today that's manual dashboard-eyeballing — slow, inconsistent,
and only *after* rewards have already leaked.

## Product
SubnetScope turns any metagraph snapshot into:
1. **A health score (0–100, A–F)** with every deduction named — Gini/HHI
   concentration, top-10 share, inactive miners.
2. **Anomaly evidence** — weight-copying validator pairs (cosine ≥ 0.98),
   Sybil clusters, emission outliers, stale validators, coldkey
   concentration, deregistration risk.
3. **A pre-mainnet stress harness** — inject weight-copy, Sybil-split, and
   whale attacks into your incentive design locally and verify your
   mechanism (and our detectors) catch them, in CI, before deployment.
4. **Live fetch + snapshot diff** — Taostats v1 adapter (free API key)
   pulls any subnet's metagraph + validator weights; `compare` diffs two
   snapshots (health delta, biggest incentive movers, UID churn).
5. **A shareable HTML dashboard** — one self-contained file, no server.

Zero dependencies, deterministic, offline-first. Runs on a laptop or in CI.
Honest status: adapter conversion/pagination are unit-tested against a
spec-shaped fixture; a live fetch still needs a personal free API key to
verify end-to-end — we do not claim live-subnet results we have not run.

## Why Bittensor / why now
Subnet count and emissions keep growing; incentive gaming (weight copying,
Sybil splits) is the known failure mode of distributed-competition networks.
Tooling that makes mechanism robustness *testable* raises the floor for
every subnet — exactly Track 2's monitoring + testing-framework brief.

## Users & go-to-market
- **Subnet owners** tuning incentive mechanisms (primary).
- **Validators** auditing peers and their own weight-setting.
- **Miners / delegators** comparing subnet health before staking.
Distribution: open-source core (MIT) → GitHub + Bittensor Discord/X,
subnet-team outreach, HackQuest demo. Monetization later: hosted
multi-subnet monitoring, historical alerts (webhook/Telegram), API —
freemium for teams, free for single-subnet CLI use. No token, no emissions
dependence.

## Roadmap
1. Hackathon: offline analyzer + detectors + stress harness + dashboard ✅
2. Taostats v1 adapter + snapshot diff ✅ (live verification pending API key)
3. Scheduled snapshots, time-series health history + anomaly alerts
4. Hosted multi-subnet dashboard + API

## Demo script (2 min)
`python3 -m subnetscope demo --html report.html` → healthy subnet scores
100/A → inject 3 attacks → each detected (92.0 / 93.0 / 94.7), health drops
with named reasons → `fetch --netuid N` for a live subnet (free Taostats
key) → `compare` two snapshots to name the biggest incentive mover.
