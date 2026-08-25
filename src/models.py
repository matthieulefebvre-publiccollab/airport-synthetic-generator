"""Dataclasses for the record families the simulator emits.

Python identifiers can't contain hyphens, so fields use snake_case and each
model exposes ``to_body()`` that renders the *exact* hyphenated vendor shape
that goes inside the envelope ``body``.

Families:
  * bag-event            -> BagEvent
  * system-alarm-event   -> SystemAlarmEvent
  * flight-leg           -> FlightLeg           (master)
  * bag-tag              -> BagTag              (master)
  * report-flight.fblb   -> ReportFlightFblb    (KPI master)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


# --------------------------------------------------------------------------- #
# bag-event
# --------------------------------------------------------------------------- #
@dataclass
class OutboundSegment:
    carrier: str
    flight_number: str
    state: str = "ASSIGNED"
    class_of_travel: str = "Y"

    def to_body(self) -> dict[str, Any]:
        return {
            "identifier": {"carrier": self.carrier, "flight-number": self.flight_number},
            "state": self.state,
            "class-of-travel": self.class_of_travel,
        }


@dataclass
class BagEvent:
    family: str = field(default="bag-event", init=False)

    event_time: str = ""
    bag_id: str = ""
    tag: str = ""
    global_id: str = ""
    tracking_point_type: str = ""
    location: str = ""
    event_type: str = "BAG_TRACKING_EVENT"
    direction: str = "OUTBOUND"
    source: str = "SMC"
    state: str = "ACTIVE"
    screening_level: int = 1
    cleared: bool = True
    outbound_segment: Optional[OutboundSegment] = None
    is_rush_bag: bool = False

    def to_body(self) -> dict[str, Any]:
        return {
            "event-time": self.event_time,
            "bag-id": self.bag_id,
            "tag": self.tag,
            "global-id": self.global_id,
            "tracking-point-type": self.tracking_point_type,
            "location": self.location,
            "event-type": self.event_type,
            "direction": self.direction,
            "source": self.source,
            "state": self.state,
            "screening-level": self.screening_level,
            "cleared": self.cleared,
            "outbound-segment": self.outbound_segment.to_body() if self.outbound_segment else None,
            "is-rush-bag": self.is_rush_bag,
        }


# --------------------------------------------------------------------------- #
# system-alarm-event
# --------------------------------------------------------------------------- #
@dataclass
class SystemAlarmEvent:
    family: str = field(default="system-alarm-event", init=False)

    source_id: str = ""
    event_key: str = ""
    asset_name: str = ""
    asset_type: str = ""
    airport: str = "lis"
    terminal: str = "T1"
    area: str = "T1"
    subarea: str = ""
    category: str = "FAULT"
    event_prio: str = "VERDE"
    start: str = ""
    end: Optional[str] = None
    event_time: str = ""
    duration: Optional[float] = None
    state: str = "Active"
    text: str = ""
    sla_relevant: bool = True
    closed_by: Optional[str] = None

    def to_body(self) -> dict[str, Any]:
        return {
            "sourceId": self.source_id,
            "event-key": self.event_key,
            "asset-name": self.asset_name,
            "asset-type": self.asset_type,
            "airport": self.airport,
            "terminal": self.terminal,
            "area": self.area,
            "subarea": self.subarea,
            "category": self.category,
            "event-prio": self.event_prio,
            "start": self.start,
            "end": self.end,
            "event-time": self.event_time,
            "duration": self.duration,
            "state": self.state,
            "text": self.text,
            "project-properties": {"closedBy": self.closed_by, "slaRelevant": self.sla_relevant},
        }


# --------------------------------------------------------------------------- #
# Masters / KPI records
# --------------------------------------------------------------------------- #
@dataclass
class FlightLeg:
    family: str = field(default="flight-leg", init=False)

    flight_id: str = ""
    carrier: str = ""
    flight_number: str = ""
    destination: str = ""
    std: str = ""
    make_up_id: str = ""
    sorter: str = ""
    class_of_travel: str = "Y"
    state: str = "OPEN"
    report_time: str = ""

    def to_body(self) -> dict[str, Any]:
        return {
            "flight-id": self.flight_id,
            "identifier": {"carrier": self.carrier, "flight-number": self.flight_number},
            "destination": self.destination,
            "std": self.std,
            "make-up-id": self.make_up_id,
            "sorter": self.sorter,
            "class-of-travel": self.class_of_travel,
            "state": self.state,
            "report-time": self.report_time,
        }


@dataclass
class BagTag:
    family: str = field(default="bag-tag", init=False)

    bag_id: str = ""
    tag: str = ""
    global_id: str = ""
    flight_id: str = ""
    carrier: str = ""
    flight_number: str = ""
    is_rush_bag: bool = False
    is_transfer: bool = False
    report_time: str = ""

    def to_body(self) -> dict[str, Any]:
        return {
            "bag-id": self.bag_id,
            "tag": self.tag,
            "global-id": self.global_id,
            "flight-id": self.flight_id,
            "identifier": {"carrier": self.carrier, "flight-number": self.flight_number},
            "is-rush-bag": self.is_rush_bag,
            "is-transfer": self.is_transfer,
            "report-time": self.report_time,
        }


@dataclass
class ReportFlightFblb:
    """First-bag / last-bag / read-rate KPI report per flight."""
    family: str = field(default="report-flight.fblb", init=False)

    flight_id: str = ""
    carrier: str = ""
    flight_number: str = ""
    make_up_id: str = ""
    sorter: str = ""
    read_rate: float = 0.0
    total_bags_planned: int = 0
    total_bags_read: int = 0
    total_bags_missing: int = 0
    first_bag: Optional[str] = None
    last_bag: Optional[str] = None
    report_time: str = ""

    def to_body(self) -> dict[str, Any]:
        return {
            "flight-id": self.flight_id,
            "identifier": {"carrier": self.carrier, "flight-number": self.flight_number},
            "make-up-id": self.make_up_id,
            "sorter": self.sorter,
            "read-rate": round(self.read_rate, 4),
            "total-bags-planned": self.total_bags_planned,
            "total-bags-read": self.total_bags_read,
            "total-bags-missing": self.total_bags_missing,
            "first-bag": self.first_bag,
            "last-bag": self.last_bag,
            "report-time": self.report_time,
        }
