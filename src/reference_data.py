"""Loads and indexes the equipment registry + flight schedule.

Exposes the crosswalk that the raw BHS feeds lack: mapping between alarm
``asset-name`` values (e.g. ``CHUTE 13``) and bag-event ``location`` codes
(e.g. ``MU-049``), plus the conveyance topology (``feeds_into``) used to decide
which make-ups and flights a fault degrades.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

_REF_DIR = Path(__file__).resolve().parent.parent / "reference"


@dataclass(frozen=True)
class Equipment:
    equipment_id: str
    alarm_asset_name: str
    bag_event_location_code: str
    equipment_type: str
    process_step: str
    terminal: str
    sorter: str | None
    line: str
    feeds_into: tuple[str, ...]


@dataclass(frozen=True)
class Flight:
    flight_id: str
    carrier: str
    flight_number: str
    destination: str
    std: str
    make_up_id: str
    sorter: str
    class_of_travel: str
    planned_bags: int


class ReferenceData:
    def __init__(self, equipment: list[Equipment], flights: list[Flight],
                 airport: str, terminal: str, bank_start: str):
        self.equipment = equipment
        self.flights = flights
        self.airport = airport
        self.terminal = terminal
        self.bank_start = bank_start

        self._by_id = {e.equipment_id: e for e in equipment}
        self._by_alarm_name = {e.alarm_asset_name: e for e in equipment}
        # A location code can map to several assets; keep the first (discharge).
        self._by_location: dict[str, Equipment] = {}
        for e in equipment:
            self._by_location.setdefault(e.bag_event_location_code, e)

    # ----- lookups -----------------------------------------------------
    def by_id(self, equipment_id: str) -> Equipment | None:
        return self._by_id.get(equipment_id)

    def by_alarm_name(self, asset_name: str) -> Equipment | None:
        return self._by_alarm_name.get(asset_name)

    def by_location(self, location_code: str) -> Equipment | None:
        return self._by_location.get(location_code)

    def equipment_for_process_step(self, step: str, sorter: str | None = None) -> list[Equipment]:
        return [e for e in self.equipment
                if e.process_step == step and (sorter is None or e.sorter == sorter)]

    # ----- crosswalk / topology ---------------------------------------
    def location_for_alarm_asset(self, asset_name: str) -> str | None:
        eq = self.by_alarm_name(asset_name)
        return eq.bag_event_location_code if eq else None

    def make_ups_fed_by_sorter(self, sorter: str) -> list[Equipment]:
        return [e for e in self.equipment
                if e.equipment_type == "makeup_unit" and e.sorter == sorter]

    def flights_on_make_up(self, make_up_id: str) -> list[Flight]:
        return [f for f in self.flights if f.make_up_id == make_up_id]

    def flights_on_sorter(self, sorter: str) -> list[Flight]:
        return [f for f in self.flights if f.sorter == sorter]

    def flights_directly_fed_by_asset(self, asset_name: str) -> list[Flight]:
        """Flights whose make-up is directly fed by the given (chute) asset."""
        eq = self.by_alarm_name(asset_name)
        if not eq:
            return []
        fed = set(eq.feeds_into)
        return [f for f in self.flights if f.make_up_id in fed]


def _load_json(name: str) -> dict[str, Any]:
    with (_REF_DIR / name).open(encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=1)
def load_reference_data() -> ReferenceData:
    reg = _load_json("equipment_registry.json")
    sched = _load_json("flight_schedule.json")

    equipment = [
        Equipment(
            equipment_id=r["equipment_id"],
            alarm_asset_name=r["alarm_asset_name"],
            bag_event_location_code=r["bag_event_location_code"],
            equipment_type=r["equipment_type"],
            process_step=r["process_step"],
            terminal=r["terminal"],
            sorter=r.get("sorter"),
            line=r["line"],
            feeds_into=tuple(r.get("feeds_into", [])),
        )
        for r in reg["dim_equipment"]
    ]

    flights = [
        Flight(
            flight_id=f["flight_id"],
            carrier=f["carrier"],
            flight_number=f["flight_number"],
            destination=f["destination"],
            std=f["std"],
            make_up_id=f["make_up_id"],
            sorter=f["sorter"],
            class_of_travel=f["class_of_travel"],
            planned_bags=f["planned_bags"],
        )
        for f in sched["flights"]
    ]

    return ReferenceData(
        equipment=equipment,
        flights=flights,
        airport=reg.get("airport", "lis"),
        terminal=reg.get("terminal", "T1"),
        bank_start=sched["bank_start"],
    )
