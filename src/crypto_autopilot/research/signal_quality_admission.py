"""Prepared adapter. Not wired to a runtime, client, workflow, or credentials."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Protocol

from crypto_autopilot.research.signal_quality import ResearchSignalQualityError
from crypto_autopilot.research.signal_quality_reads import QualityReadAttempts


@dataclass(frozen=True, slots=True)
class QualityReadBinding:
    account: str
    bucket: str
    namespace: str
    execution_id: str


class ProtectedQualityReadGrant(Protocol):
    """The trusted holder must provide this capability, never the caller request.

    Reserve exactly one Class B GET atomically under the current protected policy
    and clock. Check binding, expiration, replay and remaining limit at each call.
    """
    @property
    def binding(self) -> QualityReadBinding: ...
    def reserve_class_b_get(self, *, binding: QualityReadBinding, sequence: int) -> bool: ...


class AdmittedQualityReadAttempts:
    def __init__(
        self, *, endpoint: str, binding: QualityReadBinding, grant: ProtectedQualityReadGrant
    ) -> None:
        self.sends = 0
        self.blocked = False
        self._binding = binding
        self._grant = grant
        if not all((binding.account, binding.bucket, binding.namespace, binding.execution_id)):
            self._deny()
        if not isinstance(binding.account, str) or not re.fullmatch(r"[0-9a-f]{32}", binding.account):
            self._deny()
        if endpoint != f"https://{binding.account}.r2.cloudflarestorage.com":
            self._deny()
        self._verify_grant()
        self._sequence = QualityReadAttempts(
            endpoint=endpoint, bucket=binding.bucket, namespace=binding.namespace,
        )

    def _deny(self) -> None:
        self.blocked = True
        raise ResearchSignalQualityError("protected R2 quality read not admitted") from None

    def _verify_grant(self) -> None:
        try:
            matches = self._grant.binding == self._binding
        except Exception:
            self._deny()
        if not matches:
            self._deny()

    def before_send(self, *, event_name: str, request: Any, **kwargs: Any) -> None:
        if self.blocked:
            self._deny()
        self._verify_grant()
        try:
            self._sequence.before_send(event_name=event_name, request=request, **kwargs)
            allowed = self._grant.reserve_class_b_get(
                binding=self._binding, sequence=self._sequence.sends,
            )
        except Exception:
            self._deny()
        if allowed is not True:
            self._deny()
        self.sends += 1
