"""One-time import of v1 monthly CSV logs into the v2 database.

    python -m cockpit.import_csv logs/mqtt_data_*.csv
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime

from .settings import Settings
from .store import Store


def import_files(store: Store, paths: list[str]) -> int:
    total = 0
    for path in paths:
        batch = []
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    ts = datetime.fromisoformat(row["Timestamp"]).timestamp()
                except (KeyError, ValueError):
                    continue
                batch.append({"ts": ts, "recv_ts": ts, "source": row.get("From") or "Unknown",
                              "topic": row.get("Topic", ""), "message": row.get("Message", ""),
                              "raw": f"[{row['Timestamp']}][{row.get('Topic', '')}] {row.get('Message', '')}",
                              "parsed": True})
                if len(batch) >= 1000:
                    total += len(store.add_messages(batch)); batch = []
        total += len(store.add_messages(batch))
        print(f"{path}: done")
    return total


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python -m cockpit.import_csv <csv files...>")
    n = import_files(Store(Settings.load().db_path), sys.argv[1:])
    print(f"Imported {n} messages")
