"""Pull numeric values out of payloads, for charts and uptime tracking.

Handles:
- JSON:             {"temp": 21.5, "ENERGY": {"Power": 12}}  -> temp, ENERGY.Power
- key: value        "Temp: 21.5", "rssi=-61"                  -> Temp, rssi
- label value unit  "solar 54°C", "battery 87%"               -> solar, battery
IP addresses, dates and times are ignored.
"""
from __future__ import annotations

import json
import re

_NUM = r"-?\d+(?:\.\d+)?"
_KV = re.compile(rf"([A-Za-z][A-Za-z0-9_]{{0,24}})\s*[:=]\s*({_NUM})(?![\d.:\-/])")
_UNIT = re.compile(rf"([A-Za-z][A-Za-z_]{{1,24}})\s+({_NUM})\s*(°C|°F|%|W|kW|kWh|V|A|mA|dBm|hPa|lux|ppm|s|min|h)(?![A-Za-z])")
_NOISE = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}|\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?|\d{1,2}:\d{2}(?::\d{2})?")
MAX_FIELDS = 20


def extract(message: str) -> dict[str, float]:
    out: dict[str, float] = {}
    text = message.strip()
    if text.startswith("{"):
        try:
            _walk(json.loads(text), "", out)
            return out
        except (ValueError, RecursionError):
            pass
    clean = _NOISE.sub(" ", text)
    for rx in (_KV, _UNIT):
        for m in rx.finditer(clean):
            if len(out) >= MAX_FIELDS:
                return out
            out.setdefault(m.group(1), float(m.group(2)))
    return out


def _walk(node, prefix: str, out: dict) -> None:
    if len(out) >= MAX_FIELDS:
        return
    if isinstance(node, bool):
        return
    if isinstance(node, (int, float)):
        out[prefix or "value"] = float(node)
    elif isinstance(node, dict):
        for k, v in node.items():
            _walk(v, f"{prefix}.{k}" if prefix else str(k), out)
    elif isinstance(node, str):
        try:
            out[prefix or "value"] = float(node)
        except ValueError:
            pass


def uptime_seconds(fields: dict[str, float]) -> float | None:
    """Find an uptime-like counter (UptimeSec, uptime, up_time...)."""
    for k, v in fields.items():
        if re.search(r"up_?time", k, re.I):
            return v
    return None
