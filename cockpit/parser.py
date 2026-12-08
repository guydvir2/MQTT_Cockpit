"""Payload parser for the two DvirHome log formats.

1. [timestamp][topic] message
2. [timestamp] Topic[topic] message   (or "Topic: [topic]", the TAS2 boot log)

Unlike v1, unknown formats are KEPT (parsed=False), never dropped.
"""
from __future__ import annotations

import re
from datetime import datetime

_FMT2 = re.compile(r"\[([^\]]+)\]\s*Topic:?\s*\[([^\]]+)\]\s*(.*)", re.S)  # also TAS2 boot log "Topic: [x]"
_FMT1 = re.compile(r"\[([^\]]+)\]\s*\[([^\]]+)\]\s*(.*)", re.S)


def _ts(text: str) -> float | None:
    text = text.strip()
    for fn in (datetime.fromisoformat, lambda t: datetime.strptime(t, "%Y-%m-%d %H:%M:%S")):
        try:
            return fn(text).timestamp()
        except ValueError:
            pass
    return None


def parse(raw: str, source_topic: str, recv_ts: float) -> dict:
    """Return a message record. ts = device timestamp if present, else receive time."""
    for rx in (_FMT2, _FMT1):
        m = rx.match(raw)
        if m:
            ts_str, topic, msg = m.groups()
            return {
                "ts": _ts(ts_str) or recv_ts,
                "recv_ts": recv_ts,
                "source": source_topic,
                "topic": topic.strip(),
                "message": msg.strip(),
                "raw": raw,
                "parsed": True,
            }
    return {
        "ts": recv_ts,
        "recv_ts": recv_ts,
        "source": source_topic,
        "topic": source_topic,
        "message": raw.strip(),
        "raw": raw,
        "parsed": False,
    }
