"""The frozen hedged funding strategy as one account over any period.

Its Shadow window and its simulated book run through this file, so both use the same code.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from crypto_autopilot.research import daily_breakout_earlier_years_v0_1 as fixed
from crypto_autopilot.research import funding_portfolio_v0_1 as portfolio
from crypto_autopilot.research import hedged_funding_forward_v0_1 as forward
from crypto_autopilot.research import hedged_funding_v0_1 as hedged
from crypto_autopilot.research import pionex_all_coin_evaluation_v0_1 as panel
from crypto_autopilot.research import pionex_all_coin_sources_v0_1 as sources
from crypto_autopilot.research.account_replay_v0_1 import AccountRun, Leg, Position, Replay


def load(client: sources.PionexHistory, plan: Mapping[str, Any]) -> Replay:
    """Read the coins of the plan once and return the account over a chosen period."""

    data = plan["data"]
    series, _, _ = sources.load_pionex(client, data)
    spot, _, _ = hedged.load_spot(client, data)
    parts = fixed.split_at_redenominations(
        [portfolio.on_the_minute(item) for item in series],
        float(data["maximum_open_to_previous_close_ratio"]),
    )
    account = portfolio.Portfolio(panel.eligible_coins(parts, plan["eligibility"]), spot, plan)
    members = hedged.settings(plan)
    parts_of_money = account.slots * len(members)
    each_leg = float(plan["rules"]["spot_share_of_account"])
    discount = float(plan["rules"]["missing_spot_exit_discount"])

    def positions(year: portfolio.Year, end_ms: int) -> list[Position]:
        """The stays of one setting. A slot carries its own result to its next coin."""

        slots: dict[int, float] = defaultdict(lambda: 1.0)
        output = []
        for stay in sorted(year.stays, key=lambda item: item.first_day):
            value = slots[stay.slot]
            after = value * math.prod(1 + part for part in stay.result.daily_returns)
            slots[stay.slot] = after
            leg = value * each_leg / parts_of_money
            output.append(Position(
                stay.symbol, (Leg("SPOT", "LONG", leg), Leg("PERP", "SHORT", leg)),
                stay.first_day, None if stay.last_day >= end_ms else stay.last_day,
                (after - value) / parts_of_money,
            ))
        return output

    def replay(start_ms: int, end_ms: int, cost: str, without: frozenset[str]) -> AccountRun:
        years = [account.year(member, start_ms, end_ms, cost=cost, without=without)
                 for member in members]
        daily = list(fixed._mean([year.daily() for year in years]))
        # As in the plan, a coin that leaves counts as if every setting had held it. One that
        # left before this period costs nothing here.
        gone = {moment: set(forward.coins_that_left(data["symbols"], series, spot, moment))
                for moment in (start_ms, end_ms)}
        daily[-1] -= discount * len(gone[end_ms] - gone[start_ms]) / account.slots
        rows = portfolio._by_coin(years, account.slots, len(members))
        return AccountRun(
            tuple(daily), sum(row["trades"] for row in rows.values()),
            {symbol: row["net_result_usd"] for symbol, row in rows.items()},
            tuple(p for year in years for p in positions(year, end_ms)),
        )

    return replay
