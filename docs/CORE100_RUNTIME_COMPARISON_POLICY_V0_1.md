# Core100 weekly comparison: runtime policy V0.1

Prepared 2026-12-22. Effective only after merge to `main`. [Policy](../config/core100_runtime_comparison_policy_v0_1.json) · [receipt](../research/receipts/2026-12-22-core100-runtime-comparison-policy-v0-1.json)

## What was wrong

Every weekly comparison from October 4 to December 20 ended in `RUNTIME_CHANGED`. The earlier reviews could not name the changed field because the logs print only a fingerprint. This review rebuilt the runtime manifests on GitHub runners ([probe run](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/51010923327), no secrets and no R2) and searched image and kernel versions until the published fingerprint was reproduced exactly. A match identifies the complete manifest.

| Run | Fields that differ from the September 25 baseline |
| --- | --- |
| [October 4](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/37196295102), first failure | Runner image build number only |
| [October 11](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/38133876953) and [October 18](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/39113639285) | Image build number and Python 3.13.15 to 3.13.16 |
| November 8 to [December 20](https://github.com/qookey109-pixel/crypto-autopilot/actions/runs/50612699098) | Image build, kernel, Ubuntu 24.04 to 26.04, glibc 2.39 to 2.43, Python 3.13.18 and its bundled pip |

The October 25 and November 1 manifests were not reproduced, so their exact fields remain unknown. All twelve failed runs reported the same dataset and runtime-guard fingerprints as the baseline.

## Policy

- The workflow pins `ubuntu-24.04` and Python `3.13.15`, the baseline's values. `ubuntu-latest` and `3.13` moved on their own.
- Two provenance values may differ: `runner_image.version` and the kernel `release`. GitHub changes them without notice and offers no pin.
- Python build, compiler string, glibc, OS family, architecture, every installed distribution, every tracked source file and the dataset stay exact. glibc and Python stay strict because they can change floating-point results.
- A tolerated difference passes only if substituting the two baseline values reproduces the baseline experiment fingerprint.
- The baseline itself is pinned by run, contract, receipt and fingerprints. A replaced baseline returns `BASELINE_CHANGED`.
- A failed report now lists each changed field with both versions, and names a dataset change even when the runtime also changed.

The [entrypoint](../scripts/compare_core100_training_baseline_v0_5.py) only compares. The consumed bootstrap input is gone from the workflow. V0.2 contracts, receipts and the R2 baseline are untouched, and the previous workflow text is [preserved](../research/frozen/workflows/2026-09-25-binance-usdm-detailed-training-v0-1.yml). The unwired prepaid comparison modules still bind the V0.2 workflow, so they fail closed until they receive their own reviewed successor.

## Acceptance

Health clears after one automatic run returns `NO_CHANGE`: the Sunday schedule, or a [retry after a failure](../research/receipts/2026-12-23-core100-automatic-retry-v0-1.json) that another workflow starts at most once a day. A [manual dispatch on `main`](../research/receipts/2026-12-22-core100-manual-comparison-v0-1.json) runs the same read-only comparison, but Health does not count it. A pass says the environment and inputs match the baseline. It does not change the model's `REJECT` status.
