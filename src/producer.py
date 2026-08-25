"""Kafka producer -> Fabric Eventstream custom endpoint.

Sends enveloped records to a Kafka-compatible endpoint (Eventstream custom
input exposes one). Falls back to a dry-run stdout writer when the broker
library is unavailable or ``BHS_DRY_RUN=true`` so the simulator always runs.
"""
from __future__ import annotations

import json
import sys
from typing import Any

from . import config


class _DryRunProducer:
    """Prints records instead of producing to a broker."""

    def __init__(self) -> None:
        self.count = 0

    def send(self, topic: str, key: str, value: dict[str, Any]) -> None:
        self.count += 1
        sys.stdout.write(f"[{self.count:05d}] {topic} key={key} "
                         f"{json.dumps(value, separators=(',', ':'))}\n")

    def flush(self) -> None:
        sys.stdout.flush()

    def close(self) -> None:
        self.flush()


class _KafkaProducer:
    """Thin wrapper over kafka-python's KafkaProducer."""

    def __init__(self, cfg: config.KafkaConfig) -> None:
        from kafka import KafkaProducer  # imported lazily

        kwargs: dict[str, Any] = {
            "bootstrap_servers": cfg.bootstrap_servers.split(","),
            "client_id": cfg.client_id,
            "value_serializer": lambda v: json.dumps(v).encode("utf-8"),
            "key_serializer": lambda k: k.encode("utf-8") if k else None,
            "security_protocol": cfg.security_protocol,
            "acks": "all",
            "linger_ms": 50,
            "retries": 3,
        }
        if cfg.sasl_mechanism:
            kwargs.update(
                sasl_mechanism=cfg.sasl_mechanism,
                sasl_plain_username=cfg.sasl_username,
                sasl_plain_password=cfg.sasl_password,
            )
        self._producer = KafkaProducer(**kwargs)

    def send(self, topic: str, key: str, value: dict[str, Any]) -> None:
        self._producer.send(topic, key=key, value=value)

    def flush(self) -> None:
        self._producer.flush()

    def close(self) -> None:
        self._producer.flush()
        self._producer.close()


class Producer:
    """Facade selecting the real or dry-run backend."""

    def __init__(self, cfg: config.KafkaConfig | None = None) -> None:
        self.cfg = cfg or config.KAFKA
        self.topic = self.cfg.topic
        self._backend = self._make_backend()

    def _make_backend(self):
        if self.cfg.dry_run:
            print("[producer] MODE: DRY-RUN (records go to stdout; set BHS_DRY_RUN=false to send).")
            return _DryRunProducer()
        # LIVE mode: do NOT silently fall back to dry-run - fail loudly so a
        # bad endpoint / missing library is obvious instead of looking like success.
        print(f"[producer] MODE: LIVE -> {self.cfg.bootstrap_servers} topic '{self.cfg.topic}'")
        return _KafkaProducer(self.cfg)

    def produce(self, envelope: dict[str, Any]) -> None:
        # Partition by the natural doc id so a bag's events keep order per key
        # when using natural keys; here we key by family+docid.
        key = f"{envelope['family']}:{envelope['@es-docid']}"
        self._backend.send(self.topic, key, envelope)

    def flush(self) -> None:
        self._backend.flush()

    def close(self) -> None:
        self._backend.close()
