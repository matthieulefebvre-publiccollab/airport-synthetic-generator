"""ES-style envelope wrapper.

Every message on the wire is wrapped so Eventhouse landing is clean:

    {
      "family":     "bag-event",              # routing header -> table
      "event_time": "2026-07-13T09:32:14.512Z",
      "@created":   "...",                     # ES-style audit metadata
      "@updated":   "...",
      "@es-index":  "bhs-bag-event",
      "@es-docid":  "<stable id>",
      "meta":       { "airport": "lis", "terminal": "T1", "seq": 42 },
      "body":       { ...their exact record shape... }
    }

The ``body`` is left byte-for-byte in the source vendor shape; the envelope only
adds a thin routing/audit header.
"""
from __future__ import annotations

import hashlib
from typing import Any

from . import config

# family -> Eventhouse landing index/table suffix
_INDEX_PREFIX = "bhs"


def _es_index(family: str) -> str:
    return f"{_INDEX_PREFIX}-{family}"


def _docid(family: str, body: dict[str, Any]) -> str:
    """Stable, deterministic doc id derived from the record's natural keys."""
    if family == "bag-event":
        key = f"{body.get('bag-id')}|{body.get('tracking-point-type')}|{body.get('event-time')}"
    elif family == "system-alarm-event":
        key = f"{body.get('sourceId')}|{body.get('asset-name')}|{body.get('start')}|{body.get('event-key')}"
    elif family == "flight-leg":
        key = f"{body.get('flight-id')}|leg"
    elif family == "bag-tag":
        key = f"{body.get('bag-id')}|tag"
    elif family == "report-flight.fblb":
        key = f"{body.get('flight-id')}|fblb|{body.get('report-time')}"
    else:
        key = repr(sorted(body.items()))
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:24]


def wrap(family: str, event_time: str, body: dict[str, Any], seq: int) -> dict[str, Any]:
    """Wrap a vendor record in the routing/audit envelope."""
    return {
        "family": family,
        "event_time": event_time,
        "@created": event_time,
        "@updated": event_time,
        "@es-index": _es_index(family),
        "@es-docid": _docid(family, body),
        "meta": {
            "airport": config.AIRPORT,
            "terminal": config.TERMINAL,
            "seq": seq,
            "producer": config.KAFKA.client_id,
            "schema-version": "1.0",
        },
        "body": body,
    }
