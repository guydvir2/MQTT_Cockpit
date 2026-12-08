from cockpit.import_csv import dedupe_imported, import_files
from cockpit.parser import parse
from cockpit.store import Store


def _csv(tmp_path):
    p = tmp_path / "mqtt_data_2026_12.csv"
    p.write_text("Timestamp,From,Topic,Message\n"
                 "2026-12-08T04:50:30,DvirHome/Messages,1Floor/ParentsBathroom,[Rel3][1]\n"
                 "2026-12-08T04:51:56,DvirHome/Messages,1Floor/ParentsBathroom,[Rel3][0]\n", encoding="utf-8")
    return str(p)


def test_import_twice_adds_once(tmp_path):
    s = Store(":memory:")
    f = _csv(tmp_path)
    assert import_files(s, [f]) == (2, 0)
    assert import_files(s, [f]) == (0, 2)
    assert s.count() == 2


def test_dedupe_only_touches_imported_rows(tmp_path):
    s = Store(":memory:")
    f = _csv(tmp_path)
    import_files(s, [f])
    # simulate the old double import (bypassing the new skip check)
    rows = s.query(limit=10)
    s.add_messages([{k: r[k] for k in ("ts", "recv_ts", "source", "topic", "message", "raw", "parsed")} for r in rows])
    # two identical LIVE messages (a real re-trigger) must survive
    live = parse("[2026-12-08 05:40:00][1Floor/ParentsBathroom] [Rel3][1]", "DvirHome/Messages", 1796700000.25)
    s.add_messages([live, dict(live, recv_ts=1796700000.75)])
    assert s.count() == 6
    assert dedupe_imported(s) == 2
    assert s.count() == 4
    assert dedupe_imported(s) == 0
