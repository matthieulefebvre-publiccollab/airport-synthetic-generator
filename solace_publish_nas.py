"""Publish synthetic NAS/FIXM flight messages to Solace PubSub+ (MQTT).

Parallel to ``solace_publish.py`` (the BHS baggage feed) but completely
independent: it generates FlightMessageType XML with :mod:`nas.generator` and
PUBLISHES each message - as raw XML bytes - to a SEPARATE topic root:

    nas/flights/<centre>/<callsign>        e.g. nas/flights/ZLA/SIA37

so a Solace queue subscribed to ``nas/flights/>`` collects only these flight
messages and never mixes with the ``bhs/events/...`` baggage stream.

    nas simulator  ->  Solace PubSub+ (topic nas/flights/...)

Connection env (own NAS_* names so it can point at a different service/creds;
falls back to the shared BHS_SOLACE_* vars if the NAS_* ones are unset):

    NAS_SOLACE_HOST        mr-connection-xxxxx.messaging.solace.cloud
    NAS_SOLACE_PORT        8883            (TLS) or 1883 (plain)
    NAS_SOLACE_TLS         true|false
    NAS_SOLACE_USERNAME    solace-cloud-client
    NAS_SOLACE_PASSWORD    <secret>
    NAS_SOLACE_TOPIC_ROOT  nas/flights
    NAS_SOLACE_CLIENT_ID   nas-publisher

Generation / replay knobs:
    NAS_SEED               deterministic seed (default 1337)
    NAS_NUM_FLIGHTS        messages per run     (default 25)
    NAS_TIME_COMPRESSION   sim-seconds per wall-second (default 60)
    NAS_NO_WAIT            true => emit as fast as possible (smoke test)
    NAS_MAX_SLEEP          cap between messages, seconds (default 2.0)
"""
from __future__ import annotations

import os
import random
import ssl
import time

import paho.mqtt.client as mqtt

from nas.generator import build_timeline


def _env(name: str, fallback: str, default: str) -> str:
    """Prefer NAS_* var, then the shared BHS_SOLACE_* var, then default."""
    return os.getenv(name) or os.getenv(fallback) or default


def _connect() -> mqtt.Client:
    host = _env("NAS_SOLACE_HOST", "BHS_SOLACE_HOST", "localhost")
    port = int(_env("NAS_SOLACE_PORT", "BHS_SOLACE_PORT", "8883"))
    use_tls = _env("NAS_SOLACE_TLS", "BHS_SOLACE_TLS", "true").lower() == "true"
    user = _env("NAS_SOLACE_USERNAME", "BHS_SOLACE_USERNAME", "")
    pwd = _env("NAS_SOLACE_PASSWORD", "BHS_SOLACE_PASSWORD", "")
    cid = os.getenv("NAS_SOLACE_CLIENT_ID", "nas-publisher")

    client = mqtt.Client(client_id=cid, protocol=mqtt.MQTTv311, clean_session=True)
    if user:
        client.username_pw_set(user, pwd)
    if use_tls:
        client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    print(f"[nas] connecting {host}:{port} tls={use_tls} as '{user or 'anon'}'")
    client.connect(host, port, keepalive=60)
    client.loop_start()
    return client


def main() -> None:
    root = os.getenv("NAS_SOLACE_TOPIC_ROOT", "nas/flights").strip("/")
    seed = int(os.getenv("NAS_SEED", "1337"))
    n = int(os.getenv("NAS_NUM_FLIGHTS", "25"))
    comp = float(os.getenv("NAS_TIME_COMPRESSION", "60.0"))
    cap = float(os.getenv("NAS_MAX_SLEEP", "2.0"))
    no_wait = os.getenv("NAS_NO_WAIT", "false").lower() == "true"

    rng = random.Random(seed)
    records, summary = build_timeline(rng, n)
    print(f"[nas] batch seed={seed} flights={summary['flights']} intl={summary['intl']} "
          f"anchor={summary['anchor']} root='{root}' compression={comp}")

    client = _connect()
    sent = 0
    try:
        prev = None
        for dt, topic_key, xml in records:
            if not no_wait and prev is not None:
                gap = (dt - prev).total_seconds() / comp
                if gap > 0:
                    time.sleep(min(gap, cap))
            prev = dt
            topic = f"{root}/{topic_key}"           # e.g. nas/flights/ZLA/SIA37
            info = client.publish(topic, xml.encode("utf-8"), qos=1)
            info.wait_for_publish(timeout=10)
            sent += 1
        print(f"[nas] published {sent} flight messages to '{root}/<centre>/<callsign>'")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
