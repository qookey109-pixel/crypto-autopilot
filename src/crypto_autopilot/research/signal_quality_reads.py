"""Limit actual SDK sends during one sequential research-quality check."""
from __future__ import annotations

import re
from typing import Any, Never
from urllib.parse import unquote, urlsplit

from crypto_autopilot.research.signal_quality import ResearchSignalQualityError


class QualityReadAttempts:
    def __init__(self, *, endpoint: str, bucket: str, namespace: str) -> None:
        self.host = urlsplit(endpoint).netloc
        self.bucket = bucket
        self.namespace = namespace
        self.sends = 0
        self.blocked = False
        self.payload_key: str | None = None

    def _deny(self) -> Never:
        self.blocked = True
        raise ResearchSignalQualityError("R2 request outside the remaining quality read allowance")

    def before_send(self, *, event_name: str, request: Any, **kwargs: Any) -> None:
        if self.blocked or event_name != "before-send.s3.GetObject" or request.method != "GET":
            self._deny()
        url = urlsplit(request.url)
        if url.scheme != "https" or url.fragment or url.query not in ("", "x-id=GetObject"):
            self._deny()
        path = unquote(url.path)
        if url.netloc == self.host and path.startswith(f"/{self.bucket}/"):
            key = path[len(self.bucket) + 2:]
        elif url.netloc == f"{self.bucket}.{self.host}" and path.startswith("/"):
            key = path[1:]
        else:
            self._deny()

        if self.sends == 0:
            if key != f"{self.namespace}/latest.json":
                self._deny()
        elif self.sends == 1:
            prefix = f"{self.namespace}/runs/run="
            match = re.fullmatch(re.escape(prefix) + r"([A-Za-z0-9_-][A-Za-z0-9._-]*)/manifest\.json", key)
            if not match or ".." in match.group(1):
                self._deny()
            self.payload_key = key.removesuffix("manifest.json") + "signals.json"
        elif self.sends != 2 or key != self.payload_key:
            self._deny()
        self.sends += 1
