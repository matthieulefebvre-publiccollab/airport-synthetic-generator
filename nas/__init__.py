"""Synthetic FAA NAS / FIXM 3.0 flight-message simulator.

A self-contained, deterministic generator that emits FlightMessageType XML
byte-shaped like the samples in ``lawa/data`` and publishes them to Solace
PubSub+ on a separate topic root (``nas/flights/...``). It does NOT touch the
BHS (baggage) simulator under ``src/``.
"""
