"""Cloud Paper Loop R2 wrapper with a reservation hook for every S3 request.

The credential-backed factory budgets at the SDK send boundary and permits one
send per operation. Injected transports reserve immediately before their call.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked, CloudBudgetGuard
from crypto_autopilot.storage.r2 import R2ObjectReceipt


@dataclass(frozen=True, slots=True)
class PublicationScope:
    """One run's immutable keys and its conditional latest pointer in one R2 bucket."""

    account_id: str
    bucket: str
    immutable_keys: frozenset[str]
    pointer_key: str

    def __post_init__(self) -> None:
        if not all(re.fullmatch(r"[a-z0-9][a-z0-9-]*", value)
                   for value in (self.account_id, self.bucket)):
            raise BudgetBlocked("BLOCKED_R2_PUBLICATION_TARGET")
        if not self.immutable_keys or self.pointer_key in self.immutable_keys:
            raise BudgetBlocked("BLOCKED_R2_PUBLICATION_KEYS")

    def validate_send(self, operation: str, args: dict[str, Any], request: Any) -> None:
        key = args.get("Key")
        if (operation not in {"GetObject", "PutObject"} or args.get("Bucket") != self.bucket
                or (key != self.pointer_key and key not in self.immutable_keys)):
            raise BudgetBlocked("BLOCKED_R2_PUBLICATION_SCOPE")
        host = f"{self.account_id}.r2.cloudflarestorage.com"
        url = f"https://{host}/{self.bucket}/{quote(key, safe='/')}"
        method = "GET" if operation == "GetObject" else "PUT"
        if (request.method != method or request.url not in (url, f"{url}?x-id={operation}")
                or request.headers.get("Host") not in (None, host, host.encode("ascii"))):
            raise BudgetBlocked("BLOCKED_R2_PUBLICATION_TARGET")

        match, absent = args.get("IfMatch"), args.get("IfNoneMatch")
        if operation == "PutObject":
            create_only = absent == "*" and match is None
            replace_pointer = (key == self.pointer_key and absent is None
                               and isinstance(match, str)
                               and re.fullmatch(r'"[^"\r\n]{1,128}"', match) is not None)
            if not (create_only or replace_pointer):
                raise BudgetBlocked("BLOCKED_R2_PUBLICATION_CONDITION")
        elif match is not None or absent is not None:
            raise BudgetBlocked("BLOCKED_R2_PUBLICATION_CONDITION")
        for header, expected in (("If-Match", match), ("If-None-Match", absent)):
            actual = request.headers.get(header)
            if isinstance(actual, bytes):
                actual = actual.decode("latin-1")
            if actual != expected:
                raise BudgetBlocked("BLOCKED_R2_PUBLICATION_CONDITION")


@dataclass(frozen=True, slots=True)
class _PendingSend:
    operation: str
    charge: str
    size: int
    args: dict[str, Any]


class BudgetedR2Client:
    """Narrow proxy that reserves before each S3 operation."""

    def __init__(
        self, *, client: Any, before_external: Callable[[str, int], None],
    ) -> None:
        self._client = client
        self._before_external = before_external
        self._pending: ContextVar[_PendingSend | None] | None = None

    def _bind_sdk_send(self, scope: PublicationScope | None) -> None:
        pending: ContextVar[_PendingSend | None] = ContextVar("paper_r2_send", default=None)

        def before_send(*, event_name: str, request: Any, **kwargs: Any) -> None:
            expected = pending.get()
            # Consume the send even if charging or the response fails.
            pending.set(None)
            if expected is None or event_name != "before-send.s3." + expected.operation:
                raise BudgetBlocked("BLOCKED_PAPER_R2_UNEXPECTED_SEND")
            if scope is not None:
                scope.validate_send(expected.operation, expected.args, request)
            if expected.operation == "PutObject":
                # Chunked signing can add wire framing to Content-Length.
                size = request.headers.get("x-amz-decoded-content-length")
                if size is None:
                    size = request.headers.get("Content-Length")
                encoded = str(expected.size)
                if size not in (encoded, encoded.encode("ascii")):
                    raise BudgetBlocked("BLOCKED_PAPER_R2_PUT_SIZE_MISMATCH")
            self._before_external(expected.charge, expected.size)

        self._client.meta.events.register_first("before-send.s3", before_send)
        self._pending = pending

    def _call(
        self, method: Callable[..., Any], name: str, charge: str, size: int, kwargs: dict[str, Any],
    ) -> dict[str, Any]:
        pending = self._pending
        if pending is None:
            self._before_external(charge, size)
            return method(**kwargs)
        token = pending.set(_PendingSend(name, charge, size, kwargs))
        try:
            response = method(**kwargs)
            if pending.get() is not None:
                raise BudgetBlocked("BLOCKED_PAPER_R2_SEND_UNCONFIRMED")
            return response
        finally:
            pending.reset(token)

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        body = kwargs.get("Body")
        if not isinstance(body, bytes):
            raise ValueError("budgeted R2 writes require a bounded bytes body")
        return self._call(self._client.put_object, "PutObject", "R2_CLASS_A", len(body), kwargs)

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        return self._call(self._client.get_object, "GetObject", "R2_CLASS_B", 0, kwargs)

    def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
        return self._call(self._client.list_objects_v2, "ListObjectsV2", "R2_CLASS_A", 0, kwargs)


@dataclass(frozen=True, slots=True)
class BudgetedR2Policy:
    maximum_list_pages: int = 100
    maximum_list_keys_per_page: int = 1000
    maximum_read_bytes: int | None = None


class BudgetedR2Store:
    """R2Store-compatible methods used by R2PaperRunStore, without editing it."""

    def __init__(
        self,
        *,
        client: Any,
        bucket: str,
        before_external: Callable[[str, int], None] | None = None,
        budget_guard: CloudBudgetGuard | None = None,
        freshness_check: Callable[[], None] | None = None,
        policy: BudgetedR2Policy = BudgetedR2Policy(),
    ) -> None:
        if not isinstance(bucket, str) or not bucket:
            raise ValueError("R2 bucket is required")
        if (before_external is None) == (budget_guard is None):
            raise ValueError("provide exactly one R2 budget reservation mechanism")
        if freshness_check is not None and budget_guard is None:
            raise ValueError("freshness_check requires a shared cloud budget guard")
        if freshness_check is not None and not callable(freshness_check):
            raise ValueError("freshness_check must be callable")
        if policy.maximum_read_bytes is not None and (
            type(policy.maximum_read_bytes) is not int or policy.maximum_read_bytes < 1
        ):
            raise ValueError("R2 read limit must be a positive integer")
        self.bucket = bucket
        self.policy = policy
        self.budget_guard = budget_guard
        if budget_guard is None:
            reserve = before_external
        else:
            def reserve(operation: str, size: int) -> None:
                if freshness_check is not None:
                    freshness_check()
                budget_guard.reserve(operation, size)
        if not callable(reserve):
            raise ValueError("R2 budget reservation callback is required")
        self.client = BudgetedR2Client(
            client=client, before_external=reserve,
        )

    @classmethod
    def from_credentials(
        cls,
        *,
        account_id: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        before_external: Callable[[str, int], None] | None = None,
        budget_guard: CloudBudgetGuard | None = None,
        freshness_check: Callable[[], None] | None = None,
        policy: BudgetedR2Policy = BudgetedR2Policy(),
        publication_scope: PublicationScope | None = None,
    ) -> BudgetedR2Store:
        if publication_scope is not None and (account_id, bucket) != (
            publication_scope.account_id, publication_scope.bucket,
        ):
            raise BudgetBlocked("BLOCKED_R2_PUBLICATION_TARGET")
        if not all((account_id, bucket, access_key_id, secret_access_key)):
            raise ValueError("R2 account, bucket and S3 credentials are required")
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
            config=Config(retries={"max_attempts": 0, "mode": "standard"},
                          s3={"addressing_style": "path"} if publication_scope else None),
        )
        store = cls(
            client=client, bucket=bucket, before_external=before_external,
            budget_guard=budget_guard, freshness_check=freshness_check,
            policy=policy,
        )
        store.client._bind_sdk_send(publication_scope)
        return store

    def put_bytes(
        self,
        key: str,
        payload: bytes,
        *,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> R2ObjectReceipt:
        sha256 = hashlib.sha256(payload).hexdigest()
        response = self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=payload,
            ContentType=content_type,
            Metadata={"sha256": sha256, **(metadata or {})},
        )
        return R2ObjectReceipt(
            bucket=self.bucket, key=key, bytes=len(payload), sha256=sha256,
            etag=str(response.get("ETag")).strip('"') if response.get("ETag") else None,
        )

    def _read_body(self, response: dict[str, Any]) -> bytes:
        stream = response["Body"]
        limit = self.policy.maximum_read_bytes
        if limit is None:
            return stream.read()
        chunks: list[bytes] = []
        total = 0
        try:
            while total <= limit:
                chunk = stream.read(limit + 1 - total)
                if not isinstance(chunk, bytes):
                    raise ValueError("R2 object returned invalid bytes")
                if not chunk:
                    return b"".join(chunks)
                chunks.append(chunk)
                total += len(chunk)
            raise ValueError("R2 object exceeds the configured read limit")
        finally:
            stream.close()

    def get_bytes_verified(self, key: str, *, expected_sha256: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        payload = self._read_body(response)
        actual_sha256 = hashlib.sha256(payload).hexdigest()
        if actual_sha256 != expected_sha256:
            raise ValueError(
                f"R2 round-trip SHA-256 mismatch for {key}: "
                f"expected {expected_sha256}, got {actual_sha256}"
            )
        return payload

    def get_bytes_if_exists(self, key: str) -> bytes | None:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            response_payload = getattr(exc, "response", {}) or {}
            code = str(response_payload.get("Error", {}).get("Code", ""))
            status = response_payload.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"NoSuchKey", "NotFound", "404"} or status == 404:
                return None
            raise

        payload = self._read_body(response)
        expected_sha256 = str(response.get("Metadata", {}).get("sha256") or "")
        if expected_sha256 and hashlib.sha256(payload).hexdigest() != expected_sha256:
            raise ValueError(f"R2 metadata SHA-256 mismatch for {key}")
        return payload

    def list_keys(self, prefix: str) -> tuple[str, ...]:
        if not prefix:
            raise ValueError("R2 list prefix is required")
        token: str | None = None
        seen_tokens: set[str] = set()
        keys: list[str] = []
        seen_keys: set[str] = set()
        for _ in range(self.policy.maximum_list_pages):
            request: dict[str, object] = {
                "Bucket": self.bucket,
                "Prefix": prefix,
                "MaxKeys": self.policy.maximum_list_keys_per_page,
            }
            if token is not None:
                request["ContinuationToken"] = token
            page = self.client.list_objects_v2(**request)
            if not isinstance(page, dict) or type(page.get("IsTruncated")) is not bool:
                raise ValueError("R2 list response truncation status is unknown")
            contents = page.get("Contents", [])
            if not isinstance(contents, list) or len(contents) > self.policy.maximum_list_keys_per_page:
                raise ValueError("R2 list response Contents is invalid or oversized")
            count = page.get("KeyCount")
            if "KeyCount" in page and (type(count) is not int or count != len(contents)):
                raise ValueError("R2 list response key count is invalid")
            if "Contents" not in page and count != 0:
                raise ValueError("R2 list response empty page is unproven")
            if page["IsTruncated"] is False and "NextContinuationToken" in page:
                raise ValueError("R2 list response pagination is contradictory")
            for row in contents:
                key = row.get("Key") if isinstance(row, dict) else None
                if not isinstance(key, str) or not key.startswith(prefix) or key in seen_keys:
                    raise ValueError("R2 list response object key is invalid or repeated")
                keys.append(key)
                seen_keys.add(key)
            if page["IsTruncated"] is False:
                return tuple(sorted(keys))
            next_token = page.get("NextContinuationToken")
            if not isinstance(next_token, str) or not next_token or next_token in seen_tokens:
                raise ValueError("R2 list continuation token is missing or repeated")
            seen_tokens.add(next_token)
            token = next_token
        raise ValueError("R2 list page limit exceeded")
