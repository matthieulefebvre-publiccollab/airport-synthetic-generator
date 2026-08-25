"""Bridge: Solace PubSub+ (MQTT)  ->  Fabric Eventstream custom endpoint (Kafka).

Subscribes to ``<root>/#`` on Solace and forwards every enveloped record to a
Fabric Eventstream custom endpoint by reusing ``src.producer.Producer`` (so the
topic + keying are identical to the direct path). This process IS the
"Solace -> Eventstream" hop -- point the BHS_KAFKA_* env at whichever (new)
Eventstream you want to feed:

    simulator  ->  Solace  ->  [THIS BRIDGE]  ->  Fabric Eventstream

Env:
    BHS_SOLACE_*   (same as solace_publish.py)  -> the SOURCE (Solace)
    BHS_KAFKA_*    + BHS_DRY_RUN                 -> the SINK (Eventstream)
                                                   (same vars run_live.ps1 uses)
Keep this running while you publish banks with demo_stream_solace.ps1.
"""
from __future__ import annotations

import json
import os
import signal
import ssl
import sys

import paho.mqtt.client as mqtt

from src.producer import Producer

_producer = Producer()   # reads BHS_KAFKA_* / BHS_DRY_RUN at construction
_count = 0


def on_connect(client, userdata, flags, rc, *args):
    root = os.getenv("BHS_SOLACE_TOPIC_ROOT", "bhs/events").strip("/")
    sub = f"{root}/#"
    print(f"[bridge] connected (rc={rc}); subscribing '{sub}'")
    client.subscribe(sub, qos=1)


def on_message(client, userdata, msg):
    global _count
    try:
        envelope = json.loads(msg.payload.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - skip a single bad frame, keep bridging
        print(f"[bridge] skip bad payload on {msg.topic}: {exc}")
        return
    _producer.produce(envelope)
    _count += 1
    if _count % 100 == 0:
        _producer.flush()
        print(f"[bridge] forwarded {_count} records")


def main() -> None:
    host = os.getenv("BHS_SOLACE_HOST", "localhost")
    port = int(os.getenv("BHS_SOLACE_PORT", "8883"))
    use_tls = os.getenv("BHS_SOLACE_TLS", "true").lower() == "true"
    user = os.getenv("BHS_SOLACE_USERNAME", "")
    pwd = os.getenv("BHS_SOLACE_PASSWORD", "")
    cid = os.getenv("BHS_SOLACE_CLIENT_ID", "bhs-bridge")

    client = mqtt.Client(client_id=cid, protocol=mqtt.MQTTv311, clean_session=False)
    if user:
        client.username_pw_set(user, pwd)
    if use_tls:
        client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.on_connect = on_connect
    client.on_message = on_message

    print(f"[bridge] connecting Solace {host}:{port} tls={use_tls} as '{user or 'anon'}'")
    client.connect(host, port, keepalive=60)

    def _stop(*_):
        print(f"[bridge] stopping (forwarded {_count} records)...")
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
