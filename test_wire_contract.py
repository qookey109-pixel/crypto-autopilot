import hashlib
import json
import sqlite3
import sys
import types
import unittest

# The actual run-store DTO is reused; the legacy R2 backend is not exercised.
stub = types.ModuleType("crypto_autopilot.storage.r2")
stub.R2Store = None
sys.modules[stub.__name__] = stub

import paper_d1_evidence_store as store

def raw(rows, *, metered=0, drop=None):
    meta = {"rows_read": 1, "rows_written": metered, "size_after": 20480}
    if drop is not None:
        del meta[drop]
    return json.dumps({"success": True, "result": [
        {"success": True, "results": rows, "meta": meta}
    ]}, ensure_ascii=True).encode()

class Contract(unittest.TestCase):
    def test_escape_heavy_object_rejected_before_reserve_or_send(self):
        calls = []
        def query(*_):
            calls.append("send")
            return store.QueryReceipt(1, ())
        db = store.EvidenceStore(namespace="fixture", reserve=lambda *_: calls.append("reserve"), query=query)
        payload = {"x": "\\" * 64500}
        body = json.dumps(payload, separators=(",", ":"))
        self.assertLess(len(body), 131072)
        self.assertGreater(len(raw([{"body": body, "sha256": "f"*64}])), 256000)
        with self.assertRaises(store.StoreBlocked):
            db.put_json("run", "large", payload)
        self.assertEqual(calls, [])

    def test_sqlite_insert_noop_and_readback_use_wire_decoder(self):
        sql = sqlite3.connect(":memory:")
        sql.execute(store.SCHEMA)
        sql.row_factory = sqlite3.Row
        calls = []
        def query(statement, args):
            calls.append(statement)
            rows = [dict(row) for row in sql.execute(statement, args).fetchall()]
            measured = 3 if statement == store.INSERT and rows else 0
            reply = store.decode_wire(statement, args, raw(rows, metered=measured))
            self.assertEqual(reply.meter, (1, measured, 20480))
            self.assertEqual(reply.changes, int(measured == 3))
            return reply
        payload = {"x": "\\" * 59000 + "終"}
        first = store.EvidenceStore(namespace="fixture", reserve=lambda _: None, query=query)
        self.assertFalse(first.put_json("run", "first", payload).replayed)
        again = store.EvidenceStore(namespace="fixture", reserve=lambda _: None, query=query)
        self.assertTrue(again.put_json("run", "first", payload).replayed)
        self.assertEqual(again.get_json("run", "first"), payload)
        self.assertEqual(calls, [store.INSERT, store.INSERT, store.GET, store.GET])
        self.assertEqual(sql.execute("SELECT count(*) FROM paper_objects_v1").fetchone()[0], 1)

    def test_wrong_ack_missing_meter_and_oversize_response_stop(self):
        args = ("fixture", "run", "first", "a"*64, "{}")
        replies = (
            raw([{"sha256": "b"*64}], metered=1),
            raw([{"sha256": "a"*64}], metered=1, drop="rows_read"),
            raw([], metered=2),
            b" " * 256001,
        )
        for reply in replies:
            with self.subTest(size=len(reply)):
                with self.assertRaises(store.StoreBlocked):
                    store.decode_wire(store.INSERT, args, reply)

    def test_ambiguous_reply_poisoned_no_retry_or_read(self):
        calls = []
        def query(statement, args):
            calls.append(statement)
            return store.decode_wire(statement, args, raw([], metered=1))
        db = store.EvidenceStore(namespace="fixture", reserve=lambda _: None, query=query)
        with self.assertRaises(store.StoreBlocked):
            db.put_json("run", "first", {"x": 1})
        with self.assertRaises(store.StoreBlocked):
            db.get_json("run", "first")
        self.assertEqual(calls, [store.INSERT])
