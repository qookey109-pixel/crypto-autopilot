"""Register a strategy for the Paper account after it passed every Shadow gate.

The owner decided on 2026-12-23 that a full pass needs no further approval. This
module judges nothing. It moves a registration whose finished Shadow report says
PASSED, saves that report as a receipt, and lets the Paper loader check the result.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crypto_autopilot.paper.cloud_candidate_adapter_v0_1 import ELIGIBLE_REGISTRY_STATUS
from crypto_autopilot.paper.qualified_entries_v0_1 import (
    ENTRY_RULES,
    EntryRule,
    load_qualified_strategies,
    read_receipt,
)
from crypto_autopilot.research.strategy_shadow_v0_1 import (
    PASSED,
    REGISTRY,
    ShadowRejected,
    load_shadow_strategies,
    paper_registration,
)

PAPER_REGISTRY = "config/paper_strategy_registry_v0_2.json"
AUTHORITY = "research/receipts/2026-12-23-automatic-paper-promotion-v0-1-authority.json"
RECEIPT_SCHEMA = "qookey-strategy-shadow-passed-v0.1"
BOUND = ("strategy_id", "version", "strategy_family", "implementation_sha256",
         "contract_sha256", "research_receipt")


def _dump(value: object) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


def promote(
    root: Path, report: Mapping[str, Any], *, day: str, rules: Mapping[str, EntryRule] = ENTRY_RULES
) -> list[dict[str, Any]]:
    """Move every passed strategy from the Shadow to the Paper registry.

    Returns the new Paper registrations. Both registries stay as they are when the
    Paper loader rejects one of them.
    """

    shadow = json.loads((root / REGISTRY).read_text(encoding="utf-8"))
    paper = json.loads((root / PAPER_REGISTRY).read_text(encoding="utf-8"))
    entries = {s.registration["strategy_id"]: s.registration
               for s in load_shadow_strategies(shadow, root, rules)}
    promoted = []
    for item in report["strategies"]:
        if item["state"] != PASSED:
            continue
        entry = entries.get(item["strategy_id"])
        if entry is None or any(item[key] != entry[key] for key in BOUND):
            raise ShadowRejected("REPORT_OF_ANOTHER_REGISTRATION")
        research = entry["research_receipt"]
        family = read_receipt(root, research["path"], research["sha256"], "RESEARCH")
        body = _dump({
            "schema": RECEIPT_SCHEMA,
            "date": day,
            "decision": "SHADOW_PASSED",
            "decided_by": "RULES_OF_THE_SHADOW_CONTRACT",
            "authority": AUTHORITY,
            "run": report["run"],
            "shadow_report": item,
        })
        path = f"research/receipts/{day}-{entry['strategy_id']}-shadow-passed.json"
        (root / path).write_bytes(body)
        promoted.append(paper_registration(
            entry, family["family_validation_report"],
            {"path": path, "sha256": hashlib.sha256(body).hexdigest()},
        ))
    if promoted:
        names = {entry["strategy_id"] for entry in promoted}
        paper["strategies"] += promoted
        paper["status"] = ELIGIBLE_REGISTRY_STATUS
        shadow["strategies"] = [
            entry for entry in shadow["strategies"] if entry["strategy_id"] not in names
        ]
        load_qualified_strategies(paper, root, rules)
        (root / PAPER_REGISTRY).write_bytes(_dump(paper))
        (root / REGISTRY).write_bytes(_dump(shadow))
    return promoted
