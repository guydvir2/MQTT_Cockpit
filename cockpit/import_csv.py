"""Import v1 monthly CSV logs into the v2 database. Safe to run more than once.

    python -m cockpit.import_csv logs/mqtt_data_*.csv     # import (skips rows already there)
    python -m cockpit.import_csv --dedupe                 # remove duplicate IMPORTED rows

Imported rows are marked by recv_ts == ts. Live messages are never touched by
--dedupe: real repeats there are what Rate watch needs to see.
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime

from .settings import Settings
from .store import Store


def _exists(store: Store, m: dict) -> bool:
    with store._lock:
        return store._db.execute(
            "SELECT 1 FROM messages WHERE topic=? AND ts=? AND source=? AND message=? LIMIT 1",
            (m["topic"], m["ts"], m["source"], m["message"])).fetchone() is not None


def import_files(store: Store, paths: list[str]) -> tuple[int, int]:
    added = skipped = 0
    for path in paths:
        batch, seen = [], set()
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    ts = datetime.fromisoformat(row["Timestamp"]).timestamp()
                except (KeyError, ValueError):
                    continue
                m = {"ts": ts, "recv_ts": ts, "source": row.get("From") or "Unknown",
                     "topic": row.get("Topic", ""), "message": row.get("Message", ""),
                     "raw": f"[{row['Timestamp']}][{row.get('Topic', '')}] {row.get('Message', '')}",
                     "parsed": True}
                key = (m["ts"], m["source"], m["topic"], m["message"])
                if key in seen or _exists(store, m):
                    skipped += 1
                    continue
                seen.add(key)
                batch.append(m)
                if len(batch) >= 1000:
                    added += len(store.add_messages(batch)); batch = []
        added += len(store.add_messages(batch))
        print(f"{path}: done")
    return added, skipped


def dedupe_imported(store: Store) -> int:
    """Delete repeated imported rows, keeping the first copy of each."""
    with store._lock, store._db:
        return store._db.execute("""
            DELETE FROM messages
            WHERE recv_ts = ts
              AND id NOT IN (SELECT MIN(id) FROM messages WHERE recv_ts = ts
                             GROUP BY ts, source, topic, message)""").rowcount


if __name__ == "__main__":
    args = sys.argv[1:]
    store = Store(Settings.load().db_path)
    if args == ["--dedupe"]:
        print(f"Removed {dedupe_imported(store)} duplicate imported rows")
    elif args:
        a, s = import_files(store, args)
        print(f"Imported {a} messages, skipped {s} already present")
    else:
        sys.exit("usage: python -m cockpit.import_csv <csv files...>  |  --dedupe")
