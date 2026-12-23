#!/usr/bin/env python3
"""Move strategies that passed Shadow to the Paper registry and describe the change.

It changes files of the checkout only. The workflow opens the pull request.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crypto_autopilot.research.strategy_promotion_v0_1 import AUTHORITY, promote
from crypto_autopilot.research.strategy_shadow_v0_1 import PASSED

ROOT = Path(__file__).resolve().parents[1]


def describe(report: Mapping[str, Any], names: Mapping[str, str]) -> str:
    """The pull request text. The owner reads it in Chinese."""

    lines = [
        "以下策略通過了全部驗證，會自動進入正式模擬帳戶。只用虛擬資金，不會真實下單。",
        "",
        f"依據：[自動晉升的授權]({AUTHORITY})。Shadow 執行編號 {report['run']['run_id']}。",
    ]
    for item in report["strategies"]:
        if item["state"] != PASSED:
            continue
        lines += [
            "", f"## {names[item['strategy_id']]}（{item['strategy_id']} {item['version']}）", "",
            f"影子觀察 {item['window']['days_required']} 天的結果：", "",
            "| 幣種 | 交易數 | 報酬 | 壓力成本下的報酬 | 最大回撤 | 買進持有 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        lines += [
            f"| {symbol} | {row['trade_count']} | {row['return_pct']:+.2f}% | "
            f"{row['stress_return_pct']:+.2f}% | {row['daily_drawdown_pct']:.2f}% | "
            f"{row['buy_and_hold_return_pct']:+.2f}% |"
            for symbol, row in item["results"].items()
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
    names = {entry["strategy_id"]: entry["name"] for entry in promoted}
    options.summary.write_text(describe(report, names), encoding="utf-8")
    print(" ".join(names))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
