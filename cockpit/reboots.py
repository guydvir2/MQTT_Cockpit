"""Rate watch level 2: device reboot detection.

A reboot is counted when any of these happens for a device:
1. text   — payload matches boot_regex ("reboot", "boot", "restart", "started"...)
2. LWT    — a .../LWT topic goes Offline -> Online (Tasmota and most firmwares)
3. uptime — an uptime counter (UptimeSec, uptime...) goes DOWN

Device = the topic, minus a trailing LWT/STATE/INFO*/STATUS* segment.
Alert when reboots in the last hour >= per_hour (yellow), >= 2x per_hour (red).
"""
from __future__ import annotations

import re
from collections import deque

from .values import extract, uptime_seconds

_TAIL = re.compile(r"/(LWT|STATE|INFO\d*|STATUS\d*|SENSOR)$", re.I)
WINDOW_S = 3600.0


class RebootWatch:
    def __init__(self, per_hour: int = 2,
                 boot_regex: str = r"\b(re)?boot(ed|ing)?\b|\brestart(ed|ing)?\b|\bstart(ed)? ?up\b|\bpower[- ]?on reset\b",
                 ignore: list[str] | None = None):
        self.per_hour = per_hour
        self.rx = re.compile(boot_regex, re.I) if boot_regex else None
        self.ignore = [p.rstrip("/") for p in (ignore or [])]
        self._events: dict[str, deque] = {}
        self._lwt: dict[str, str] = {}
        self._uptime: dict[str, float] = {}
        self._active: dict[str, dict] = {}
        self.log: deque = deque(maxlen=200)   # recent reboots, newest last

    @staticmethod
    def device(topic: str) -> str:
        return _TAIL.sub("", topic)

    def observe(self, topic: str, payload: str, now: float) -> list[dict]:
        dev = self.device(topic)
        if any(dev == p or dev.startswith(p + "/") for p in self.ignore):
            return []
        reason = None
        if topic.upper().endswith("/LWT"):
            p = payload.strip().lower()
            prev = self._lwt.get(dev)
            self._lwt[dev] = p
            if p == "online" and prev == "offline":
                reason = "came back online"
        else:
            if self.rx and self.rx.search(payload):
                reason = "boot message"
            up = uptime_seconds(extract(payload))
            if up is not None:
                prev = self._uptime.get(dev)
                self._uptime[dev] = up
                if prev is not None and up + 5 < prev and reason is None:
                    reason = "uptime reset"
        if not reason:
            return []
        ev = self._events.setdefault(dev, deque())
        ev.append(now)
        self.log.append({"device": dev, "ts": now, "reason": reason})
        return self._evaluate(dev, now)

    def _count(self, dev: str, now: float) -> int:
        ev = self._events.get(dev, deque())
        while ev and ev[0] < now - WINDOW_S:
            ev.popleft()
        return len(ev)

    def _evaluate(self, dev: str, now: float) -> list[dict]:
        n = self._count(dev, now)
        if n < self.per_hour:
            return []
        level = "red" if n >= 2 * self.per_hour else "yellow"
        a = self._active.get(dev)
        if a:
            escalated = a["level"] != level and level == "red"
            a.update(count=n, last=now, level=level)
            return [a] if escalated else []
        a = {"topic": dev, "kind": "reboot", "level": level, "count": n, "since": now, "last": now}
        self._active[dev] = a
        return [a]

    def tick(self, now: float) -> list[dict]:
        ended = []
        for dev, a in list(self._active.items()):
            if self._count(dev, now) < self.per_hour:
                ended.append({**self._active.pop(dev), "ended": now})
            else:
                a["count"] = self._count(dev, now)
        return ended

    def active(self) -> list[dict]:
        return list(self._active.values())

    def recent(self, limit: int = 50) -> list[dict]:
        return list(self.log)[-limit:][::-1]
