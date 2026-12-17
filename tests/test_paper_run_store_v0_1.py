from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from crypto_autopilot.paper.run_store_v0_1 import (
    LocalPaperRunStore,
    PaperRunObjectAlreadyExistsError,
    PaperRunStorePolicy,
    R2PaperRunStore,
    paper_run_store_policy_from_config,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "paper_run_store_v0_1.json"


class FakeR2:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.client = self
        self.bucket = "fixture-bucket"

    def get_bytes_if_exists(self, key: str) -> bytes | None:
        return self.objects.get(key)

    def put_object(self, *, Key: str, Body: bytes, IfNoneMatch: str, **kwargs: object) -> None:
        if IfNoneMatch != "*" or Key in self.objects:
            raise AssertionError("expected a conditional create for a new key")
        self.objects[Key] = Body

    def list_keys(self, prefix: str) -> tuple[str, ...]:
        return tuple(sorted(key for key in self.objects if key.startswith(prefix)))


class PaperRunStoreV01Tests(unittest.TestCase):
    def test_local_store_is_content_addressed_and_idempotent(self) -> None:
        payload = {"schema": "fixture-v0.1", "value": 1}
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalPaperRunStore(Path(tmp).resolve())
            first = store.put_json("live-state", "state-1", payload)
            second = store.put_json("live-state", "state-1", payload)

            self.assertFalse(first.replayed)
            self.assertTrue(second.replayed)
            self.assertEqual(store.get_json("live-state", "state-1"), payload)

            with self.assertRaises(ValueError):
                store.put_json(
                    "live-state",
                    "state-1",
                    {"schema": "fixture-v0.1", "value": 2},
                )

    def test_failed_sync_never_exposes_a_claim_or_leaves_a_staged_object(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            store = LocalPaperRunStore(root)
            for put in (store.put_json, store.put_json_if_absent):
                with self.subTest(operation=put.__name__):
                    visible: list[str] = []

                    def interrupted_sync(fd):
                        visible.extend(LocalPaperRunStore(root).list_json_ids("live-run-claim"))
                        raise OSError("interrupted sync")

                    with patch("os.fsync", interrupted_sync), self.assertRaisesRegex(
                        OSError, "interrupted sync"
                    ):
                        put("live-run-claim", "slot", {"sequence": 1})
                    self.assertEqual(visible, [])
                    self.assertEqual(list((root / "live-run-claim").iterdir()), [])

    def test_conditional_publication_preserves_a_late_winner_even_for_equal_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            store = LocalPaperRunStore(root)
            payload = {"sequence": 1}
            sync = os.fsync

            def publish_first(fd):
                sync(fd)
                with (root / "live-run-claim" / "slot.json").open("xb") as handle:
                    handle.write(b'{"sequence":1}')

            with (
                patch("os.fsync", publish_first),
                self.assertRaises(PaperRunObjectAlreadyExistsError),
            ):
                store.put_json_if_absent("live-run-claim", "slot", payload)
            self.assertEqual(LocalPaperRunStore(root).get_json("live-run-claim", "slot"), payload)
            self.assertFalse(list(root.rglob("*.tmp")))

    def test_unavailable_link_never_falls_back_to_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            store = LocalPaperRunStore(root)
            for put in (store.put_json, store.put_json_if_absent):
                with (
                    self.subTest(operation=put.__name__),
                    patch("os.link", side_effect=OSError("link unavailable")),
                    self.assertRaisesRegex(OSError, "link unavailable"),
                ):
                    put("live-run-result", "seal", {"sequence": 1})
                self.assertEqual(list((root / "live-run-result").iterdir()), [])

    def test_local_store_requires_explicit_absolute_root(self) -> None:
        with self.assertRaises(ValueError):
            LocalPaperRunStore("relative/path")

    def test_r2_conditional_create_uses_if_none_match_and_maps_412_conflict(self) -> None:
        class ConditionalClient:
            def __init__(self, *, conflict: bool = False) -> None:
                self.conflict = conflict
                self.calls: list[dict[str, object]] = []

            def put_object(self, **kwargs: object) -> None:
                self.calls.append(kwargs)
                if self.conflict:
                    error = RuntimeError("fixture conflict")
                    error.response = {  # type: ignore[attr-defined]
                        "Error": {"Code": "PreconditionFailed"},
                        "ResponseMetadata": {"HTTPStatusCode": 412},
                    }
                    raise error

        first_client = ConditionalClient()
        first_store = SimpleNamespace(
            client=first_client,
            bucket="fixture-bucket",
        )
        store = R2PaperRunStore(first_store)  # type: ignore[arg-type]
        receipt = store.put_json_if_absent(
            "live-run-claim",
            "slot-1",
            {"schema": "fixture-v0.1", "value": 1},
        )
        self.assertFalse(receipt.replayed)
        self.assertEqual(len(first_client.calls), 1)
        call = first_client.calls[0]
        self.assertEqual(call["Bucket"], "fixture-bucket")
        self.assertEqual(call["IfNoneMatch"], "*")
        self.assertEqual(call["ContentType"], "application/json")
        self.assertEqual(
            call["Metadata"]["paper-run-kind"],  # type: ignore[index]
            "live-run-claim",
        )
        self.assertEqual(
            call["Metadata"]["paper-run-id"],  # type: ignore[index]
            "slot-1",
        )

        conflict_client = ConditionalClient(conflict=True)
        conflict_store = R2PaperRunStore(
            SimpleNamespace(client=conflict_client, bucket="fixture-bucket")
        )  # type: ignore[arg-type]
        with self.assertRaises(PaperRunObjectAlreadyExistsError):
            conflict_store.put_json_if_absent(
                "live-run-claim",
                "slot-1",
                {"schema": "fixture-v0.1", "value": 1},
            )
        self.assertEqual(conflict_client.calls[0]["IfNoneMatch"], "*")

    def test_r2_store_reuses_existing_r2_adapter_and_rejects_collision(self) -> None:
        fake = FakeR2()
        store = R2PaperRunStore(fake)  # type: ignore[arg-type]
        payload = {"schema": "fixture-v0.1", "value": 1}

        first = store.put_json("run-package", "package-1", payload)
        second = store.put_json("run-package", "package-1", payload)

        self.assertFalse(first.replayed)
        self.assertTrue(second.replayed)
        self.assertEqual(store.get_json("run-package", "package-1"), payload)

        with self.assertRaises(ValueError):
            store.put_json(
                "run-package",
                "package-1",
                {"schema": "fixture-v0.1", "value": 9},
            )

    def test_store_rejects_path_traversal_components(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalPaperRunStore(Path(tmp).resolve())
            with self.assertRaises(ValueError):
                store.put_json("../state", "id", {"x": 1})
            with self.assertRaises(ValueError):
                store.put_json("state", "../id", {"x": 1})

    def test_local_store_lists_json_ids_by_kind(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalPaperRunStore(Path(tmp).resolve())
            store.put_json("live-run-step", "step-b", {"value": 2})
            store.put_json("live-run-step", "step-a", {"value": 1})
            store.put_json("live-state", "state-a", {"value": 3})

            self.assertEqual(
                store.list_json_ids("live-run-step"),
                ("step-a", "step-b"),
            )
            self.assertEqual(
                store.list_json_ids("live-state"),
                ("state-a",),
            )
            self.assertEqual(store.list_json_ids("missing-kind"), ())

    def test_r2_store_lists_only_ids_under_requested_kind(self) -> None:
        fake = FakeR2()
        store = R2PaperRunStore(fake)  # type: ignore[arg-type]
        store.put_json("live-run-step", "step-b", {"value": 2})
        store.put_json("live-run-step", "step-a", {"value": 1})
        store.put_json("live-state", "state-a", {"value": 3})

        self.assertEqual(
            store.list_json_ids("live-run-step"),
            ("step-a", "step-b"),
        )
        self.assertEqual(
            store.list_json_ids("live-state"),
            ("state-a",),
        )

    def test_versioned_config_matches_policy(self) -> None:
        payload = json.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(
            paper_run_store_policy_from_config(payload),
            PaperRunStorePolicy(),
        )
        self.assertTrue(payload["backends"]["cloudflare_r2"]["authorized"])
        self.assertFalse(
            payload["authority"]["stored_object_becomes_execution_authority"]
        )

        bad = json.loads(CONFIG.read_text(encoding="utf-8"))
        bad["authority"]["real_money_order_authorized"] = True
        with self.assertRaises(ValueError):
            paper_run_store_policy_from_config(bad)


if __name__ == "__main__":
    unittest.main()
