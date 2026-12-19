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
   Sybil clusters, emission outliers.
3. **A pre-mainnet stress harness** — inject weight-copy, Sybil-split, and
   whale attacks into your incentive design locally and verify your
   mechanism (and our detectors) catch them, in CI, before deployment.
4. **A shareable HTML dashboard** — one self-contained file, no server.

Zero dependencies, offline, deterministic. Runs on a laptop or in CI.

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
2. Live adapter (Bittensor SDK metagraph export / Taostats), scheduled snapshots
3. Time-series health history + anomaly alerts
4. Hosted multi-subnet dashboard + API

## Demo script (2 min)
`python3 -m subnetscope demo --html report.html` → healthy subnet scores
100/A → inject 3 attacks → each detected, health drops with named reasons →
open dashboard. Then analyze a real exported snapshot the same way.
