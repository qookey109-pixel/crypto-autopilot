from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_prospective_shadow_collection_v0_1 as collector  # noqa: E402

END = "2027-07-04T08:00:00Z"


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_collector_runs_until_the_approved_end_and_not_after() -> None:
    runtime = json.loads(collector.RUNTIME_CONFIG.read_text(encoding="utf-8"))
    end_ms = collector._parse_utc(END)
    start_ms = collector._parse_utc("2026-10-06T08:00:00Z")

    collector._require_runtime_boundary(runtime, start_ms)
    collector._require_runtime_boundary(runtime, end_ms - 1)
    for outside in (start_ms - 1, end_ms):
        with pytest.raises(collector.CollectionBlocked, match="OUTSIDE_AUTHORIZED"):
            collector._require_runtime_boundary(runtime, outside)


def test_only_the_window_changed_and_the_owner_approved_it() -> None:
    old = load("config/prospective_shadow_collection_runtime_v0_1.json")
    new = load("config/prospective_shadow_collection_runtime_v0_2.json")
    for key in ("authority_config", "workflow", "output", "network", "authority"):
        assert new[key] == old[key]

    receipt = load(new["window_authority_receipt"])
    assert receipt["user_authorization"]["decision"] == "AUTHORIZED"
    assert receipt["runtime_config"] == "config/prospective_shadow_collection_runtime_v0_2.json"
    assert receipt["monthly_budget_usd"] == 0


def test_health_check_and_dashboard_use_the_same_end() -> None:
    assert load("config/prospective_shadow_collection_runtime_v0_2.json")["window"]["expires_utc"] == END
    health = load("config/research_automation_health_v0_2.json")["workflows"]
    schedule = load("web/data/operations-schedule.json")["items"]
    name = "prospective-shadow-collection-v0-1"
    assert [r["active_until_utc"] for r in health if r["workflow"] == f"{name}.yml"] == [END]
    assert [r["active_until"] for r in schedule if r["id"] == name] == [END]
