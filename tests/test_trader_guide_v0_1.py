"""Every analyst and fixed strategy has an explanation on the website."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_research_seven_v0_1 as contest  # noqa: E402
import run_research_traders_v0_1 as runner  # noqa: E402

from crypto_autopilot.research.analyst_seven_v0_1 import candidate_id  # noqa: E402

SEVEN = contest.load_config()


def test_each_account_has_a_guide_and_no_guide_is_left_over() -> None:
    text = (ROOT / "web/assets/js/trader-guide.js").read_text(encoding="utf-8")
    written = re.findall(r'^    "([a-z0-9-]+)":', text, re.M)
    used = {runner.load(runner.LISTINGS)["analyst"]["candidate_id"]}
    for analyst in runner.load_analysts(runner.load(runner.LEAGUE)):
        candidate = getattr(analyst, "candidate", analyst)
        used.add(candidate.candidate_id)
    used |= {trader.candidate.candidate_id
             for trader in runner.load_traders(runner.load(runner.CONFIG))}
    used |= {candidate_id(entry) for entry in (*SEVEN["analysts"], *contest.eighth(SEVEN))}
    assert len(written) == len(set(written)) and set(written) == used


def test_each_analyst_and_head_trader_has_a_name_of_its_own() -> None:
    text = (ROOT / "web/assets/js/trader-guide.js").read_text(encoding="utf-8")
    people = dict(re.findall(r'^  "([a-z0-9-]+)": \["([^"]+)"', text, re.M))
    accounts = {row["id"] for row in runner.load(runner.LEAGUE)["analysts"]}
    accounts |= {row["id"] for row in runner.load(runner.HEADS)["head_traders"]}
    accounts.add(runner.load(runner.LISTINGS)["analyst"]["id"])
    accounts |= {row["id"] for row in (*SEVEN["analysts"], SEVEN["top"], *SEVEN["preparing"])}
    assert set(people) == accounts and len(set(people.values())) == len(accounts)
