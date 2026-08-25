"""Master + KPI record generation.

Emits the low-frequency master/KPI records that feed the dashboard tiles:

  * flight-leg          -- one per flight (business reference)
  * bag-tag             -- one per bag (tag registration)
  * report-flight.fblb  -- per-flight KPI report with read-rate, first-bag,
                           last-bag and total-bags-missing, computed from the
                           simulated bag journeys.

Because Sorter 2 bags miss the flight while Chute 13 is faulted, the Sorter 2
flights' read-rate dips and total-bags-missing rises -- visible in the tiles.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from . import config
from .journey_simulator import Bag, iso_ms
from .models import BagTag, FlightLeg, ReportFlightFblb
from .reference_data import ReferenceData


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def generate_masters(ref: ReferenceData, bags: list[Bag],
                     rng: random.Random) -> list[tuple[datetime, object]]:
    bank_start = _parse(ref.bank_start)
    out: list[tuple[datetime, object]] = []

    # ---- flight-leg: one per flight, at bank start -------------------
    flights = {f.flight_id: f for f in ref.flights}
    for f in ref.flights:
        leg = FlightLeg(
            flight_id=f.flight_id, carrier=f.carrier, flight_number=f.flight_number,
            destination=f.destination, std=f.std, make_up_id=f.make_up_id,
            sorter=f.sorter, class_of_travel=f.class_of_travel, state="OPEN",
            report_time=iso_ms(bank_start),
        )
        out.append((bank_start, leg))

    # ---- bag-tag: one per bag, at first-seen -------------------------
    for b in bags:
        t = b.first_seen or bank_start
        out.append((t, BagTag(
            bag_id=b.bag_id, tag=b.tag, global_id=b.global_id,
            flight_id=b.flight.flight_id, carrier=b.flight.carrier,
            flight_number=b.flight.flight_number, is_rush_bag=b.is_rush,
            is_transfer=b.is_transfer, report_time=iso_ms(t),
        )))

    # ---- report-flight.fblb: per-flight KPI report -------------------
    by_flight: dict[str, list[Bag]] = {}
    for b in bags:
        by_flight.setdefault(b.flight.flight_id, []).append(b)

    for flight_id, fbags in by_flight.items():
        f = flights[flight_id]
        planned = len(fbags)
        read_times = [b.makeup_time for b in fbags if b.read_at_makeup and b.makeup_time]
        read = len(read_times)
        missing = sum(1 for b in fbags if b.missing)
        read_rate = (read / planned) if planned else 0.0
        first_bag = min(read_times) if read_times else None
        last_bag = max(read_times) if read_times else None

        # Report is published shortly after the last bag is read (or bank end).
        report_dt = (last_bag or bank_start) + timedelta(seconds=rng.uniform(3, 12))

        out.append((report_dt, ReportFlightFblb(
            flight_id=f.flight_id, carrier=f.carrier, flight_number=f.flight_number,
            make_up_id=f.make_up_id, sorter=f.sorter,
            read_rate=read_rate,
            total_bags_planned=planned,
            total_bags_read=read,
            total_bags_missing=missing,
            first_bag=iso_ms(first_bag) if first_bag else None,
            last_bag=iso_ms(last_bag) if last_bag else None,
            report_time=iso_ms(report_dt),
        )))

    out.sort(key=lambda x: x[0])
    return out
