"""Central configuration for the Vanderlande BHS event simulator.

All tunables live here: Kafka/Eventstream endpoint, topic, deterministic seed,
generation rates, time compression, and the scripted incident schedule.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import timedelta


# --------------------------------------------------------------------------- #
# Determinism
# --------------------------------------------------------------------------- #
SEED: int = int(os.getenv("BHS_SEED", "1337"))

# When true, stamp the whole bank at the current UTC time instead of the fixed
# bank_start in flight_schedule.json. Makes a dashboard's default (past)
# time-range picker cover the data. Still deterministic in structure/ordering.
ANCHOR_NOW: bool = os.getenv("BHS_ANCHOR_NOW", "false").lower() == "true"


# --------------------------------------------------------------------------- #
# Kafka / Eventstream custom endpoint
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class KafkaConfig:
    # Fabric Eventstream custom endpoint exposes a Kafka-compatible bootstrap.
    bootstrap_servers: str = os.getenv("BHS_KAFKA_BOOTSTRAP", "localhost:9092")
    topic: str = os.getenv("BHS_KAFKA_TOPIC", "bhs-events")
    # SASL/SSL are typical for Eventstream; left blank for a local broker.
    security_protocol: str = os.getenv("BHS_KAFKA_SECURITY_PROTOCOL", "PLAINTEXT")
    sasl_mechanism: str = os.getenv("BHS_KAFKA_SASL_MECHANISM", "")
    sasl_username: str = os.getenv("BHS_KAFKA_SASL_USERNAME", "")
    sasl_password: str = os.getenv("BHS_KAFKA_SASL_PASSWORD", "")
    # When true, records are printed instead of produced (no broker needed).
    dry_run: bool = os.getenv("BHS_DRY_RUN", "true").lower() == "true"
    client_id: str = "vanderlande-bhs-simulator"


# --------------------------------------------------------------------------- #
# Replay / time compression
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ReplayConfig:
    # Simulated seconds are collapsed by this factor for wall-clock replay.
    # 60.0 => one simulated minute replays in one wall-clock second.
    time_compression: float = float(os.getenv("BHS_TIME_COMPRESSION", "60.0"))
    # Cap so a demo never sleeps longer than this between records (seconds).
    max_sleep_seconds: float = 2.0
    # When true, emit as fast as possible (no sleeps) - good for smoke tests.
    no_wait: bool = os.getenv("BHS_NO_WAIT", "false").lower() == "true"


# --------------------------------------------------------------------------- #
# Generation rates / volumes
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class GenerationConfig:
    # Number of flights to pull from the schedule (N). None => all flights.
    num_flights: int | None = None
    # Approximate total bags across the bank (~M). Overrides per-flight
    # planned_bags proportionally when set; None => use planned_bags as-is.
    approx_total_bags: int | None = int(os.getenv("BHS_APPROX_BAGS", "0")) or None

    # Whole bank's bag inductions are compressed into this many simulated
    # minutes from bank_start, so the incident window (T+2:30..T+4:30) overlaps
    # live bag flow. STDs in the schedule remain the business-time reference.
    bank_induction_window_min: float = 6.5

    # Fraction of bags that arrive as transfers (via TRANSFER_MUP_DISCHARGE).
    transfer_fraction: float = 0.18
    # Fraction of bags flagged rush.
    rush_fraction: float = 0.05
    # Baseline fraction of bags that fail to make the flight (feeds
    # total-bags-missing). Sorter 2 bags in the fault window miss more.
    miss_fraction: float = 0.02
    # Extra miss probability for Sorter-2 bags flowing during the fault.
    fault_extra_miss_fraction: float = 0.14

    # Dwell-time bounds (seconds) between consecutive tracking points, keyed
    # by the *from* tracking-point-type. (low, high) uniform-ish ranges.
    dwell_seconds: dict = field(default_factory=lambda: {
        "INDUCT": (2, 6),
        "ATR": (3, 9),
        "TRACKING_CELL": (5, 14),
        "EBS_IN": (20, 90),        # storage buffer -> variable
        "EBS_OUT": (6, 18),
        "SCREENING": (8, 22),
        "TRANSFER_MUP_DISCHARGE": (4, 12),
    })

    # Background equipment-alarm rate (alarms per simulated minute, whole bank).
    background_alarm_rate_per_min: float = 0.4


# --------------------------------------------------------------------------- #
# Incident script -- the demo payload
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class IncidentConfig:
    enabled: bool = True

    # Asset that faults (matches equipment_registry.alarm_asset_name).
    fault_asset_name: str = "CHUTE 13"
    fault_sorter: str = "Sorter 2"
    fault_event_key: str = "Chute Cheia"
    fault_text: str = "Chute full"
    fault_asset_type: str = "TRANSPORTADOR LINEAR SEPARADOR 100"
    fault_source_id: str = "30140471"
    fault_subarea: str = "Sorter 2 - Chutes"

    # T+ offsets from bank_start.
    fault_at: timedelta = timedelta(minutes=2, seconds=30)   # T+2:30 FAULT
    clear_at: timedelta | None = timedelta(minutes=4, seconds=30)  # T+4:30 recover
    auto_clear: bool = True

    # Degradation applied to Sorter 2 make-ups while the fault is active.
    # Bags routed to Sorter 2 chutes back up: inflate EBS_OUT dwell + drop
    # sorter read-rate.
    ebs_out_dwell_multiplier: float = 4.5
    sorter2_read_rate_drop: float = 0.28   # e.g. 0.99 -> ~0.71 during fault
    # Extra "chute full" repeat alarms while active (per simulated minute).
    repeat_alarm_rate_per_min: float = 1.5


# Singletons imported elsewhere.
KAFKA = KafkaConfig()
REPLAY = ReplayConfig()
GEN = GenerationConfig()
INCIDENT = IncidentConfig()

AIRPORT = "lis"
TERMINAL = "T1"
