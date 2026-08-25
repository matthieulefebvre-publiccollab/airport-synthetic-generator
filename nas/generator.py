"""Deterministic generator for synthetic NAS/FIXM flight messages.

Given a seeded RNG it builds a batch of :class:`nas.models.Flight` objects (one
per active flight) plus a replay timeline ordered by message ``timestamp`` so a
publisher can pace them in wall-clock like the BHS ``build_timeline``.

Public API:
    build_flights(rng, n, anchor) -> (list[Flight], summary)
    build_timeline(rng, n, anchor) -> (list[(datetime, topic_key, xml)], summary)
"""
from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone

from . import reference as ref
from .models import Capabilities, Flight, Waypoint


def _iso_ms(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def compact_xml(xml: str) -> str:
    """Collapse the pretty-printed document to a single physical line.

    ``Flight.to_xml`` emits indented, multi-line XML (nice for file samples).
    On the wire that trips line-splitting ingestion (Eventstream/Eventhouse
    direct ingestion treats the payload as newline-delimited and lands one row
    per line, shredding the message). Every element - including text nodes such
    as ``<pos>45.0 -25.0</pos>`` - is fully contained on its own line, so
    stripping each line and concatenating yields valid single-line XML with all
    text content preserved and no inter-tag whitespace.
    """
    return "".join(line.strip() for line in xml.splitlines())


def _iso_min(dt: datetime) -> str:
    """Runway/coordination times in the samples are minute-truncated, Z."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:00Z")


def _iso_s(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _route_text(rng: random.Random, dep: str, arr: str, arr_min_hint: str) -> str:
    """Plausible nasRouteText: DEP./.<fix><radial><dist>..FIX.AIRWAY.FIX..ARR/hhmm."""
    n = rng.randint(2, 5)
    fixes = rng.sample(ref.FIXES, k=min(n, len(ref.FIXES)))
    segs: list[str] = []
    for i, fx in enumerate(fixes):
        if i and rng.random() < 0.5:
            segs.append(rng.choice(ref.AIRWAYS))
        segs.append(fx)
    entry = f"{rng.choice(ref.COORD_FIXES)}{rng.randint(100, 359):03d}{rng.randint(20, 90):03d}"
    body = "..".join(segs)
    return f"{dep}./.{entry}..{body}..{arr}/{arr_min_hint}"


def _capabilities(rng: random.Random) -> Capabilities:
    return Capabilities(
        comm_other=rng.choice(ref.COMM_DATALINK),
        selcal=rng.choice(ref.SELCAL),
        comm_code=rng.choice(ref.COMM_CODES),
        datalink_code=rng.choice(ref.DATALINK_CODES),
        nav_other=rng.choice(ref.NAV_OTHER),
        nav_code=rng.choice(ref.NAV_CODES),
        pbn_code=rng.choice(ref.PBN_CODES),
        surv_other=rng.choice(ref.SURV_OTHER),
        surv_code=rng.choice(ref.SURV_CODES),
    )


def _waypoints(rng: random.Random, dep: ref.Airport, arr: ref.Airport,
               enroute_min: int, oceanic: bool) -> list[Waypoint]:
    """FIR-region waypoints (+ oceanic lat/lon points) with cumulative times."""
    wps: list[Waypoint] = []
    # Departure FIR shortly after entry.
    wps.append(Waypoint(elapsed_min=max(1, int(enroute_min * 0.05)),
                        fir=dep.fir if dep.centre else ref.AIRPORTS[dep.icao].fir))
    if oceanic:
        # Oakland oceanic entry, then interpolated lat/lon points, then dest FIR.
        wps.append(Waypoint(elapsed_min=int(enroute_min * 0.12), fir=ref.OCEANIC_FIR))
        n_pts = rng.randint(4, 8)
        for i in range(1, n_pts + 1):
            frac = 0.15 + (0.7 * i / (n_pts + 1))
            lat = dep.lat + (arr.lat - dep.lat) * frac
            lon = dep.lon + (arr.lon - dep.lon) * frac
            wps.append(Waypoint(elapsed_min=int(enroute_min * frac),
                                lat=round(lat), lon=round(lon)))
        wps.append(Waypoint(elapsed_min=int(enroute_min * 0.95), fir=arr.fir))
    else:
        # Domestic: 1-3 intermediate US FIRs then arrival FIR.
        mid = [a for a in ref.AIRPORTS.values() if a.centre and a.fir not in (dep.fir, arr.fir)]
        for i, mfir in enumerate(rng.sample(mid, k=min(rng.randint(1, 3), len(mid)))):
            frac = 0.25 + 0.2 * i
            wps.append(Waypoint(elapsed_min=int(enroute_min * frac), fir=mfir.fir))
        wps.append(Waypoint(elapsed_min=max(2, int(enroute_min * 0.9)), fir=arr.fir))
    wps.sort(key=lambda w: w.elapsed_min)
    return wps


def _build_one(rng: random.Random, now: datetime, seq: int) -> Flight:
    airline = rng.choice(ref.AIRLINES)
    ac = rng.choice(ref.AIRCRAFT)

    # Route endpoints. Cargo/long-haul carriers lean international.
    intl = rng.random() < (0.55 if ac.heavy else 0.12)
    if intl:
        dep_icao = rng.choice(ref.US_AIRPORTS)
        arr_icao = rng.choice(ref.INTL_AIRPORTS)
        if rng.random() < 0.5:                      # half inbound to US
            dep_icao, arr_icao = arr_icao, dep_icao
    else:
        dep_icao, arr_icao = rng.sample(ref.US_AIRPORTS, k=2)
    dep, arr = ref.AIRPORTS[dep_icao], ref.AIRPORTS[arr_icao]

    # Controlling centre: US departure's ARTCC, else US arrival's, else oceanic.
    oceanic = (dep.centre is None) or (arr.centre is None)
    centre = dep.centre or arr.centre or ref.OCEANIC_CENTRE

    # Timing. Message is emitted "now"; departure was a bit ago, arrival ahead.
    cruise = rng.randint(ac.cruise_lo, ac.cruise_hi)
    dist = ref.haversine_nm(dep, arr)
    enroute_min = max(35, int(dist / cruise * 60) + rng.randint(15, 45))
    dep_actual = now - timedelta(minutes=rng.randint(5, max(6, enroute_min // 3)))
    arr_est = dep_actual + timedelta(minutes=enroute_min)

    arr_hhmm = arr_est.strftime("%H%M")
    nas_route = _route_text(rng, dep_icao, arr_icao, arr_hhmm)
    atc_route = _route_text(rng, dep_icao, arr_icao, arr_hhmm) if rng.random() < 0.3 else None

    # supplementalData name/values (mirror the sample keys).
    src_time = now.strftime("%H_%M_%S")
    src_seq = now.strftime("%H%M%S") + f"{rng.randint(1000, 9999)}"
    fdps_gufi = f"us.fdps.{_iso_s(now - timedelta(minutes=rng.randint(20, 90)))}.000/{rng.randint(0, 20):02d}/{rng.randint(0, 0xFFF):03X}"
    name_values = [
        ("MSG_SEQ_NO", str(rng.randint(1_000_000, 90_000_000))),
        ("FDPS_GUFI", fdps_gufi),
        ("FLIGHT_PLAN_SEQ_NO", str(rng.randint(1, 9))),
        ("SOURCE_TIME_AND_SEQ", src_seq),
        ("SOURCE_TIME", src_time),
        ("FLIGHT_PLAN_REV_NO", f"{rng.randint(0, 5):02d}"),
    ]

    remarks = None
    if rng.random() < 0.4:
        bits = []
        if airline.cargo:
            bits.append("CARGO FLIGHT")
        bits.append("ACASII EQUIPPED TCAS")
        remarks = "|" + " ".join(bits)

    return Flight(
        centre=centre,
        timestamp=_iso_ms(now),
        nas_route_text=nas_route,
        atc_intended_route=atc_route,
        waypoints=_waypoints(rng, dep, arr, enroute_min, oceanic),
        model=ac.model,
        wake=ac.wake,
        perf=ac.perf,
        heavy=ac.heavy,
        aircraft_address=ref.hex_address(rng),
        registration=ref.registration(rng, airline.reg_prefix),
        capabilities=_capabilities(rng),
        arrival_point=arr_icao,
        arrival_alternate=(arr.alternates[0] if ac.heavy and rng.random() < 0.6 else None),
        arrival_est=_iso_min(arr_est),
        departure_point=dep_icao,
        departure_actual=_iso_min(dep_actual),
        alternates=list(dep.alternates[: rng.randint(0, 3)]) if (oceanic or ac.heavy) else [],
        beacon=ref.beacon_code(rng),
        computer_id=str(rng.randint(100, 999)),
        site_specific_plan_id=str(rng.randint(1, 400)),
        callsign=f"{airline.icao}{rng.randint(1, 9999)}",
        fdps_status="ACTIVE",
        gufi=str(uuid.UUID(int=rng.getrandbits(128))),
        operator=airline.icao,
        name_values=name_values,
        altitude_ft=float(rng.choice([30000, 32000, 34000, 36000, 38000, 40000])),
        coordination_time=_iso_min(now),
        coord_fix=rng.choice(ref.COORD_FIXES),
        coord_distance=float(rng.randint(30, 90)),
        coord_radial=float(rng.randint(1, 359)),
        flight_plan_id=ref.flight_plan_id(rng),
        flight_plan_remarks=remarks,
        requested_airspeed=float(cruise),
        revised_route_text=(f"{rng.choice(ref.FIXES)} {rng.choice(ref.AIRWAYS)} {rng.choice(ref.FIXES)}"
                            if ac.heavy and rng.random() < 0.25 else None),
    )


def build_flights(rng: random.Random, n: int, anchor: datetime | None = None):
    """Return (flights, summary). Messages are stamped around ``anchor`` (now)."""
    anchor = anchor or datetime.now(timezone.utc).replace(microsecond=0)
    flights: list[Flight] = []
    for seq in range(n):
        # Spread emission timestamps across a short window so replay has gaps.
        jitter_ms = rng.randint(0, 600_000)
        ts = anchor + timedelta(milliseconds=jitter_ms)
        flights.append(_build_one(rng, ts, seq))
    summary = {
        "flights": len(flights),
        "anchor": _iso_s(anchor),
        "carriers": sorted({f.operator for f in flights}),
        "intl": sum(1 for f in flights if f.arrival_point in ref.INTL_AIRPORTS
                    or f.departure_point in ref.INTL_AIRPORTS),
    }
    return flights, summary


def build_timeline(rng: random.Random, n: int, anchor: datetime | None = None):
    """Return (records, summary): records = [(datetime, topic_key, xml_str)] sorted."""
    flights, summary = build_flights(rng, n, anchor)
    records: list[tuple[datetime, str, str]] = []
    for f in flights:
        dt = datetime.strptime(f.timestamp, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        topic_key = f"{f.centre}/{f.callsign}"
        # Publish single-line XML so one message => one row under line-splitting
        # (direct) ingestion; the JSON-envelope bridge is unaffected either way.
        records.append((dt, topic_key, compact_xml(f.to_xml())))
    records.sort(key=lambda r: r[0])
    return records, summary


if __name__ == "__main__":  # smoke test: print one message
    _rng = random.Random(1337)
    _recs, _sum = build_timeline(_rng, 3)
    print(_recs[0][2])
    print("\n--- summary ---")
    print(_sum)
