import time

from cockpit.notifier import Notifier, format_alert
from cockpit.reboots import RebootWatch
from cockpit.settings import Settings
from cockpit.store import Store
from cockpit.parser import parse
from cockpit.values import extract


# ---------- values ----------
def test_extract_json_nested():
    v = extract('{"Time":"2026-12-07T10:00:00","Uptime":"0T01:00:00","UptimeSec":3600,"ENERGY":{"Power":12.5,"Voltage":231},"POWER":"ON"}')
    assert v == {"UptimeSec": 3600, "ENERGY.Power": 12.5, "ENERGY.Voltage": 231}


def test_extract_text_forms():
    assert extract("Heating ON · solar 54°C") == {"solar": 54}
    assert extract("Temp: 21.5, hum=48 rssi: -61") == {"Temp": 21.5, "hum": 48, "rssi": -61}
    assert extract("battery 87% ok") == {"battery": 87}


def test_extract_ignores_ips_dates_times():
    assert extract("IP[192.168.30.14]") == {}
    assert extract("at: 2026-12-07 10:00:00 done") == {}
    assert extract("Cover: down (schedule) 21:54") == {}


# ---------- reboots ----------
def test_reboot_text_alerts_at_threshold():
    rw = RebootWatch(per_hour=2)
    t = 1000.0
    assert rw.observe("DvirHome/Lights/Garden", "Device reboot · fw 2.4.1", t) == []
    a = rw.observe("DvirHome/Lights/Garden", "Device rebooted", t + 60)
    assert a and a[0]["kind"] == "reboot" and a[0]["level"] == "yellow" and a[0]["count"] == 2
    rw.observe("DvirHome/Lights/Garden", "reboot", t + 120)
    esc = rw.observe("DvirHome/Lights/Garden", "reboot", t + 180)
    assert esc and esc[0]["level"] == "red"                      # escalation is reported
    assert rw.tick(t + 4000)[0]["topic"] == "DvirHome/Lights/Garden"  # calmed down after an hour


def test_reboot_lwt_and_uptime():
    rw = RebootWatch(per_hour=1)
    assert rw.observe("tele/plug1/LWT", "Online", 0) == []        # first seen: not a reboot
    rw.observe("tele/plug1/LWT", "Offline", 10)
    a = rw.observe("tele/plug1/LWT", "Online", 20)
    assert a[0]["topic"] == "tele/plug1"
    rw2 = RebootWatch(per_hour=1)
    rw2.observe("tele/plug2/STATE", '{"UptimeSec": 5000}', 0)
    rw2.observe("tele/plug2/STATE", '{"UptimeSec": 5300}', 300)
    assert rw2.observe("tele/plug2/STATE", '{"UptimeSec": 12}', 600)[0]["topic"] == "tele/plug2"
    assert rw2.recent()[0]["reason"] == "uptime reset"


def test_reboot_no_false_positive():
    rw = RebootWatch(per_hour=1)
    assert rw.observe("DvirHome/Boiler", "Heating ON · solar 54°C", 0) == []
    assert rw.observe("DvirHome/x", "bootstrap config loaded", 0) == []


# ---------- notifier ----------
def _settings(**kw):
    s = Settings()
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def test_notifier_off_by_default():
    assert not Notifier(Settings()).notify({"topic": "a", "kind": "flood", "level": "red"})


def test_notifier_mqtt_cooldown_and_level():
    sent = []
    n = Notifier(_settings(alert_mqtt_topic="DvirHome/Telegram", alert_cooldown_min=15),
                 publish=lambda t, p: sent.append((t, p)))
    red = {"topic": "DvirHome/Lights/Garden", "kind": "repeat", "level": "red", "count": 12, "payload": "on"}
    assert not n.notify({**red, "level": "yellow"}, now=0)          # below min level
    assert n.notify(red, now=0) and not n.notify(red, now=60)       # cooldown
    assert n.notify(red, now=16 * 60)
    assert sent[0][0] == "DvirHome/Telegram" and "Re-trigger loop" in sent[0][1]


def test_notifier_telegram_bot():
    calls = []
    n = Notifier(_settings(telegram_token="T", telegram_chat_id="42"), sender=lambda u, d: calls.append((u, d)))
    assert n.notify({"topic": "dev", "kind": "reboot", "level": "red", "count": 4}, now=0)
    assert calls[0][0].endswith("/botT/sendMessage") and calls[0][1]["chat_id"] == "42"
    assert "4 reboots" in calls[0][1]["text"]


def test_format_alert_learning():
    assert "normal" not in format_alert({"topic": "x", "kind": "flood", "level": "yellow", "rate": 12, "normal": None})


# ---------- store: activity, alerts ----------
def test_store_activity_and_alerts():
    s = Store(":memory:")
    now = time.time()
    s.add_messages([parse(f"[x][DvirHome/Boiler] Temp: {20 + i}", "DvirHome/Messages", now - 3000 + i * 60) for i in range(50)])
    act = s.activity(since=now - 3600, until=now, buckets=6)
    assert sum(act["counts"]) == 50 and len(act["counts"]) == 6
    pts = s.messages_for_series("DvirHome/Boiler", None)
    assert len(pts) == 50 and pts[0][0] < pts[-1][0]
    s.add_alert({"topic": "t", "kind": "flood", "level": "red", "rate": 40, "since": now}, notified=True)
    a = s.alerts()[0]
    assert a["detail"]["rate"] == 40 and a["notified"]


def test_parser_tas2_boot_log_topic_colon():
    from cockpit.parser import parse
    m = parse("[2026-12-08T21:20:20] Topic: [DvirHome/1Floor/LaundryRoom] IP: [192.168.30.32] Cfg: [TAS2 v4.2.1]",
              "DvirHome/log", 1.0)
    assert m["parsed"] and m["topic"] == "DvirHome/1Floor/LaundryRoom"
    assert m["message"] == "IP: [192.168.30.32] Cfg: [TAS2 v4.2.1]"


def test_query_not_source_hides_log():
    from cockpit.store import Store
    s = Store(":memory:")
    base = {"recv_ts": 1.0, "raw": "", "parsed": True, "message": "x"}
    s.add_messages([{**base, "ts": 1.0, "source": "DvirHome/Messages", "topic": "A"},
                    {**base, "ts": 2.0, "source": "DvirHome/log", "topic": "B"}])
    assert [r["topic"] for r in s.query(not_source="DvirHome/log")] == ["A"]
    assert [r["topic"] for r in s.query(source="DvirHome/log")] == ["B"]
    assert sum(s.activity(since=0, until=10, buckets=10, not_source="DvirHome/log")["counts"]) == 1
