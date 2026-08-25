"""Deterministic reference pools for the NAS/FIXM flight-message generator.

Everything here is static "world" data (airports, ARTCC centres, aircraft
types, airlines, enroute fixes/airways) plus small deterministic helpers used
by :mod:`nas.generator`. No randomness lives here - callers pass in a seeded
``random.Random`` so an identical seed reproduces an identical stream.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass


# --------------------------------------------------------------------------- #
# Airports
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Airport:
    icao: str
    lat: float
    lon: float
    fir: str                    # ICAO FIR region code (e.g. KZLA, WSJC)
    centre: str | None          # US ARTCC that controls it, else None (foreign)
    alternates: tuple[str, ...]


# US domestic airports carry their controlling ARTCC (``centre``); foreign
# airports carry ``centre=None`` and are only ever origins/destinations.
AIRPORTS: dict[str, Airport] = {
    # --- United States ---------------------------------------------------- #
    "KLAX": Airport("KLAX", 33.94, -118.41, "KZLA", "ZLA", ("KONT", "KSNA", "KBUR", "KSAN")),
    "KSFO": Airport("KSFO", 37.62, -122.38, "KZOA", "ZOA", ("KOAK", "KSJC", "KSMF")),
    "KSEA": Airport("KSEA", 47.45, -122.31, "KZSE", "ZSE", ("KPDX", "KBFI", "KGEG")),
    "KJFK": Airport("KJFK", 40.64, -73.78, "KZNY", "ZNY", ("KEWR", "KLGA", "KPHL")),
    "KORD": Airport("KORD", 41.97, -87.90, "KZAU", "ZAU", ("KMDW", "KMKE", "KIND")),
    "KDFW": Airport("KDFW", 32.90, -97.04, "KZFW", "ZFW", ("KDAL", "KAFW", "KOKC")),
    "KDEN": Airport("KDEN", 39.86, -104.67, "KZDV", "ZDV", ("KCOS", "KAPA", "KBJC")),
    "KATL": Airport("KATL", 33.64, -84.43, "KZTL", "ZTL", ("KBHM", "KCLT", "KGSP")),
    "KIAH": Airport("KIAH", 29.98, -95.34, "KZHU", "ZHU", ("KHOU", "KAUS", "KSAT")),
    "KAUS": Airport("KAUS", 30.19, -97.67, "KZHU", "ZHU", ("KSAT", "KIAH", "KDFW")),
    "KLAS": Airport("KLAS", 36.08, -115.15, "KZLA", "ZLA", ("KHND", "KLAX", "KPHX")),
    "KPHX": Airport("KPHX", 33.43, -112.01, "KZAB", "ZAB", ("KTUS", "KABQ", "KLAS")),
    "KMIA": Airport("KMIA", 25.79, -80.29, "KZMA", "ZMA", ("KFLL", "KPBI", "KTPA")),
    "KBOS": Airport("KBOS", 42.36, -71.01, "KZBW", "ZBW", ("KPVD", "KBDL", "KMHT")),
    "KCVG": Airport("KCVG", 39.05, -84.67, "KZID", "ZID", ("KSDF", "KCMH", "KDAY")),
    "KMEM": Airport("KMEM", 35.04, -89.98, "KZME", "ZME", ("KBNA", "KLIT", "KJAN")),
    "KEWR": Airport("KEWR", 40.69, -74.17, "KZNY", "ZNY", ("KJFK", "KLGA", "KPHL")),
    # --- International (destinations / origins) --------------------------- #
    "WSSS": Airport("WSSS", 1.36, 103.99, "WSJC", None, ("WSAP", "WMKK", "WMKJ")),
    "RJTT": Airport("RJTT", 35.55, 139.78, "RJTG", None, ("RJAA", "RJGG", "RJTT")),
    "RJAA": Airport("RJAA", 35.76, 140.39, "RJTG", None, ("RJTT", "RJCC", "RJGG")),
    "RKSI": Airport("RKSI", 37.46, 126.44, "RKRR", None, ("RKSS", "RKPC", "RKPK")),
    "VHHH": Airport("VHHH", 22.31, 113.91, "VHHK", None, ("VMMC", "ZGGG", "ZGSZ")),
    "EGLL": Airport("EGLL", 51.47, -0.46, "EGTT", None, ("EGKK", "EGSS", "EGCC")),
    "LFPG": Airport("LFPG", 49.01, 2.55, "LFFF", None, ("LFPO", "EBBR", "LFOB")),
    "EDDF": Airport("EDDF", 50.04, 8.56, "EDGG", None, ("EDDK", "EDDL", "EDDS")),
    "YSSY": Airport("YSSY", -33.95, 151.18, "YBBB", None, ("YSCB", "YMML", "YWLM")),
    "OMDB": Airport("OMDB", 25.25, 55.36, "OMAE", None, ("OMDW", "OMAA", "OMSJ")),
}

US_AIRPORTS: tuple[str, ...] = tuple(k for k, v in AIRPORTS.items() if v.centre)
INTL_AIRPORTS: tuple[str, ...] = tuple(k for k, v in AIRPORTS.items() if not v.centre)

# Oceanic ARTCC used as the controlling centre for transoceanic legs.
OCEANIC_CENTRE = "ZAK"      # Oakland Oceanic
OCEANIC_FIR = "KZAK"


# --------------------------------------------------------------------------- #
# Aircraft
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Aircraft:
    model: str          # ICAO model identifier (A359, B77L, B738, ...)
    wake: str           # wakeTurbulence: L / M / H / J(super)
    perf: str           # aircraftPerformance category A..D
    cruise_lo: int      # requestedAirspeed range (KNOTS)
    cruise_hi: int
    heavy: bool         # emit tfmsSpecialAircraftQualifier / aircraftQuantity


AIRCRAFT: tuple[Aircraft, ...] = (
    Aircraft("A359", "H", "C", 488, 505, True),
    Aircraft("B77L", "H", "D", 480, 498, True),
    Aircraft("B77W", "H", "D", 490, 506, True),
    Aircraft("B789", "H", "C", 490, 510, True),
    Aircraft("B788", "H", "C", 485, 505, True),
    Aircraft("A388", "J", "C", 490, 512, True),
    Aircraft("A333", "H", "C", 470, 490, True),
    Aircraft("A332", "H", "C", 460, 486, True),
    Aircraft("B763", "H", "C", 455, 480, True),
    Aircraft("B738", "M", "B", 440, 462, False),
    Aircraft("B739", "M", "B", 445, 465, False),
    Aircraft("A320", "M", "B", 440, 456, False),
    Aircraft("A321", "M", "B", 445, 460, False),
    Aircraft("E75L", "M", "A", 430, 452, False),
    Aircraft("CRJ9", "M", "A", 425, 447, False),
)


# --------------------------------------------------------------------------- #
# Airlines
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Airline:
    icao: str           # operating organization + callsign prefix (SIA, DAL)
    reg_prefix: str     # registration prefix (9V, N, JA, ...)
    cargo: bool = False


AIRLINES: tuple[Airline, ...] = (
    Airline("SIA", "9V"),
    Airline("DAL", "N"),
    Airline("UAL", "N"),
    Airline("AAL", "N"),
    Airline("SWA", "N"),
    Airline("ANA", "JA"),
    Airline("JAL", "JA"),
    Airline("BAW", "G"),
    Airline("AFR", "F"),
    Airline("DLH", "D"),
    Airline("UAE", "A6"),
    Airline("QFA", "VH"),
    Airline("KAL", "HL"),
    Airline("CPA", "B"),
    Airline("FDX", "N", cargo=True),
    Airline("UPS", "N", cargo=True),
)


# --------------------------------------------------------------------------- #
# Enroute structure (for nasRouteText + coordination fix)
# --------------------------------------------------------------------------- #
FIXES: tuple[str, ...] = (
    "MCKEY", "LIBBO", "BRINY", "BOARS", "AMAKR", "REDWD", "TRYSH", "KEITH",
    "OMDOB", "TOMAN", "HIPPI", "GABBL", "SEAVU", "ESTWD", "WLVRN", "ITEMM",
    "DRK", "PNH", "BXK", "AVE", "VIH", "SAT", "ELP", "TNP", "MCKEY", "BOACH",
)
AIRWAYS: tuple[str, ...] = ("J78", "J231", "J50", "J4", "J146", "M767", "M085", "M754")
COORD_FIXES: tuple[str, ...] = ("AVE", "VIH", "SAT", "DRK", "PNH", "BXK", "ELP", "TNP")

# Capability code pools (kept close to the sample values).
COMM_DATALINK = ("1FANS", "CPDLCX 1FANS", "1FANSE2PDC", "CPDLC1")
COMM_CODES = ("E1 E2 E3 H M1 P2 Y", "E2 E3 H", "E1 E3 H M1 Y")
DATALINK_CODES = ("J1 J2 J3 J5", "J4 J5", "J4", "J1 J5")
NAV_OTHER = ("RNP2", "RNP2", "Z1", "RNP4")
NAV_CODES = ("D G I W X", "D F G I W X", "D G I R W X")
PBN_CODES = ("A1 B1 C1 D1 L1 O1 S2", "A1 B1 C1 D1 O1 S1 T1", "A1 B1 C1 D1 L1 O1 S1")
SURV_OTHER = ("RSP180 CANMANDATE", "260B", "RSP180")
SURV_CODES = ("L B1 D1", "L B1", "L B1 D1 G1")
SELCAL = ("KQMR", "MSCE", "PSAR", "ABGH", "CLRS", "DKMP")


# --------------------------------------------------------------------------- #
# Deterministic helpers
# --------------------------------------------------------------------------- #
def haversine_nm(a: Airport, b: Airport) -> float:
    """Great-circle distance in nautical miles."""
    r_nm = 3440.065
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dphi = math.radians(b.lat - a.lat)
    dlmb = math.radians(b.lon - a.lon)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r_nm * math.asin(min(1.0, math.sqrt(h)))


def hex_address(rng: random.Random) -> str:
    """6-hex-digit ICAO 24-bit aircraft address, upper-case (e.g. 76CD41)."""
    return f"{rng.randrange(0x100000, 0xFFFFFF):06X}"


def registration(rng: random.Random, prefix: str) -> str:
    """Plausible tail number for the airline's registration prefix."""
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ"
    if prefix == "N":                                   # US: N + digits (+ maybe letter)
        n = f"N{rng.randint(100, 999)}{rng.randint(0, 9)}"
        return n + (rng.choice(letters) if rng.random() < 0.5 else "")
    if prefix in ("9V", "A6", "HL"):                    # prefix + 3 letters/digits
        return prefix + "".join(rng.choice(letters) for _ in range(3))
    if prefix == "JA":                                  # JA + 3 digits + letter
        return f"JA{rng.randint(1, 9)}{rng.randint(0, 9)}{rng.randint(0, 9)}{rng.choice(letters)}"
    return f"{prefix}-{''.join(rng.choice(letters) for _ in range(4))}"   # G-XXXX etc.


def beacon_code(rng: random.Random) -> str:
    """4-digit octal transponder (squawk) code."""
    return "".join(str(rng.randint(0, 7)) for _ in range(4))


def flight_plan_id(rng: random.Random) -> str:
    """Vendor-style flight-plan identifier, e.g. KL108014UU."""
    a = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(2))
    digits = "".join(str(rng.randint(0, 9)) for _ in range(6))
    tail = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(2))
    return f"{a}{digits}{tail}"
