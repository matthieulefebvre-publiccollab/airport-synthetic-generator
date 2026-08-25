"""Time-compressed replay of the departure bank.

Orchestration:
  1. Seed a single deterministic RNG (fixed order of consumption => reproducible).
  2. Load reference data, build the scripted incident.
  3. Generate bag journeys, equipment alarms, and master/KPI records.
  4. Merge everything on the simulated timeline and sort.
  5. Wrap each record in the routing envelope and replay it through the Kafka
     producer, sleeping (simulated-time gap / time_compression) between records.

Run:
    python -m src.replay                 # dry-run to stdout by default
    BHS_DRY_RUN=false python -m src.replay
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone

from . import config
from .alarm_simulator import build_incident, generate_alarms, iso_s
from .journey_simulator import generate_bags, iso_ms
from .kpi_simulator import generate_masters
from .envelope import wrap
from .producer import Producer
from .reference_data import load_reference_data

# Determinism: a stdlib Random is fully reproducible from a seed.
import random


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def build_timeline(rng: random.Random):
    """Return (sorted_records, summary) where each record is (dt, family, body)."""
    ref = load_reference_data()
    # Optionally anchor the whole bank to "now" so a dashboard's default (past)
    # time-range picker covers the data instead of a fixed future date. This
    # also rebases every flight's STD by the same delta so no July-13 (the
    # schedule's authored date) leaks into flight-leg / report records.
    if config.ANCHOR_NOW:
        from dataclasses import replace as _dc_replace
        orig = _parse(ref.bank_start)
        now_dt = datetime.now(timezone.utc).replace(microsecond=0)
        delta = now_dt - orig

        def _shift(ts: str) -> str:
            return (_parse(ts) + delta).strftime("%Y-%m-%dT%H:%M:%SZ")

        ref.bank_start = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        ref.flights = [_dc_replace(f, std=_shift(f.std)) for f in ref.flights]

    incident = build_incident(ref)

    # Fixed consumption order keeps the whole run deterministic.
    bags = generate_bags(ref, incident, rng)
    alarms = generate_alarms(ref, incident, rng)
    masters = generate_masters(ref, bags, rng)

    records: list[tuple[datetime, str, dict]] = []
    for b in bags:
        for dt, ev in b.events:
            records.append((dt, ev.family, ev.to_body()))
    for dt, al in alarms:
        records.append((dt, al.family, al.to_body()))
    for dt, m in masters:
        records.append((dt, m.family, m.to_body()))

    records.sort(key=lambda r: r[0])

    summary = {
        "seed": config.SEED,
        "flights": len(ref.flights) if config.GEN.num_flights is None else config.GEN.num_flights,
        "bags": len(bags),
        "bags_missing": sum(1 for b in bags if b.missing),
        "bag_events": sum(len(b.events) for b in bags),
        "alarms": len(alarms),
        "masters": len(masters),
        "records": len(records),
        "bank_start": ref.bank_start,
        "incident_enabled": incident.enabled,
        "incident_asset": incident.asset.alarm_asset_name if incident.asset else None,
        "incident_start": iso_s(incident.start_dt) if incident.enabled else None,
        "incident_clear": iso_s(incident.clear_dt) if (incident.enabled and incident.clear_dt) else None,
    }
    return records, summary


def replay(no_wait: bool | None = None) -> dict:
    rng = random.Random(config.SEED)
    records, summary = build_timeline(rng)

    wait = config.REPLAY.no_wait if no_wait is None else no_wait
    comp = config.REPLAY.time_compression
    cap = config.REPLAY.max_sleep_seconds

    _print_header(summary)

    producer = Producer()
    try:
        prev: datetime | None = None
        for seq, (dt, family, body) in enumerate(records):
            if not wait and prev is not None:
                gap = (dt - prev).total_seconds() / comp
                if gap > 0:
                    time.sleep(min(gap, cap))
            prev = dt
            envelope = wrap(family, iso_ms(dt), body, seq)
            producer.produce(envelope)
        producer.flush()
    finally:
        producer.close()

    _print_footer(summary)
    return summary


def _print_header(s: dict) -> None:
    print("=" * 72)
    print(" Vanderlande BHS simulator - departure bank replay")
    print("=" * 72)
    print(f" seed            : {s['seed']}")
    print(f" bank_start      : {s['bank_start']}")
    print(f" flights / bags  : {s['flights']} / {s['bags']}  (missing={s['bags_missing']})")
    print(f" records total   : {s['records']}  "
          f"(bag-events={s['bag_events']}, alarms={s['alarms']}, masters={s['masters']})")
    if s["incident_enabled"]:
        print(f" INCIDENT        : {s['incident_asset']} FAULT "
              f"{s['incident_start']} -> clear {s['incident_clear']}")
    print("-" * 72)


def _print_footer(s: dict) -> None:
    print("-" * 72)
    print(f" done: replayed {s['records']} enveloped records to "
          f"topic '{config.KAFKA.topic}'"
          f"{' (dry-run)' if config.KAFKA.dry_run else ''}")
    print("=" * 72)


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay the BHS departure bank.")
    parser.add_argument("--no-wait", action="store_true",
                        help="Emit as fast as possible (no time-compressed sleeps).")
    parser.add_argument("--flights", type=int, default=None,
                        help="Override number of flights (N).")
    parser.add_argument("--bags", type=int, default=None,
                        help="Override approx total bags (~M).")
    args = parser.parse_args()

    # Late overrides of the frozen config for CLI ergonomics.
    if args.flights is not None:
        object.__setattr__(config.GEN, "num_flights", args.flights)
    if args.bags is not None:
        object.__setattr__(config.GEN, "approx_total_bags", args.bags)

    replay(no_wait=args.no_wait)


if __name__ == "__main__":
    main()
