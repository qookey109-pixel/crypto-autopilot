from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from botocore.httpsession import URLLib3Session

import pytest

from crypto_autopilot.paper.cloud_budget_v0_1 import (
    BudgetBlocked,
    CloudBudgetGuard,
    CloudBudgetPolicy,
    R2UsageSnapshot,
)
from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store
from crypto_autopilot.research.signal_quality import ResearchSignalQualityError
from crypto_autopilot.research.signal_quality_admission import (
    AdmittedQualityReadAttempts,
    QualityReadBinding,
)
from crypto_autopilot.storage.r2 import R2Store


BINDING = QualityReadBinding("a" * 32, "test-bucket", "quality", "run:123:1")
ENDPOINT = f"https://{BINDING.account}.r2.cloudflarestorage.com"


class Grant:
    binding = BINDING

    def __init__(self, allowed):
        self.allowed = iter(allowed)
        self.debits = []

    def reserve_class_b_get(self, *, binding, sequence):
        assert binding == BINDING
        self.debits.append(sequence)
        value = next(self.allowed)
        if isinstance(value, Exception):
            raise value
        return value


def hook(grant):
    return AdmittedQualityReadAttempts(endpoint=ENDPOINT, binding=BINDING, grant=grant)


def request(meter, key, method="GET", event="before-send.s3.GetObject"):
    meter.before_send(
        event_name=event,
        request=SimpleNamespace(url=f"{ENDPOINT}/test-bucket/quality/{key}", method=method),
    )


def test_one_debit_for_latest_and_three_for_full_lineage():
    grant = Grant([True, True, True])
    meter = hook(grant)
    request(meter, "latest.json")
    assert meter.sends == 1 and grant.debits == [1]
    request(meter, "runs/run=r1/manifest.json")
    request(meter, "runs/run=r1/signals.json")
    assert meter.sends == 3 and grant.debits == [1, 2, 3]


@pytest.mark.parametrize("denial", [False, None, 1, TimeoutError("uncertain")])
def test_denial_or_uncertainty_latches_and_never_sends(denial):
    grant = Grant([denial, True])
    meter = hook(grant)
    with pytest.raises(ResearchSignalQualityError):
        request(meter, "latest.json")
    with pytest.raises(ResearchSignalQualityError):
        request(meter, "latest.json")
    assert meter.sends == 0 and meter.blocked and grant.debits == [1]


def test_expiry_after_latest_does_not_send_next_object():
    grant = Grant([True, False])
    meter = hook(grant)
    request(meter, "latest.json")
    with pytest.raises(ResearchSignalQualityError):
        request(meter, "runs/run=r1/manifest.json")
    assert meter.sends == 1 and grant.debits == [1, 2]


def test_wrong_binding_and_disallowed_transport_cannot_debit():
    grant = Grant([True])
    grant.binding = QualityReadBinding("other-account", "test-bucket", "quality", "run:123:1")
    with pytest.raises(ResearchSignalQualityError):
        hook(grant)
    assert not grant.debits
    grant.binding = BINDING
    meter = hook(grant)
    with pytest.raises(ResearchSignalQualityError):
        request(meter, "latest.json", "PUT", "before-send.s3.PutObject")
    assert not grant.debits and meter.sends == 0


def test_retried_latest_is_blocked_without_a_second_debit():
    grant = Grant([True])
    meter = hook(grant)
    request(meter, "latest.json")
    with pytest.raises(ResearchSignalQualityError):
        request(meter, "latest.json")
    assert meter.sends == 1 and grant.debits == [1]


def test_endpoint_must_match_the_account_whose_budget_is_reserved():
    grant = Grant([True])
    other_endpoint = f"https://{'b' * 32}.r2.cloudflarestorage.com"
    with pytest.raises(ResearchSignalQualityError):
        AdmittedQualityReadAttempts(endpoint=other_endpoint, binding=BINDING, grant=grant)
    assert grant.debits == []


def test_signal_read_exhausts_shared_class_b_before_quality_transport():
    now = 1_800_000_000_000
    snapshot = R2UsageSnapshot(
        account_wide=True, reservation_coverage_complete=True,
        observed_at_ms=now, measured_through_ms=now, storage_bytes=0,
        class_a_month=0, class_b_month=0, class_a_31_days=0, class_b_31_days=0,
        class_a_day=0, class_b_day=0, provider_requests_day=0, new_bytes_day=0,
    )
    budget = CloudBudgetGuard(
        snapshot=snapshot, clock_ms=lambda: now,
        policy=CloudBudgetPolicy(r2_class_b_per_day=1),
    )
    signal_sdk = Mock(spec=["get_object"])
    signal_sdk.get_object.return_value = {"Body": BytesIO(b"x")}
    signal = BudgetedR2Store(client=signal_sdk, bucket=BINDING.bucket, budget_guard=budget)

    class SharedGrant:
        binding = BINDING
        attempts = 0

        def reserve_class_b_get(self, *, binding, sequence):
            assert binding == BINDING and sequence == 1
            self.attempts += 1
            try:
                budget.reserve_r2_class_b()
            except BudgetBlocked:
                return False
            return True

    grant = SharedGrant()
    meter = hook(grant)
    quality = R2Store(
        account_id=BINDING.account, bucket=BINDING.bucket,
        access_key_id="fixture", secret_access_key="fixture",
    )
    quality.client.meta.events.register("before-send.s3", meter.before_send)
    with patch.object(URLLib3Session, "send") as transport:
        assert signal.get_bytes_if_exists("research/latest.json") == b"x"
        signal_sdk.get_object.assert_called_once()
        for _ in range(2):
            with pytest.raises(ResearchSignalQualityError):
                quality.get_bytes_if_exists("quality/latest.json")
        transport.assert_not_called()
    assert grant.attempts == 1
    assert meter.sends == 0 and meter.blocked
    assert budget.attempted_usage().class_b_requests == 1
