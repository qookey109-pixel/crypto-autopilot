"""CI transport for the signed-job test. HTTP ends at the in-process recorder."""
import json
import sys
from types import SimpleNamespace
from unittest.mock import patch

from botocore.awsrequest import AWSResponse
from botocore.httpsession import URLLib3Session

from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store, PublicationScope
from crypto_autopilot.research.shared_signal_publish_v0_1 import _publication_keys


def main() -> None:
    item = json.loads(sys.stdin.readline(2048))
    method, key, body = item["operation"], item["key"], bytes(item["payload"])
    scope = None
    if method == "ListObjectsV2":
        permitted = item["runId"] is None and key == "run/"
    else:
        keys = _publication_keys(f"github-{item['runId']}-1")
        scope = PublicationScope("fixture", "fixture", frozenset(keys[:2]), keys[2])
        permitted = method in {"GetObject", "PutObject"} and key in keys
    if not permitted or len(body) > 128:
        raise ValueError("outside SDK fixture scope")
    expected = ("R2_CLASS_B" if method == "GetObject" else "R2_CLASS_A", len(body))
    condition = item["precondition"]
    debits = []
    sends = []

    def charge(kind, size):
        if debits or (kind, size) != expected:
            raise ValueError("unexpected SDK debit")
        debits.append((kind, size))

    def transport(request):
        if debits != [expected] or sends:
            raise ValueError("unfunded SDK send")
        if method == "PutObject":
            field, value = next(iter(condition.items()))
            header = {"IfMatch": "If-Match", "IfNoneMatch": "If-None-Match"}[field]
            if request.headers.get(header) != value.encode("ascii"):
                raise ValueError("write precondition missing from the prepared SDK request")
        sends.append(request.method)
        status, data = 200, b""
        if method == "GetObject":
            status, data = 404, b"<Error><Code>NoSuchKey</Code></Error>"
        elif method == "ListObjectsV2":
            data = b"<ListBucketResult><KeyCount>0</KeyCount><IsTruncated>false</IsTruncated></ListBucketResult>"
        return AWSResponse(request.url, status, {}, SimpleNamespace(stream=lambda: iter([data])))

    with patch.object(URLLib3Session, "send", side_effect=transport):
        store = BudgetedR2Store.from_credentials(
            account_id="fixture", bucket="fixture", access_key_id="test", secret_access_key="test",
            before_external=charge, publication_scope=scope,
        )
        if method == "PutObject":
            store.client.put_object(Bucket=store.bucket, Key=key, Body=body, **condition)
        elif method == "GetObject":
            store.get_bytes_if_exists(key)
        else:
            store.list_keys(key)
    print(json.dumps({"debits": debits, "methods": sends}))


if __name__ == "__main__":
    main()
