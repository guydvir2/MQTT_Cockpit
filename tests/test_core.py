import time

from cockpit.parser import parse
from cockpit.ratewatch import RateWatch
from cockpit.store import Store


def test_parse_format1():
    m = parse("[2026-01-31 02:03:39][DvirHome/alarmMonitor] Status: [armed_home]", "DvirHome/Messages", 1.0)
    assert m["parsed"] and m["topic"] == "DvirHome/alarmMonitor"
    assert m["message"] == "Status: [armed_home]" and m["source"] == "DvirHome/Messages"
    assert m["ts"] != 1.0


def test_parse_format2():
    m = parse("[2026-01-31T10:49:13] Topic[DvirHome/Windows/1Floors/ParentsBath] IP[192.168.30.14]", "DvirHome/log", 1.0)
    assert m["parsed"] and m["topic"] == "DvirHome/Windows/1Floors/ParentsBath"
    assert m["message"] == "IP[192.168.30.14]"


def test_parse_unknown_is_kept():
    m = parse('{"temp": 21.5}', "zigbee/sensor1", 5.0)
    assert not m["parsed"] and m["topic"] == "zigbee/sensor1" and m["ts"] == 5.0


def test_store_query_filters():
    s = Store(":memory:")
    now = time.time()
    s.add_messages([parse(f"[x][DvirHome/Windows/{i}] up 100%", "DvirHome/log", now + i) for i in range(5)])
    s.add_messages([parse("[x][DvirHome/Boiler] on", "DvirHome/Messages", now + 10)])
    assert s.count() == 6
    assert len(s.query(topic="DvirHome/Windows")) == 5          # prefix match
    assert len(s.query(topic="DvirHome/Win")) == 0              # not a partial-segment match
    assert s.query(q="boiler")[0]["topic"] == "DvirHome/Boiler"
    assert len(s.query(q="100%")) == 5                          # % is literal, not wildcard
    newest = s.query(limit=2)
    assert newest[0]["ts"] > newest[1]["ts"]
    assert len(s.query(before_id=newest[-1]["id"])) == 4        # paging


def test_ratewatch_flood_and_recovery():
    rw = RateWatch(min_per_min=10, factor=5)
    t = 1000.0
    alerts = []
    for i in range(12):
        alerts += rw.observe("lights/garden", f"p{i}", t + i)
    assert [a["kind"] for a in alerts] == ["flood"]
    assert rw.tick_minute(t + 200)[0]["kind"] == "flood"       # calmed down -> ended
    assert rw.snapshot(t + 200)["alerts"] == []


def test_ratewatch_repeat_loop():
    rw = RateWatch(min_per_min=1000, repeat_threshold=5)
    alerts = []
    for i in range(6):
        alerts += rw.observe("cover/kids", "down", 1000.0 + i * 20)
    assert [a["kind"] for a in alerts] == ["repeat"]
    assert alerts[0]["level"] == "red"


def test_ratewatch_learns_baseline_and_ignore():
    rw = RateWatch(min_per_min=5, factor=5, ignore=["cover"])
    t = 0.0
    for minute in range(12):                       # 20 msg/min is this topic's normal
        for i in range(20):
            rw.observe("busy/topic", str(i), t + minute * 60 + i)
        rw.tick_minute(t + minute * 60 + 59)
    assert rw.snapshot(t + 12 * 60)["alerts"] == []  # 20/min no longer alarming
    assert all(not rw.observe("cover/x", "same", 5000 + i) for i in range(50))  # ignored
