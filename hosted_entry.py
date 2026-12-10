"""GitHub-only synthetic entry: missing ACK must stop before provider factories."""
import json
from pathlib import Path
import re
import sys

from restart_fixture import main as run


def decide(receipt, ack, head, parent, run_id, attempt, slot, tick):
    expected = {
        "kind": "synthetic-paper-predebit-v1",
        "account": "fixture-account", "database": "fixture-data",
        "slot": slot, "tick": tick, "run": run_id, "attempt": "1",
        "parent": parent, "d1": 20, "market": 2, "state": "PENDING",
    }
    if not ack:
        return "HOLD_PENDING" if receipt == expected and attempt == "1" else "BUDGET_BLOCKED"
    if (not re.fullmatch(r"[0-9a-f]{40}", ack) or ack != head
            or not re.fullmatch(r"[0-9a-f]{40}", parent) or parent == head
            or attempt != "1" or receipt != expected):
        return "RECEIPT_MISMATCH"
    return "ADMITTED"


if __name__ == "__main__":
    from contextlib import ExitStack
    from unittest.mock import patch
    path, receiptfile, ack, head, parent, run_id, attempt, slot, tick, sequence = sys.argv[1:]
    receipt = json.loads(Path(receiptfile).read_text()) if receiptfile else None
    tick = int(tick)
    decision = decide(receipt, ack, head, parent, run_id, attempt, slot, tick)
    if decision != "ADMITTED":
        result = {"status": decision, "events": {"d1": 0, "writes": 0, "market": 0}}
    else:
        with ExitStack() as guard:
            for target in ("socket.getaddrinfo", "socket.socket.connect", "socket.socket.connect_ex"):
                guard.enter_context(patch(target, side_effect=AssertionError("unexpected provider/network transport")))
            result = run(Path(path), slot, tick, int(sequence), "ok")
    print(json.dumps(result, sort_keys=True))
