"""The knowledge beside an analyst is chosen by fixed rules and is for reading only."""

from __future__ import annotations

import copy
import json

import pytest

from crypto_autopilot.knowledge.catalog import ANALYSTS
from crypto_autopilot.knowledge.context import MARKET_NOTES, SHOWN, page_data, plain, related
from scripts.build_knowledge_base import ROOT

CATALOG = json.loads((ROOT / "knowledge/catalog.json").read_text("utf-8"))
PAGE = json.loads((ROOT / "web/data/analyst-knowledge.json").read_text("utf-8"))


def test_the_page_is_reference_only_and_covers_the_seven_analysts() -> None:
    assert (PAGE["authority"], PAGE["affectsDecision"], PAGE["mode"]) == (False, False, "REFERENCE_ONLY")
    assert [a["id"] for a in PAGE["analysts"]] == [who for who in ANALYSTS if who != "SHARED"]
    assert set(MARKET_NOTES) <= set(PAGE["items"])


def test_every_list_opens_with_a_counterexample_and_names_nothing_unknown() -> None:
    for analyst in PAGE["analysts"]:
        against = set(CATALOG["analysts"][analyst["id"]]["counterexamples"])
        assert analyst["lists"] and against
        for use, rows in analyst["lists"].items():
            ids = [row["id"] for row in rows]
            assert rows == related(CATALOG, analyst["id"], use)
            assert len(ids) == len(set(ids)) and set(ids) <= set(PAGE["items"])
            assert {row["id"] for row in rows if row["why"] == "COUNTER"} == against
            assert any(row["why"] == "COUNTER" for row in rows[:SHOWN])
            # A rule that failed stands only among the counterexamples.
            assert all(row["why"] == "COUNTER" for row in rows
                       if PAGE["items"][row["id"]]["status"] == "REJECTED")


def test_every_item_can_be_traced_to_its_page() -> None:
    for key, item in PAGE["items"].items():
        path, _, anchor = item["path"].partition("#")
        page = (ROOT / path).read_text("utf-8")
        assert item["title"] and item["limit"] and "](" not in item["text"] and "**" not in item["text"]
        assert f'<a id="{anchor}"></a>' in page if anchor else path.startswith("knowledge/entries/"), key
    assert PAGE["items"]["note.unlock_supply"]["data"]["access"] == "BACKGROUND"


def test_the_choice_is_stable_and_an_empty_use_stays_empty() -> None:
    again = related(copy.deepcopy(CATALOG), "aoa", "ENTRY")
    assert again == related(CATALOG, "aoa", "ENTRY")
    assert [row["why"] for row in again[:SHOWN]] == ["OWN", "OWN", "COUNTER"]
    # Nothing is listed for entries, so the counterexamples do not stand there alone.
    assert related(CATALOG, "richmanbtc", "ENTRY") == []
    assert plain("**進場：** 先看[圖](a.md)。\n\n- 再等。") == "進場：先看圖。再等。"


def test_an_item_without_a_limit_is_refused() -> None:
    entry = {"name": {"zh": "例"}, "text": {"recognise": "例", "fails": ""}, "evidence": {"note": ""}}
    catalog = {"items": {"x.y": {"status": "REFERENCE", "subject": "x", "use": ["RISK"]}}, "variants": {}, "data": {},
               "analysts": {who: {"uses": {}, "counterexamples": []} for who in ANALYSTS}}
    catalog["analysts"]["SHARED"]["uses"]["x.y"] = ["RISK"]
    notes = {key[5:]: {"id": key[5:], "question": "問", "method": "法"} for key in MARKET_NOTES}
    catalog["items"] |= {key: {"status": "REFERENCE", "subject": "x", "use": ["REGIME"]} for key in MARKET_NOTES}
    with pytest.raises(ValueError, match="needs its text"):
        page_data(catalog, {"x.y": entry}, {"groups": [{"topics": list(notes.values())}]},
                  {key: "限" for key in notes}, {key: "p" for key in catalog["items"]})
