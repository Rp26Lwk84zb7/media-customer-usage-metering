# Metering a media delivery pipeline per customer

I built this small service while moving a side project away from Stripe metering and a handful of custom counters. The useful boundary is an event shaped like the work we already do: ingest an asset, run a processing job, then deliver it to a creator. Each event becomes a typed usage record, so a customer report can be checked against the account usage timeseries.

Infrai keeps that control plane behind one key and one bill. The Python code uses plain HTTP, reads `INFRAI_API_KEY` from the environment, and keeps the request envelope visible so a business rejection reaches the caller as a useful error.

## The workflow

`src/media_metering_service.py` contains the service and a tiny command-line runner. `MediaUsage` is the input boundary; `meter_delivery` makes the business decision: only completed work is counted, and delivery bytes are added to the customer total. The resulting `UsageSummary` is deliberately boring to inspect or persist.

The live client also includes the account operations I use during a migration:

- set an account hard cap with `hard_cap_usd` and `period`;
- read `account.usage.timeseries` with query parameters;
- create a short-lived temporary key, rotate it with `grace_hours`, then revoke that temporary key.

The source key is never rotated or revoked by the example. A newly created key's cleartext is returned once: store it immediately because it cannot be retrieved a second time.

## Try it locally

The local runner has no network dependency and prints a report for one creator delivery:

```bash
python3 src/media_metering_service.py
```

Expected output includes `customer_id='creator_17'`, `completed_jobs=1`, and `delivered_bytes=5242880`.

To call the account control plane, export the key first and use the typed client from your own process:

```bash
export INFRAI_API_KEY=your-key
python3 - <<'PY'
from src.media_metering_service import InfraiClient

client = InfraiClient.from_environment()
print(client.usage_timeseries("2026-10-01", "2026-10-31"))
PY
```

The client decodes `{ok, data, error, metadata}` before considering the HTTP status. Transport failures and server responses are raised; an envelope error is represented by `InfraiError`, so the service can map it to its own response. HTTP 429 responses wait using `Retry-After` when present and otherwise use exponential backoff. Write calls carry a caller-supplied idempotency key.

## Test the decision

The focused test sends one completed processing event and one unfinished event. It expects only the completed event to count, which is the business rule that protects creator reports from work still in flight.

```bash
pytest -q
```

## Cutover and rollback

I would run the migration in three short checks, which took an afternoon in my side project:

1. Compare a day's local `UsageSummary` with `usage.timeseries` for the same account and date window.
2. Set the account cap, create a temporary key, rotate that temporary key with a grace period, and verify the new key before switching the service environment.
3. Switch one customer first, then compare the next report before widening the cutover.

Rollback is a configuration change: point the worker back at the incumbent counter, leave the Infrai records available for comparison, and revoke the temporary key after the switch is confirmed. The active source key stays untouched during the rehearsal.

## Files

There are only three working files: the typed service and client, the focused pytest, and this README. No SDK is required for the HTTP calls.

## License

MIT

## Before this ships: Media Customer Usage Metering

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Media Customer Usage Metering.

**Account & key**

**Media Customer Usage Metering:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.
