"""Scripted incident timeline + equipment alarm generation.

Produces the background equipment alarms and, most importantly, the scripted
Chute 13 (Sorter 2) FAULT that is the demo's payload:

    * T+2:30  CHUTE 13 -> FAULT ("Chute full" / "Chute Cheia")
    * repeated "chute full" alarms while the fault is active
    * T+4:30  optional auto-clear (recovery)

The :class:`Incident` returned by :func:`build_incident` is shared with the
journey simulator so bag dwell times and read-rates degrade coherently while
the fault is active.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from . import config
from .models import SystemAlarmEvent
from .reference_data import Equipment, Flight, ReferenceData


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def iso_s(dt: datetime) -> str:
    """Second-resolution ISO-8601 with Z (matches alarm sample)."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class Incident:
    enabled: bool
    asset: Equipment | None
    sorter: str
    start_dt: datetime
    clear_dt: datetime | None
    affected_make_up_ids: frozenset[str]
    directly_fed_make_up_ids: frozenset[str]

    def is_active(self, dt: datetime) -> bool:
        if not self.enabled or dt < self.start_dt:
            return False
        if self.clear_dt is None:
            return True
        return dt < self.clear_dt

    def affects_flight(self, flight: Flight, dt: datetime) -> bool:
        return self.is_active(dt) and flight.make_up_id in self.affected_make_up_ids


def build_incident(ref: ReferenceData) -> Incident:
    inc = config.INCIDENT
    bank_start = _parse(ref.bank_start)

    if not inc.enabled:
        return Incident(False, None, inc.fault_sorter, bank_start, None,
                        frozenset(), frozenset())

    asset = ref.by_alarm_name(inc.fault_asset_name)
    start_dt = bank_start + inc.fault_at
    clear_dt = (bank_start + inc.clear_at) if (inc.auto_clear and inc.clear_at) else None

    # Everything on the faulted sorter backs up; the chute's own make-ups are hit hardest.
    affected = {e.equipment_id for e in ref.make_ups_fed_by_sorter(inc.fault_sorter)}
    directly = set(asset.feeds_into) if asset else set()

    return Incident(
        enabled=True,
        asset=asset,
        sorter=inc.fault_sorter,
        start_dt=start_dt,
        clear_dt=clear_dt,
        affected_make_up_ids=frozenset(affected),
        directly_fed_make_up_ids=frozenset(directly),
    )


def _alarm(ref: ReferenceData, asset: Equipment, event_key: str, text: str,
           category: str, prio: str, start_dt: datetime,
           end_dt: datetime | None, state: str, subarea: str,
           asset_type: str, source_id: str) -> SystemAlarmEvent:
    duration = None
    if end_dt is not None:
        duration = round((end_dt - start_dt).total_seconds(), 1)
    return SystemAlarmEvent(
        source_id=source_id,
        event_key=event_key,
        asset_name=asset.alarm_asset_name,
        asset_type=asset_type,
        airport=ref.airport,
        terminal=ref.terminal,
        area=ref.terminal,
        subarea=subarea,
        category=category,
        event_prio=prio,
        start=iso_s(start_dt),
        end=iso_s(end_dt) if end_dt else None,
        event_time=iso_s(start_dt if end_dt is None else end_dt),
        duration=duration,
        state=state,
        text=text,
    )


# Background alarm catalogue (event-key, text, category, prio).
_BACKGROUND_ALARMS = [
    ("Fotocelula Bloqueada", "Photocell blocked", "WARNING", "AMARELO"),
    ("Sobrecarga Motor", "Motor overload", "FAULT", "VERMELHO"),
    ("Emergencia Accionada", "E-stop pressed", "FAULT", "VERMELHO"),
    ("Desalinhamento Bagagem", "Bag misaligned", "WARNING", "AMARELO"),
    ("Porta Aberta", "Guard door open", "WARNING", "AMARELO"),
    ("Velocidade Reduzida", "Reduced speed", "INFO", "VERDE"),
]


def generate_alarms(ref: ReferenceData, incident: Incident,
                    rng: random.Random) -> list[tuple[datetime, SystemAlarmEvent]]:
    """Return timestamped background alarms + the scripted Chute 13 fault."""
    inc_cfg = config.INCIDENT
    bank_start = _parse(ref.bank_start)
    out: list[tuple[datetime, SystemAlarmEvent]] = []

    # Duration of the bank we generate alarms over (cover the induction window
    # plus a tail so late bags/recovery are represented).
    span_min = config.GEN.bank_induction_window_min + 4.0
    span_s = span_min * 60.0

    # --- background alarms across random equipment ---------------------
    alarmable = [e for e in ref.equipment
                 if e.equipment_type in ("chute", "sorter", "ebs", "screening", "makeup_unit")]
    n_bg = int(config.GEN.background_alarm_rate_per_min * span_min)
    for _ in range(n_bg):
        eq = rng.choice(alarmable)
        key, text, cat, prio = rng.choice(_BACKGROUND_ALARMS)
        t0 = bank_start + timedelta(seconds=rng.uniform(0, span_s))
        active = rng.random() < 0.35
        if active:
            out.append((t0, _alarm(ref, eq, key, text, cat, prio, t0, None, "Active",
                                   f"{eq.sorter or ref.terminal}", eq.equipment_type.upper(), _rand_source(rng))))
        else:
            dur = rng.uniform(5, 90)
            t1 = t0 + timedelta(seconds=dur)
            out.append((t1, _alarm(ref, eq, key, text, cat, prio, t0, t1, "Closed",
                                   f"{eq.sorter or ref.terminal}", eq.equipment_type.upper(), _rand_source(rng))))

    # --- scripted Chute 13 fault --------------------------------------
    if incident.enabled and incident.asset is not None:
        asset = incident.asset
        # onset FAULT
        out.append((incident.start_dt, _alarm(
            ref, asset, inc_cfg.fault_event_key, inc_cfg.fault_text, "FAULT", "VERDE",
            incident.start_dt, None, "Active", inc_cfg.fault_subarea,
            inc_cfg.fault_asset_type, inc_cfg.fault_source_id)))

        # repeated "chute full" alarms while active
        end = incident.clear_dt or (incident.start_dt + timedelta(seconds=span_s))
        active_s = (end - incident.start_dt).total_seconds()
        n_rep = int(inc_cfg.repeat_alarm_rate_per_min * active_s / 60.0)
        for _ in range(n_rep):
            tr = incident.start_dt + timedelta(seconds=rng.uniform(1, max(1.0, active_s)))
            out.append((tr, _alarm(
                ref, asset, inc_cfg.fault_event_key, inc_cfg.fault_text, "FAULT", "VERDE",
                tr, None, "Active", inc_cfg.fault_subarea,
                inc_cfg.fault_asset_type, inc_cfg.fault_source_id)))

        # recovery / clear
        if incident.clear_dt is not None:
            out.append((incident.clear_dt, _alarm(
                ref, asset, inc_cfg.fault_event_key, "Chute cleared", "FAULT", "VERDE",
                incident.start_dt, incident.clear_dt, "Closed", inc_cfg.fault_subarea,
                inc_cfg.fault_asset_type, inc_cfg.fault_source_id)))

    out.sort(key=lambda x: x[0])
    return out


def _rand_source(rng: random.Random) -> str:
    return str(rng.randint(30_000_000, 30_999_999))
