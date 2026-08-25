"""Per-bag journey simulation.

Each bag emits a realistic ordered sequence of bag-tracking events with
plausible dwell gaps between tracking points:

    ATR -> TRACKING_CELL -> EBS_IN -> EBS_OUT -> SCREENING -> MUP_DISCHARGE

Transfer bags terminate at TRANSFER_MUP_DISCHARGE instead. Location codes are
resolved from the equipment registry per the bag's sorter/make-up, so alarms
and bag events share a consistent physical topology.

While the Chute 13 fault is active, bags routed to Sorter 2 make-ups back up:
their EBS_OUT dwell is inflated and a share of them miss the flight (never
reach MUP_DISCHARGE), which later shows up as a Sorter 2 read-rate dip.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import config
from .alarm_simulator import Incident
from .models import BagEvent, OutboundSegment
from .reference_data import Flight, ReferenceData


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def iso_ms(dt: datetime) -> str:
    """Millisecond-resolution ISO-8601 with Z (matches bag-event sample)."""
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


_LOCAL_STEPS = ["ATR", "TRACKING_CELL", "EBS_IN", "EBS_OUT", "SCREENING", "MUP_DISCHARGE"]
_TRANSFER_STEPS = ["ATR", "TRACKING_CELL", "EBS_IN", "EBS_OUT", "SCREENING", "TRANSFER_MUP_DISCHARGE"]


@dataclass
class Bag:
    bag_id: str
    tag: str
    global_id: str
    flight: Flight
    is_rush: bool
    is_transfer: bool
    missing: bool = False
    read_at_makeup: bool = False
    first_seen: datetime | None = None
    makeup_time: datetime | None = None
    events: list[tuple[datetime, BagEvent]] = field(default_factory=list)


class _LocationResolver:
    """Resolves a bag-event location string for a (step, flight) pair."""

    def __init__(self, ref: ReferenceData):
        self._ref = ref
        self._atr = self._first_loc("ATR")
        self._tc = self._first_loc("TRACKING_CELL")

    def _first_loc(self, step: str) -> str:
        eq = self._ref.equipment_for_process_step(step)
        return eq[0].bag_event_location_code if eq else step

    def _ebs(self, sorter: str) -> str:
        for e in self._ref.equipment_for_process_step("EBS_IN", sorter):
            return e.bag_event_location_code
        return "VS201508UPPER"

    def _screening(self, sorter: str) -> str:
        for e in self._ref.equipment_for_process_step("SCREENING", sorter):
            return e.bag_event_location_code
        return "RTT: 09"

    def _makeup(self, flight: Flight) -> str:
        eq = self._ref.by_id(flight.make_up_id)
        code = eq.bag_event_location_code if eq else "MU-049"
        return f"{code} -  {flight.sorter}"

    def location(self, step: str, flight: Flight) -> str:
        if step == "ATR":
            return self._atr
        if step == "TRACKING_CELL":
            return self._tc
        if step in ("EBS_IN", "EBS_OUT"):
            return self._ebs(flight.sorter)
        if step == "SCREENING":
            return self._screening(flight.sorter)
        return self._makeup(flight)  # MUP_DISCHARGE / TRANSFER_MUP_DISCHARGE


def _flight_bag_counts(ref: ReferenceData) -> dict[str, int]:
    flights = ref.flights
    total_planned = sum(f.planned_bags for f in flights)
    target = config.GEN.approx_total_bags
    if target and total_planned:
        factor = target / total_planned
        return {f.flight_id: max(1, round(f.planned_bags * factor)) for f in flights}
    return {f.flight_id: f.planned_bags for f in flights}


def generate_bags(ref: ReferenceData, incident: Incident,
                  rng: random.Random) -> list[Bag]:
    gen = config.GEN
    bank_start = _parse(ref.bank_start)
    window_s = gen.bank_induction_window_min * 60.0
    resolver = _LocationResolver(ref)

    flights = ref.flights
    if gen.num_flights is not None:
        flights = flights[: gen.num_flights]
    counts = _flight_bag_counts(ref)

    # Deterministic 10-digit IATA-style license-plate tag, incrementing.
    tag_counter = 47_100_879
    bank_date = bank_start.strftime("%Y%m%d")
    airport_up = ref.airport.upper()

    bags: list[Bag] = []
    for flight in flights:
        for _ in range(counts[flight.flight_id]):
            tag = f"{tag_counter:010d}"
            tag_counter += 1
            global_id = str(rng.randint(1_000_000_000, 1_999_999_999))
            is_transfer = rng.random() < gen.transfer_fraction
            is_rush = rng.random() < gen.rush_fraction
            rec_kind = "TRF" if is_transfer else "REC"
            bag_id = (f"{flight.carrier}{flight.flight_number}-{bank_date}-"
                      f"{airport_up}-{rec_kind}-{tag}")

            bag = Bag(
                bag_id=bag_id, tag=tag, global_id=global_id, flight=flight,
                is_rush=is_rush, is_transfer=is_transfer,
            )
            _simulate_bag(bag, resolver, incident, bank_start, window_s, rng)
            bags.append(bag)

    return bags


def _simulate_bag(bag: Bag, resolver: _LocationResolver, incident: Incident,
                  bank_start: datetime, window_s: float, rng: random.Random) -> None:
    gen = config.GEN
    flight = bag.flight
    steps = _TRANSFER_STEPS if bag.is_transfer else _LOCAL_STEPS

    t = bank_start + timedelta(seconds=rng.uniform(0.0, window_s))
    bag.first_seen = t

    # Decide "missing" using the projected time the bag would reach EBS_OUT,
    # so fault-window Sorter-2 bags miss more.
    miss_prob = gen.miss_fraction
    seg = OutboundSegment(
        carrier=flight.carrier, flight_number=flight.flight_number,
        state="ASSIGNED", class_of_travel=flight.class_of_travel,
    )

    for idx, step in enumerate(steps):
        # Emit event at time t.
        ev = BagEvent(
            event_time=iso_ms(t),
            bag_id=bag.bag_id,
            tag=bag.tag,
            global_id=bag.global_id,
            tracking_point_type=step,
            location=resolver.location(step, flight),
            direction="OUTBOUND",
            source="SMC",
            state="ACTIVE",
            screening_level=1,
            cleared=True if step != "SCREENING" else rng.random() > 0.01,
            outbound_segment=seg,
            is_rush_bag=bag.is_rush,
        )
        bag.events.append((t, ev))

        if step in ("MUP_DISCHARGE", "TRANSFER_MUP_DISCHARGE"):
            bag.read_at_makeup = True
            bag.makeup_time = t
            break

        # Compute dwell to the next step.
        low, high = gen.dwell_seconds.get(step, (5, 15))
        dwell = rng.uniform(low, high)

        # Incident degradation: Sorter-2 bags back up at EBS_OUT while faulted.
        if step == "EBS_OUT" and incident.affects_flight(flight, t):
            dwell *= config.INCIDENT.ebs_out_dwell_multiplier
            miss_prob += gen.fault_extra_miss_fraction

        # After EBS_OUT dwell is known, decide whether this bag misses the flight.
        if step == "EBS_OUT":
            if rng.random() < miss_prob:
                bag.missing = True
                # Bag stalls at EBS_OUT and never reaches make-up; stop emitting.
                break

        t = t + timedelta(seconds=dwell)
