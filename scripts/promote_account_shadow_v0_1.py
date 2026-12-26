#!/usr/bin/env python3
"""Give strategies that passed the account Shadow window their simulated book.

It changes files of the checkout only. The workflow opens the pull request.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crypto_autopilot.paper.account_books_v0_1 import promote
from crypto_autopilot.research.strategy_promotion_v0_1 import AUTHORITY
from crypto_autopilot.research.strategy_shadow_v0_1 import PASSED

ROOT = Path(__file__).resolve().parents[1]


def describe(report: Mapping[str, Any]) -> str:
    """The pull request text. The owner reads it in Chinese."""

    lines = [
        "以下策略通過了全部驗證，會自動開一個自己的正式模擬帳戶。只用虛擬資金，不會真實下單。",
        "", f"依據：[自動晉升的授權]({AUTHORITY})。執行編號 {report['run']['run_id']}。",
    ]
    for item in report["strategies"]:
        if item["state"] != PASSED:
            continue
        row = item["result"]
        lines += [
            "", f"## {item['name']}（{item['strategy_id']}）", "",
            f"- 觀察 {item['window']['days_observed']} 天，交易 {row['trades']:.0f} 筆，"
            f"{row['coins_traded']} 個幣",
            f"- 報酬 {row['return_pct']:+.2f}%，最大回撤 {row['daily_drawdown_pct']:.2f}%",
            f"- 壓力成本下的報酬 {row['stress_return_pct']:+.2f}%",
            f"- 拿掉最賺的 5 個幣後的報酬 {row['return_without_best_coins_pct']:+.2f}%",
        ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--day", required=True, help="date of the receipt, YYYY-MM-DD")
    parser.add_argument("--summary", type=Path, required=True)
    options = parser.parse_args()
    report = json.loads(options.report.read_text(encoding="utf-8"))
    promoted = promote(ROOT, report, day=options.day)
    if not promoted:
        raise SystemExit("no strategy in this report passed")
    options.summary.write_text(describe(report), encoding="utf-8")
    print(" ".join(entry["strategy_id"] for entry in promoted))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
