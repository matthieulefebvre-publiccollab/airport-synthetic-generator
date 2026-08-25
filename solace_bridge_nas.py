"""Bridge: Solace PubSub+ (raw FIXM XML) -> JSON envelope -> Fabric Eventstream.

WHY THIS EXISTS
    Fabric Eventstream deserializes each event as JSON / CSV / Avro - it has NO
    raw-XML / plain-text format. The NAS feed carries raw FIXM XML on Solace, so
    pointing an Eventstream input straight at it fails with:
        InputDeserializerError.InvalidData - "Could not deserialize ... as Json"

    This bridge subscribes to Solace 'nas/flights/#', WRAPS each XML message in
    a tiny JSON envelope, and forwards it to the Eventstream custom endpoint:

        {"topic":"nas/flights/ZLA/SIA37",
         "enqueued_time":"2026-07-16T04:41:26.512Z",
         "payload":"<?xml ...FlightMessageType... >"}

    That envelope is exactly what nas_raw / "nas_raw_map" expect in
    kql/07_nas_flight.kql ($.topic, $.enqueued_time, $.payload -> raw_xml).

        nas publisher -> Solace (raw XML) -> [THIS BRIDGE] -> Eventstream -> nas_raw

Env (own NAS_* names; fall back to the shared BHS_* vars if unset):
    SOURCE (Solace):   NAS_SOLACE_HOST/PORT/TLS/USERNAME/PASSWORD/TOPIC_ROOT/CLIENT_ID
    SINK (Eventstream): NAS_KAFKA_BOOTSTRAP/TOPIC/SECURITY_PROTOCOL/SASL_MECHANISM/
                        SASL_USERNAME/SASL_PASSWORD  + NAS_DRY_RUN
Keep this running in its own terminal while you publish with run_solace_nas.ps1.
"""
from __future__ import annotations

import os
import re
import signal
import ssl
import sys
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

from src import config
from src.producer import Producer

_GUFI = re.compile(r'<gufi codeSpace="urn:uuid">([^<]+)</gufi>')


def _env(name: str, fallback: str, default: str) -> str:
    return os.getenv(name) or os.getenv(fallback) or default


def _make_producer() -> Producer:
    cfg = config.KafkaConfig(
        bootstrap_servers=_env("NAS_KAFKA_BOOTSTRAP", "BHS_KAFKA_BOOTSTRAP", "localhost:9092"),
        topic=os.getenv("NAS_KAFKA_TOPIC", "nas-flights"),
        security_protocol=_env("NAS_KAFKA_SECURITY_PROTOCOL", "BHS_KAFKA_SECURITY_PROTOCOL", "PLAINTEXT"),
        sasl_mechanism=_env("NAS_KAFKA_SASL_MECHANISM", "BHS_KAFKA_SASL_MECHANISM", ""),
        sasl_username=_env("NAS_KAFKA_SASL_USERNAME", "BHS_KAFKA_SASL_USERNAME", ""),
        sasl_password=_env("NAS_KAFKA_SASL_PASSWORD", "BHS_KAFKA_SASL_PASSWORD", ""),
        dry_run=os.getenv("NAS_DRY_RUN", "false").lower() == "true",
        client_id="nas-bridge",
    )
    return Producer(cfg)


_producer = _make_producer()   # reads NAS_KAFKA_* / NAS_DRY_RUN at construction
_count = 0


def on_connect(client, userdata, flags, rc, *args):
    # Only subscribe to nas/flights, never bhs/events, even if roots share creds.
    root = os.getenv("NAS_SOLACE_TOPIC_ROOT", "nas/flights").strip("/")
    sub = f"{root}/#"
    print(f"[nas-bridge] connected (rc={rc}); subscribing '{sub}'")
    client.subscribe(sub, qos=1)


def on_message(client, userdata, msg):
    global _count
    xml = msg.payload.decode("utf-8", "replace")
    if "FlightMessageType" not in xml:      # skip anything that isn't a flight message
        return
    g = _GUFI.search(xml)
    envelope = {
        # family/@es-docid are used only for the Eventstream record key; the
        # KQL mapping ignores them and reads $.topic/$.enqueued_time/$.payload.
        "family": "nas-flight",
        "@es-docid": g.group(1) if g else msg.topic,
        "topic": msg.topic,
        "enqueued_time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.")
                         + f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z",
        "payload": xml,
    }
    _producer.produce(envelope)
    _count += 1
    if _count % 50 == 0:
        _producer.flush()
        print(f"[nas-bridge] forwarded {_count} messages")


def main() -> None:
    host = _env("NAS_SOLACE_HOST", "BHS_SOLACE_HOST", "localhost")
    port = int(_env("NAS_SOLACE_PORT", "BHS_SOLACE_PORT", "8883"))
    use_tls = _env("NAS_SOLACE_TLS", "BHS_SOLACE_TLS", "true").lower() == "true"
    user = _env("NAS_SOLACE_USERNAME", "BHS_SOLACE_USERNAME", "")
    pwd = _env("NAS_SOLACE_PASSWORD", "BHS_SOLACE_PASSWORD", "")
    cid = os.getenv("NAS_SOLACE_CLIENT_ID", "nas-bridge")

    client = mqtt.Client(client_id=cid, protocol=mqtt.MQTTv311, clean_session=False)
    if user:
        client.username_pw_set(user, pwd)
    if use_tls:
        client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.on_connect = on_connect
    client.on_message = on_message

    print(f"[nas-bridge] connecting Solace {host}:{port} tls={use_tls} as '{user or 'anon'}'")
    client.connect(host, port, keepalive=60)

    def _stop(*_):
        print(f"[nas-bridge] stopping (forwarded {_count} messages)...")
        try:
            client.disconnect()
            _producer.flush()
            _producer.close()
        finally:
            sys.exit(0)

    signal.signal(signal.SIGINT, _stop)
    client.loop_forever()


if __name__ == "__main__":
    main()
