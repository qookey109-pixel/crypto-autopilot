"""A local Paper store that keeps each trade record and account state once.

Every account state contains all earlier trades, and every tick contains the new
state. Written in full, the ledger grows with the square of the number of trades.
This store writes a record under its content hash and refers to it instead. A
reader always gets the full object back, so the existing engines verify the same
content as before. Objects that were written in full stay readable.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from crypto_autopilot.paper.run_store_v0_1 import (
    LocalPaperRunStore,
    PaperRunStoreReceipt,
    _canonical_bytes,
)

RECORD_KIND = "account-record"


def _digest(record: Mapping[str, object]) -> str:
    return hashlib.sha256(_canonical_bytes(record)).hexdigest()


def _with_records(state: Mapping[str, Any], records: list[object]) -> dict[str, object]:
    checkpoint = state["checkpoint_report"]
    account = {**checkpoint["next_account_input"], "records": records}
    return {**state, "checkpoint_report": {**checkpoint, "next_account_input": account}}


class SharedRecordStore(LocalPaperRunStore):
    def put_json(
        self, kind: str, object_id: str, payload: Mapping[str, object],
    ) -> PaperRunStoreReceipt:
        written = super().get_json(kind, object_id)
        if written is None or _canonical_bytes(
            self._restore(kind, written)
        ) != _canonical_bytes(payload):
            written = self._shorten(kind, payload)
        # Repeating an object that was written in full keeps its first form.
        return super().put_json(kind, object_id, written)

    def put_json_if_absent(
        self, kind: str, object_id: str, payload: Mapping[str, object],
    ) -> PaperRunStoreReceipt:
        return super().put_json_if_absent(kind, object_id, self._shorten(kind, payload))

    def get_json(self, kind: str, object_id: str) -> dict[str, object] | None:
        payload = super().get_json(kind, object_id)
        return None if payload is None else self._restore(kind, payload)

    def _restore(self, kind: str, payload: dict[str, Any]) -> dict[str, object]:
        if kind == "live-tick" and isinstance(payload["next_state"], str):
            state = self.get_json("live-state", payload["next_state"])
            if state is None:
                raise ValueError("paper tick refers to a missing state")
            return {**payload, "next_state": state}
        if kind == "live-state":
            records = payload["checkpoint_report"]["next_account_input"]["records"]
            return _with_records(
                payload, [self._record(row) if isinstance(row, str) else row for row in records])
        return payload

    def _shorten(self, kind: str, payload: Mapping[str, Any]) -> dict[str, object]:
        if kind == "live-tick":
            state = payload["next_state"]
            saved = self.get_json("live-state", state["state_id"])
            if saved is None or _canonical_bytes(saved) != _canonical_bytes(state):
                raise ValueError("paper tick state must be stored before the tick")
            return {**payload, "next_state": state["state_id"]}
        if kind == "live-state":
            records = payload["checkpoint_report"]["next_account_input"]["records"]
            return _with_records(payload, [self._share(row) for row in records])
        return dict(payload)

    def _share(self, record: Mapping[str, object]) -> str:
        name = _digest(record)
        super().put_json(RECORD_KIND, name, record)
        return name

    def _record(self, name: str) -> dict[str, object]:
        record = super().get_json(RECORD_KIND, name)
        if record is None or _digest(record) != name:
            raise ValueError("paper account record is missing or changed")
        return record
