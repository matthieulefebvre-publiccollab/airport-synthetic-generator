# Airport Synthetic Generator

A deterministic Python simulator for two airport operations feeds:

- **Baggage handling (BHS):** bag journeys, equipment alarms, flight masters,
  bag tags, and flight KPIs, including a scripted Chute 13 fault.
- **FAA NAS/FIXM:** synthetic `FlightMessageType` XML with flight plans,
  positions, amendments, and cancellations.

Feeds can run locally, publish to Solace PubSub+, or flow through a bridge to a
Microsoft Fabric Eventstream and Eventhouse. Replays are time-compressed and
reproducible from fixed seeds.

Everything is reproducible from a fixed seed (`BHS_SEED`, default `1337`).

---

## What it produces

Every message is wrapped in a thin routing/audit **envelope** so Eventhouse
landing is clean; the vendor record sits untouched inside `body`:

```jsonc
{
  "family": "bag-event",
  "event_time": "2026-07-13T09:32:14.512Z",
  "@created": "...", "@updated": "...",
  "@es-index": "bhs-bag-event", "@es-docid": "<stable id>",
  "meta": { "airport": "lis", "terminal": "T1", "seq": 42 },
  "body": { /* exact vendor record shape */ }
}
```

Record families:

| family              | what it is                     | frequency        |
| ------------------- | ------------------------------ | ---------------- |
| `bag-event`         | bag tracking / screening point | high (per hop)   |
| `system-alarm-event`| equipment alarm / fault        | occasional       |
| `flight-leg`        | flight master                  | once per flight  |
| `bag-tag`           | bag/tag master                 | once per bag     |
| `report-flight.fblb`| KPI report (read-rate, first/last bag, missing) | once per flight |

Bag tracking sequence (outbound):

```
ATR → TRACKING_CELL → EBS_IN → EBS_OUT → SCREENING → MUP_DISCHARGE
```

Transfer bags terminate at `TRANSFER_MUP_DISCHARGE`. Location codes
(`LOV126`, `LOA106`, `VS201508UPPER`, `RTT: 09`, `MU-049`, …) are resolved
from the equipment registry so alarms and bag events share one physical topology.

---

## The incident (demo payload)

Configured in [`src/config.py`](src/config.py) `IncidentConfig`:

- **T+2:30** — `CHUTE 13` (Sorter 2) goes to **FAULT** (`Chute Cheia` / "Chute full").
- While active, bags routed to **Sorter 2** make-ups back up: `EBS_OUT` dwell is
  inflated (`ebs_out_dwell_multiplier`) and a share of bags miss the flight,
  dropping Sorter 2 read-rate and raising `total-bags-missing`. Repeated
  "chute full" alarms fire.
- **T+4:30** — optional **auto-clear** so recovery is visible.

The **crosswalk** in `dim_equipment` links the alarm `asset-name` (`CHUTE 13`)
to the bag-event `location` (`MU-049`) and its downstream make-up — the join the
raw feeds lack. Example verified output:

```
Sorter 2  TP1949  rr=0.895  miss=4/38
Sorter 2  UX1094  rr=0.897  miss=3/29
Sorter 2  LH1179  rr=0.904  miss=5/52
...
Sorter 1  BA0503  rr=0.976  miss=1/41
Sorter 1  IB3105  rr=1.000  miss=0/33
Sorter 1  AF1025  rr=1.000  miss=0/44
```

---

## Repo layout

```
reference/
  equipment_registry.json   dim_equipment: chutes/sorters/EBS/MUs + feeds_into + crosswalk
  flight_schedule.json      departure bank (flights, carriers, STD, make-up assignment)
src/
  config.py                 endpoint, topic, seed, rates, incident schedule
  envelope.py               ES-style envelope wrapper
  models.py                 dataclasses for the record families
  reference_data.py         loads registry + flights, exposes the crosswalk
  journey_simulator.py      each bag's path + timing/dwell + fault degradation
  alarm_simulator.py        equipment alarms incl. scripted Chute 13 jam
  kpi_simulator.py          masters + read-rate/first/last/missing KPIs
  producer.py               Kafka producer -> Eventstream custom endpoint (or dry-run)
  replay.py                 orchestrates the time-compressed bank
nas/
  models.py                 FIXM 3.0 XML record models
  reference.py              deterministic airport, route, and aircraft pools
  generator.py              NAS flight timeline generator
solace_publish*.py          BHS and NAS MQTT publishers
solace_bridge*.py           Solace-to-Eventstream bridges
kql/
  01_tables.kql             raw landing + typed silver tables + dim_equipment
  02_update_policies.kql    fan bhs_raw -> typed tables by family
  03_materialized_views.kql gold aggregates for the dashboard
  04_dashboard_queries.kql  Real-Time Dashboard tile queries
  05_load_dim_equipment.kql equipment dimension loader
  06_monitoring.kql         ingestion and pipeline health queries
  07_nas_flight.kql         NAS raw, typed flight, and waypoint tables
```

---

## Run it

Dry-run (prints envelopes to stdout, no broker needed — this is the default):

```powershell
python -m src.replay --no-wait        # emit as fast as possible
python -m src.replay                   # time-compressed replay (sleeps between records)
```

Override the bank size:

```powershell
python -m src.replay --flights 4 --bags 120
```

Install the optional transport clients:

```powershell
pip install -r requirements.txt
```

## Local configuration

Live endpoints and credentials are loaded from an ignored local file. Create
it once, then fill in only the services you use:

```powershell
Copy-Item config.example.ps1 config.local.ps1
```

Do not put secrets directly in launchers, source files, or documentation.
`config.local.ps1` and `.env*` are excluded by `.gitignore`.

Publish BHS events directly to a Fabric Eventstream custom endpoint:

```powershell
./run_live.ps1 -NoWait
```

Publish BHS events through Solace:

```powershell
# Terminal 1: Solace -> Fabric Eventstream bridge
./run_bridge.ps1

# Terminal 2: publish one bank or a continuous demo
./run_solace.ps1 -NoWait
./demo_stream_solace.ps1 -Minutes 30
```

Publish NAS/FIXM XML through a separate Solace topic tree:

```powershell
# Terminal 1: raw XML -> JSON envelope -> Fabric Eventstream
./run_bridge_nas.ps1

# Terminal 2: publish one batch or a continuous demo
./run_solace_nas.ps1 -NoWait -Flights 25
./demo_stream_nas.ps1 -Minutes 30
```

The BHS feed uses `bhs/events/<family>`. The NAS feed uses
`nas/flights/<centre>/<callsign>`, keeping their subscriptions independent.

If `kafka-python` is missing or the broker is unreachable, the producer logs a
warning and falls back to the dry-run writer, so the simulator always runs.

---

## Configuration (env vars)

| Variable                    | Default       | Meaning                                   |
| --------------------------- | ------------- | ----------------------------------------- |
| `BHS_SEED`                  | `1337`        | Deterministic seed                        |
| `BHS_DRY_RUN`               | `true`        | Print instead of produce                  |
| `BHS_TIME_COMPRESSION`      | `60.0`        | Simulated seconds per wall-clock second   |
| `BHS_NO_WAIT`               | `false`       | Skip all replay sleeps                    |
| `BHS_APPROX_BAGS`           | `0` (=off)    | Scale total bags to ~M                     |
| `BHS_KAFKA_BOOTSTRAP`       | `localhost:9092` | Broker / Eventstream endpoint          |
| `BHS_KAFKA_TOPIC`           | `bhs-events`  | Topic / event hub                         |
| `BHS_SOLACE_*`              | varies        | BHS Solace MQTT connection                 |
| `NAS_SOLACE_*`              | varies        | NAS Solace MQTT connection                 |
| `NAS_KAFKA_*`               | varies        | NAS Eventstream custom endpoint            |
| `NAS_SEED`                  | `1337`        | Deterministic NAS seed                      |
| `NAS_NUM_FLIGHTS`           | `25`          | NAS messages per batch                      |
| `NAS_TIME_COMPRESSION`      | `60.0`        | NAS simulated seconds per wall second       |

Rates, dwell ranges, and the incident schedule live in
[`src/config.py`](src/config.py).

---

## Fabric Eventhouse setup

1. Create an Eventstream with a **Custom endpoint** input; point the producer's
   Kafka settings at it.
2. In the Eventhouse KQL database, run `01_tables.kql`,
  `02_update_policies.kql`, `03_materialized_views.kql`, and
  `05_load_dim_equipment.kql` in order.
3. Route the Eventstream to the `bhs_raw` table (mapping `bhs_raw_map`); update
   policies fan records into the typed silver tables by `family`.
4. Build a Real-Time Dashboard from the tiles in `04_dashboard_queries.kql` and
   run `python -m src.replay` to watch the Chute 13 fault and Sorter 2 dip live.
5. Use `06_monitoring.kql` for ingestion and freshness checks.

For NAS, create a separate Eventstream JSON destination and run
`07_nas_flight.kql`. The NAS bridge wraps each raw FIXM XML document in a JSON
envelope expected by `nas_raw_map`; an update policy expands it into
`nas_flight` and `nas_flight_waypoint`.

## Validation

Run the deterministic compact NAS check and a no-wait BHS dry run:

```powershell
python ./_verify_compact.py
python -m src.replay --no-wait --flights 2 --bags 10
```

## Security

Credentials that have appeared in source or documentation must be considered
compromised even if the repository was private. Rotate the affected Solace
client password and Fabric Eventstream access key before using this project.
See [SECURITY.md](SECURITY.md) for reporting and handling guidance.
