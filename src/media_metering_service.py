"""Typed media usage workflow and a small Infrai account client."""

from __future__ import annotations

import json
import os
import random
import time
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class MediaUsage:
    customer_id: str
    asset_id: str
    processing_job_id: str
    delivered_bytes: int
    processing_completed: bool


@dataclass(frozen=True)
class UsageSummary:
    customer_id: str
    completed_jobs: int
    delivered_bytes: int


def meter_delivery(events: list[MediaUsage]) -> list[UsageSummary]:
    totals: dict[str, list[int]] = {}
    for event in events:
        if not event.processing_completed:
            continue
        current = totals.setdefault(event.customer_id, [0, 0])
        current[0] += 1
        current[1] += event.delivered_bytes
    return [
        UsageSummary(customer_id=customer_id, completed_jobs=values[0], delivered_bytes=values[1])
        for customer_id, values in sorted(totals.items())
    ]


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: dict[str, Any], status: int) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    @classmethod
    def from_environment(cls) -> "InfraiClient":
        key = os.environ.get("INFRAI_API_KEY")
        if not key:
            raise ValueError("INFRAI_API_KEY is required")
        return cls(key)

    def _request(
        self,
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        target = f"{self.base_url}{path}"
        if query:
            target = f"{target}?{urlencode(query)}"
        encoded = json.dumps(body).encode() if body is not None else None
        request = Request(
            target,
            data=encoded,
            method=method,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        for attempt in range(4):
            try:
                with urlopen(request, timeout=20) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
                break
            except HTTPError as error:
                status = error.code
                if status == 429 and attempt < 3:
                    retry_after = error.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else 2**attempt
                    time.sleep(delay + random.random() * 0.1)
                    continue
                if status >= 500:
                    raise RuntimeError(f"Infrai transport response: {status}") from error
                envelope = json.loads(error.read().decode())
                break
            except URLError as error:
                raise RuntimeError("Infrai transport request failed") from error
        if not envelope.get("ok"):
            raise InfraiError(envelope.get("error", {}).get("code", "unknown error"), envelope.get("error", {}), status)
        return envelope

    def usage_timeseries(self, start: str, end: str) -> dict[str, Any]:
        return self._request("GET", "/v1/account/usage/timeseries", {"start": start, "end": end})

    def set_budget(self, hard_cap_usd: float, period: str, alert_threshold_usd: float | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"hard_cap_usd": hard_cap_usd, "period": period}
        if alert_threshold_usd is not None:
            body["alert_threshold_usd"] = alert_threshold_usd
        return self._request("PUT", "/v1/account/budget/set", body=body)

    def create_key(self, name: str, idempotency_key: str) -> dict[str, Any]:
        return self._request("POST", "/v1/account/keys/create", body={"name": name, "idempotency_key": idempotency_key})

    def rotate_key(self, key_id: str, grace_hours: int, idempotency_key: str) -> dict[str, Any]:
        return self._request("POST", f"/v1/account/keys/rotate/{key_id}", body={"grace_hours": grace_hours, "idempotency_key": idempotency_key})

    def revoke_key(self, key_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/v1/account/keys/revoke/{key_id}")


def client_from_environment() -> InfraiClient:
    return InfraiClient.from_environment()


def main() -> None:
    events = [
        MediaUsage("creator_17", "asset_42", "job_9", 5_242_880, True),
        MediaUsage("creator_17", "asset_43", "job_10", 2_097_152, False),
    ]
    print(asdict(meter_delivery(events)[0]))


if __name__ == "__main__":
    main()
