"""SQLite storage. Each message is written ONCE, in small batched transactions.

v1 rewrote the whole monthly CSV every second; this writes only new rows.
WAL + synchronous=NORMAL keeps SD-card wear low.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id       INTEGER PRIMARY KEY,
    ts       REAL NOT NULL,
    recv_ts  REAL NOT NULL,
    source   TEXT NOT NULL,
    topic    TEXT NOT NULL,
    message  TEXT NOT NULL,
    raw      TEXT NOT NULL,
    parsed   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_msg_ts       ON messages(ts);
CREATE INDEX IF NOT EXISTS ix_msg_topic_ts ON messages(topic, ts);
CREATE INDEX IF NOT EXISTS ix_msg_src_ts   ON messages(source, ts);

CREATE TABLE IF NOT EXISTS connection_events (
    id     INTEGER PRIMARY KEY,
    ts     REAL NOT NULL,
    event  TEXT NOT NULL,      -- CONNECTED / DISCONNECTED
    detail TEXT
);

CREATE TABLE IF NOT EXISTS alerts (
    id     INTEGER PRIMARY KEY,
    ts     REAL NOT NULL,
    topic  TEXT NOT NULL,
    kind   TEXT NOT NULL,     -- flood / repeat / reboot
    level  TEXT NOT NULL,
    detail TEXT,
    notified INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_alerts_ts ON alerts(ts);

CREATE TABLE IF NOT EXISTS sent (
    id      INTEGER PRIMARY KEY,
    ts      REAL NOT NULL,
    topic   TEXT NOT NULL,
    payload TEXT NOT NULL,
    ok      INTEGER NOT NULL,
    error   TEXT
);
"""

_COLS = ("id", "ts", "recv_ts", "source", "topic", "message", "raw", "parsed")


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
            self._db.executescript(SCHEMA)

    # ---------- writes ----------
    def add_messages(self, msgs: list[dict]) -> list[int]:
        """Insert a batch in ONE transaction. Returns new row ids."""
        ids = []
        with self._lock, self._db:
            for m in msgs:
                cur = self._db.execute(
                    "INSERT INTO messages(ts,recv_ts,source,topic,message,raw,parsed) VALUES (?,?,?,?,?,?,?)",
                    (m["ts"], m["recv_ts"], m["source"], m["topic"], m["message"], m["raw"], int(m["parsed"])),
                )
                ids.append(cur.lastrowid)
        return ids

    def add_connection_event(self, event: str, detail: str = "", ts: float | None = None) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO connection_events(ts,event,detail) VALUES (?,?,?)",
                             (ts or time.time(), event, detail))

    def add_sent(self, topic: str, payload: str, ok: bool, error: str = "") -> None:
        with self._lock, self._db:
            self._db.execute("INSERT INTO sent(ts,topic,payload,ok,error) VALUES (?,?,?,?,?)",
                             (time.time(), topic, payload, int(ok), error))

    def add_alert(self, a: dict, notified: bool = False) -> None:
        detail = {k: v for k, v in a.items() if k not in ("topic", "kind", "level", "since", "last", "type")}
        with self._lock, self._db:
            self._db.execute("INSERT INTO alerts(ts,topic,kind,level,detail,notified) VALUES (?,?,?,?,?,?)",
                             (a.get("since") or time.time(), a["topic"], a["kind"], a["level"],
                              json.dumps(detail, default=str), int(notified)))

    def alerts(self, since: float | None = None, limit: int = 200) -> list[dict]:
        sql, args = "SELECT * FROM alerts", []
        if since is not None:
            sql += " WHERE ts >= ?"; args.append(since)
        sql += " ORDER BY ts DESC LIMIT ?"; args.append(limit)
        with self._lock:
            rows = [dict(r) for r in self._db.execute(sql, args)]
        for r in rows:
            r["detail"] = json.loads(r["detail"] or "{}"); r["notified"] = bool(r["notified"])
        return rows

    def activity(self, *, since: float, until: float, buckets: int = 60, topic: str | None = None,
                 source: str | None = None, q: str | None = None, not_source: str | None = None) -> dict:
        """Message counts per time bucket (for the activity chart)."""
        size = max(1.0, (until - since) / buckets)
        where, args = ["ts >= ?", "ts < ?"], [since, until]
        self._filters(where, args, topic, source, q, not_source)
        sql = f"SELECT CAST((ts - ?) / ? AS INTEGER) b, COUNT(*) n FROM messages WHERE {' AND '.join(where)} GROUP BY b"
        counts = [0] * buckets
        with self._lock:
            for r in self._db.execute(sql, [since, size, *args]):
                if 0 <= r["b"] < buckets:
                    counts[r["b"]] += r["n"]
        return {"since": since, "bucket_s": size, "counts": counts}

    def messages_for_series(self, topic: str, since: float | None, limit: int = 5000) -> list[tuple]:
        sql, args = "SELECT ts, message FROM messages WHERE topic = ?", [topic]
        if since is not None:
            sql += " AND ts >= ?"; args.append(since)
        sql += " ORDER BY ts DESC LIMIT ?"; args.append(limit)
        with self._lock:
            return [(r["ts"], r["message"]) for r in self._db.execute(sql, args)][::-1]

    def purge_older_than(self, days: int) -> int:
        if days <= 0:
            return 0
        cutoff = time.time() - days * 86400
        with self._lock, self._db:
            return self._db.execute("DELETE FROM messages WHERE ts < ?", (cutoff,)).rowcount

    # ---------- reads ----------
    def query(self, *, topic: str | None = None, source: str | None = None,
              q: str | None = None, since: float | None = None, until: float | None = None,
              before_id: int | None = None, limit: int = 200, not_source: str | None = None) -> list[dict]:
        """Newest first. topic/source match exact or as prefix ('DvirHome/Windows')."""
        where, args = [], []
        self._filters(where, args, topic, source, q, not_source)
        if since is not None:
            where.append("ts >= ?"); args.append(since)
        if until is not None:
            where.append("ts <= ?"); args.append(until)
        if before_id is not None:
            where.append("id < ?"); args.append(before_id)
        sql = "SELECT * FROM messages"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY ts DESC, id DESC LIMIT ?"
        args.append(max(1, min(limit, 2000)))
        with self._lock:
            return [_row(r) for r in self._db.execute(sql, args)]

    @staticmethod
    def _filters(where: list, args: list, topic, source, q, not_source=None) -> None:
        if not_source:   # e.g. hide the log topic
            where.append("NOT (source = ? OR source LIKE ? ESCAPE '\\')")
            args += [not_source, _like_prefix(not_source)]
        if topic:
            where.append("(topic = ? OR topic LIKE ? ESCAPE '\\')")
            args += [topic, _like_prefix(topic)]
        if source:
            where.append("(source = ? OR source LIKE ? ESCAPE '\\')")
            args += [source, _like_prefix(source)]
        if q:
            where.append("(message LIKE ? ESCAPE '\\' OR topic LIKE ? ESCAPE '\\')")
            pat = f"%{_esc(q)}%"
            args += [pat, pat]

    def topics(self, since: float | None = None) -> list[dict]:
        sql = "SELECT source, topic, COUNT(*) n, MAX(ts) last_ts FROM messages"
        args: list = []
        if since is not None:
            sql += " WHERE ts >= ?"; args.append(since)
        sql += " GROUP BY source, topic ORDER BY source, topic"
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args)]

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]

    def connection_events(self, since: float | None = None, limit: int = 500) -> list[dict]:
        sql, args = "SELECT ts, event, detail FROM connection_events", []
        if since is not None:
            sql += " WHERE ts >= ?"; args.append(since)
        sql += " ORDER BY ts DESC LIMIT ?"; args.append(limit)
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args)]

    def sent_log(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM sent ORDER BY ts DESC LIMIT ?", (limit,))]

    def close(self) -> None:
        with self._lock:
            self._db.close()


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _like_prefix(s: str) -> str:
    return _esc(s.rstrip("/")) + "/%"


def _row(r: sqlite3.Row) -> dict:
    d = {k: r[k] for k in _COLS}
    d["parsed"] = bool(d["parsed"])
    return d
