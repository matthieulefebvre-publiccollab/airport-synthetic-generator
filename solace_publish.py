"""Publish the BHS departure bank to Solace PubSub+ (MQTT) instead of Eventstream.

Same deterministic bank + envelope + time-compressed replay as ``src.replay``,
but each enveloped record is PUBLISHED to a Solace topic:  ``<root>/<family>``
(default root ``bhs/events`` -> e.g. ``bhs/events/bag-event``).

A separate bridge (``solace_bridge.py``) subscribes to Solace and forwards the
records to a Fabric Eventstream custom endpoint, so the end-to-end flow is:

    simulator  ->  Solace PubSub+  ->  bridge  ->  Fabric Eventstream

Connection via env (see run_solace.ps1):
    BHS_SOLACE_HOST        mr-connection-xxxxx.messaging.solace.cloud
    BHS_SOLACE_PORT        8883            (TLS) or 1883 (plain)
    BHS_SOLACE_TLS         true|false
    BHS_SOLACE_USERNAME    solace-cloud-client
    BHS_SOLACE_PASSWORD    <secret>
    BHS_SOLACE_TOPIC_ROOT  bhs/events
    BHS_SOLACE_CLIENT_ID   bhs-publisher

Replay knobs reuse the existing ones: BHS_SEED, BHS_ANCHOR_NOW,
BHS_TIME_COMPRESSION, BHS_NO_WAIT, BHS_APPROX_BAGS, BHS_NUM_FLIGHTS.
"""
from __future__ import annotations

import json
import os
import random
import ssl
import time

import paho.mqtt.client as mqtt

from src import config
from src.envelope import wrap
from src.journey_simulator import iso_ms
from src.replay import build_timeline


def _connect() -> mqtt.Client:
    host = os.getenv("BHS_SOLACE_HOST", "localhost")
    port = int(os.getenv("BHS_SOLACE_PORT", "8883"))
    use_tls = os.getenv("BHS_SOLACE_TLS", "true").lower() == "true"
    user = os.getenv("BHS_SOLACE_USERNAME", "")
    pwd = os.getenv("BHS_SOLACE_PASSWORD", "")
    cid = os.getenv("BHS_SOLACE_CLIENT_ID", "bhs-publisher")

    client = mqtt.Client(client_id=cid, protocol=mqtt.MQTTv311, clean_session=True)
    if user:
        client.username_pw_set(user, pwd)
    if use_tls:
        client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    print(f"[solace] connecting {host}:{port} tls={use_tls} as '{user or 'anon'}'")
    client.connect(host, port, keepalive=60)
    client.loop_start()
    return client


def main() -> None:
    # Optional volume overrides (parity with run_live's --flights/--bags).
    nf = os.getenv("BHS_NUM_FLIGHTS")
    if nf:
        object.__setattr__(config.GEN, "num_flights", int(nf))

    root = os.getenv("BHS_SOLACE_TOPIC_ROOT", "bhs/events").strip("/")
    no_wait = os.getenv("BHS_NO_WAIT", "false").lower() == "true"
    comp = config.REPLAY.time_compression
    cap = config.REPLAY.max_sleep_seconds

    rng = random.Random(config.SEED)
    records, summary = build_timeline(rng)
    print(f"[solace] bank seed={summary['seed']} records={summary['records']} "
          f"bank_start={summary['bank_start']} root='{root}' compression={comp}")

    client = _connect()
    sent = 0
    try:
        prev = None
        for seq, (dt, family, body) in enumerate(records):
            if not no_wait and prev is not None:
                gap = (dt - prev).total_seconds() / comp
                if gap > 0:
                    time.sleep(min(gap, cap))
            prev = dt
            env = wrap(family, iso_ms(dt), body, seq)
            topic = f"{root}/{family}"          # e.g. bhs/events/bag-event
            info = client.publish(topic, json.dumps(env, separators=(",", ":")), qos=1)
            info.wait_for_publish(timeout=10)
            sent += 1
        print(f"[solace] published {sent} records to '{root}/<family>'")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
