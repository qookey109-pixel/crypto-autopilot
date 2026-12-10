"""Cloud-only synthetic test. No cloud resources, credentials, or real R2 calls."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from types import SimpleNamespace
import json
import sqlite3
import sys

from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked
from crypto_autopilot.paper.shared_writer_budget_gate_v0_6 import reserve_shared_writer_envelope
from crypto_autopilot.research.signal_quality import ResearchSignalQualityError
from crypto_autopilot.research.signal_quality_admission import AdmittedQualityReadAttempts, QualityReadBinding
from test_shared_writer_budget_gate_v0_4 import NOW_MS, SharedWriterBudgetGateTests, SQLiteQuery, SyntheticPrepaidMeter

SIGNAL = "crypto-autopilot:research-signal-layer-v0-2"
QUALITY = "crypto-autopilot:research-signal-quality-v0-1"
ACCOUNT = "a" * 32
ENDPOINT = f"https://{ACCOUNT}.r2.cloudflarestorage.com"
BUCKET = "synthetic-bucket"
NAMESPACE = "research/signal-layer/v0-2"

def deny_network(event, _args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise AssertionError("network disabled inside synthetic fixture")

sys.addaudithook(deny_network)

def prepare(path, *, separate=False):
    fixture = SharedWriterBudgetGateTests("test_daily_budget_is_shared_across_registered_writers")
    fixture.setUp()
    try:
        fixture.register(SIGNAL)
        fixture.register(QUALITY)
        fixture.db.execute(
            "UPDATE cloudflare_shared_writer_budget_policy_v0_4 "
            "SET r2_class_b_per_utc_day=6, r2_class_b_per_rolling_31_days=6"
        )
        fixture.db.commit()
        paths = (path / "signal.sqlite", path / "quality.sqlite") if separate else (path / "shared.sqlite",)
        for file in paths:
            with sqlite3.connect(file) as target:
                fixture.db.backup(target)
        templates = {
            SIGNAL: replace(fixture.reservation(SIGNAL, NOW_MS, provider=3, class_a=3, bytes_new=270336), r2_class_b=6),
            QUALITY: fixture.reservation(QUALITY, NOW_MS, provider=0, class_a=0, bytes_new=0),
        }
        # Signal worst-case reservation matches the prepared collector envelope.
        for file in paths:
            with sqlite3.connect(file) as target:
                target.execute(
                    "UPDATE cloudflare_shared_writer_budget_policy_v0_4 "
                    "SET r2_new_bytes_per_utc_day=300000, r2_new_bytes_per_rolling_31_days=300000"
                )
        return paths, templates
    finally:
        fixture.tearDown()

def attempt(file, template, role, ready=None):
    with sqlite3.connect(file, timeout=8, isolation_level=None) as db:
        def reserve():
            return reserve_shared_writer_envelope(
                execute=SQLiteQuery(db), reservation=template,
                clock_ms=lambda: NOW_MS, query_meter=SyntheticPrepaidMeter(),
                execution_enabled=True,
            ) == "RESERVED"

        class QualityFixtureGrant:
            binding = QualityReadBinding(ACCOUNT, BUCKET, NAMESPACE, "synthetic-quality-1")

            def reserve_class_b_get(self, *, binding, sequence):
                assert binding == self.binding and sequence == 1
                return reserve()

        sends = []
        if ready is not None:
            ready.wait(timeout=8)
        try:
            if role == QUALITY:
                grant = QualityFixtureGrant()
                meter = AdmittedQualityReadAttempts(endpoint=ENDPOINT, binding=grant.binding, grant=grant)
                meter.before_send(event_name="before-send.s3.GetObject", request=SimpleNamespace(
                    url=f"{ENDPOINT}/{BUCKET}/{NAMESPACE}/latest.json", method="GET",
                ))
                # This counter is the only transport in the fixture.
                sends.append("fake-get")
            elif reserve():
                sends.append("fake-signal-send")
        except BudgetBlocked as exc:
            if "POLICY_OR_WRITER_GATE" not in str(exc):
                raise
        except ResearchSignalQualityError:
            # Same lack of budget as the Signal contention path, verified by
            # the positive controls, final debit count and restart below.
            if not meter.blocked or meter.sends != 0:
                raise
        return len(sends)

def scenario(root, order, *, concurrent=False, separate=False):
    paths, templates = prepare(root, separate=separate)
    files = dict(zip((SIGNAL, QUALITY), paths if separate else paths * 2, strict=True))
    if concurrent:
        ready = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = {key: pool.submit(attempt, files[key], templates[key], key, ready) for key in order}
            results = {key: task.result(timeout=15) for key, task in tasks.items()}
    else:
        results = {key: attempt(files[key], templates[key], key) for key in order}

    if separate:
        assert results == {SIGNAL: 1, QUALITY: 1}, results
        return
    assert sorted(results.values()) == [0, 1], results
    winner = next(key for key, count in results.items() if count)
    if not concurrent:
        assert winner == order[0]
    with sqlite3.connect(paths[0]) as db:
        one = db.execute("SELECT writer_id,r2_class_b FROM cloudflare_shared_writer_reservations_v0_3").fetchall()
    assert one == [(winner, 6 if winner == SIGNAL else 1)], one
    # New SQLite connections simulate loss of in-process state.
    assert {key: attempt(files[key], templates[key], key) for key in order} == {SIGNAL: 0, QUALITY: 0}
    with sqlite3.connect(paths[0]) as db:
        after = db.execute("SELECT writer_id,r2_class_b FROM cloudflare_shared_writer_reservations_v0_3").fetchall()
    assert after == one

def main():
    for order, concurrent, separate in (
        ((SIGNAL, QUALITY), False, True),
        ((SIGNAL, QUALITY), False, False),
        ((QUALITY, SIGNAL), False, False),
        *(((SIGNAL, QUALITY), True, False) for _ in range(8)),
    ):
        with TemporaryDirectory() as temp:
            scenario(Path(temp), order, concurrent=concurrent, separate=separate)
    print(json.dumps({"separate_ledger_control_both_fake_send": True,
        "forced_order_shared_cases": 2, "concurrent_shared_cases": 8,
        "shared_loser_fake_sends": 0, "reopen_duplicate_debits": 0,
        "real_r2_calls": 0, "real_d1_calls": 0, "provider_calls": 0,
        "active_workflow_wired": False}))

if __name__ == "__main__":
    main()
