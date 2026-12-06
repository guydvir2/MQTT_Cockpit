"""Rate watch, level 1: per-topic flood and re-trigger loop detection.

- flood:  messages in the last 60 s > max(min_per_min, factor x normal rate)
- repeat: same payload N times in a row within repeat_window_s (re-trigger loop)

"Normal rate" is a slow moving average of each topic's per-minute rate.
Until a topic has 10 minutes of history only the absolute minimum applies.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

WINDOW_S = 60.0
WARMUP_MIN = 10
ALPHA = 0.05          # baseline smoothing per minute (about 20 min memory)


@dataclass
class _Topic:
    times: deque = field(default_factory=deque)
    baseline: float = 0.0
    minutes_seen: int = 0
    last_payload: str | None = None
    repeat_count: int = 0
    repeat_start: float = 0.0
    total: int = 0


class RateWatch:
    def __init__(self, min_per_min=10, factor=5.0, repeat_threshold=10,
                 repeat_window_s=300, ignore: list[str] | None = None):
        self.min_per_min = min_per_min
        self.factor = factor
        self.repeat_threshold = repeat_threshold
        self.repeat_window_s = repeat_window_s
        self.ignore = [p.rstrip("/") for p in (ignore or [])]
        self._t: dict[str, _Topic] = {}
        self._active: dict[tuple[str, str], dict] = {}

    def _ignored(self, topic: str) -> bool:
        return any(topic == p or topic.startswith(p + "/") for p in self.ignore)

    def observe(self, topic: str, payload: str, now: float) -> list[dict]:
        """Feed one message. Returns alerts that just STARTED (for push/notify)."""
        st = self._t.setdefault(topic, _Topic())
        st.total += 1
        st.times.append(now)
        self._trim(st, now)
        if payload == st.last_payload and now - st.repeat_start <= self.repeat_window_s:
            st.repeat_count += 1
        else:
            st.last_payload, st.repeat_count, st.repeat_start = payload, 1, now
        if self._ignored(topic):
            return []
        return self._evaluate(topic, st, now)

    def tick_minute(self, now: float) -> list[dict]:
        """Call once a minute: updates baselines, clears alerts that calmed down."""
        for st in self._t.values():
            self._trim(st, now)
            rate = len(st.times)
            # don't let a flood poison the baseline
            if st.minutes_seen >= WARMUP_MIN and rate > self._limit(st):
                rate = st.baseline
            st.baseline = rate if st.minutes_seen == 0 else (1 - ALPHA) * st.baseline + ALPHA * rate
            st.minutes_seen += 1
        ended = []
        for key, a in list(self._active.items()):
            topic, kind = key
            st = self._t[topic]
            still = (kind == "flood" and len(st.times) > self._limit(st)) or \
                    (kind == "repeat" and st.repeat_count >= self.repeat_threshold
                     and now - st.repeat_start <= self.repeat_window_s)
            if not still:
                ended.append({**self._active.pop(key), "ended": now})
        return ended

    def _trim(self, st: _Topic, now: float) -> None:
        while st.times and st.times[0] < now - WINDOW_S:
            st.times.popleft()

    def _limit(self, st: _Topic) -> float:
        if st.minutes_seen < WARMUP_MIN:
            return float(self.min_per_min)
        return max(self.min_per_min, self.factor * st.baseline)

    def _evaluate(self, topic: str, st: _Topic, now: float) -> list[dict]:
        new = []
        rate = len(st.times)
        if rate > self._limit(st):
            new += self._raise(topic, "flood", now, rate=rate,
                               normal=round(st.baseline, 1) if st.minutes_seen >= WARMUP_MIN else None)
        elif (topic, "flood") in self._active:
            self._active[(topic, "flood")]["rate"] = rate
        if st.repeat_count >= self.repeat_threshold:
            new += self._raise(topic, "repeat", now, count=st.repeat_count, payload=st.last_payload[:200])
        return new

    def _raise(self, topic, kind, now, **info) -> list[dict]:
        key = (topic, kind)
        if key in self._active:
            self._active[key].update(info, last=now)
            return []
        a = {"topic": topic, "kind": kind, "since": now, "last": now,
             "level": "red" if kind == "repeat" or info.get("rate", 0) > 2 * self.min_per_min else "yellow",
             **info}
        self._active[key] = a
        return [a]

    def snapshot(self, now: float) -> dict:
        topics = []
        for name, st in self._t.items():
            self._trim(st, now)
            topics.append({"topic": name, "rate": len(st.times), "normal": round(st.baseline, 1),
                           "total": st.total, "ignored": self._ignored(name)})
        topics.sort(key=lambda x: -x["rate"])
        alerts = sorted(self._active.values(), key=lambda a: (a["level"] != "red", -a["since"]))
        return {"alerts": alerts, "topics": topics}
