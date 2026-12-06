"""End to end: real mosquitto broker -> backend -> API + WebSocket.
Skipped when mosquitto isn't installed."""
import shutil
import socket
import subprocess
import time

import paho.mqtt.publish as publish
import pytest
from fastapi.testclient import TestClient

from cockpit.app import create_app
from cockpit.settings import Settings

pytestmark = pytest.mark.skipif(not shutil.which("mosquitto"), reason="mosquitto not installed")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def broker():
    port = _free_port()
    p = subprocess.Popen(["mosquitto", "-p", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    yield port
    p.terminate(); p.wait()


def _wait(fn, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.1)
    return False


def test_full_flow(broker, tmp_path):
    s = Settings(mqtt_host="127.0.0.1", mqtt_port=broker, topics=["DvirHome/#"],
                 db_path=str(tmp_path / "t.db"), rate_min_per_min=5)
    with TestClient(create_app(s)) as c:
        assert _wait(lambda: c.get("/api/stats").json()["connected"])
        with c.websocket_connect("/ws") as ws:
            assert ws.receive_json()["type"] == "hello"
            publish.single("DvirHome/Messages", "[2026-01-31 02:03:39][DvirHome/alarmMonitor] Status: [armed_home]",
                           hostname="127.0.0.1", port=broker)
            ev = ws.receive_json()
            while ev["type"] == "conn":
                ev = ws.receive_json()
            assert ev["type"] == "msgs" and ev["items"][0]["topic"] == "DvirHome/alarmMonitor"

        # flood -> rate watch alert
        publish.multiple([("DvirHome/log", f"[x][DvirHome/Lights/Garden] on {i}") for i in range(8)],
                         hostname="127.0.0.1", port=broker)
        assert _wait(lambda: c.get("/api/ratewatch").json()["alerts"])
        assert c.get("/api/ratewatch").json()["alerts"][0]["topic"] == "DvirHome/Lights/Garden"

        # publish from the UI side, then see it come back
        assert c.post("/api/publish", json={"topic": "DvirHome/test", "payload": "ping"}).json()["ok"]
        assert _wait(lambda: c.get("/api/messages", params={"q": "ping"}).json())
        assert c.get("/api/sent").json()[0]["ok"] == 1

        st = c.get("/api/stats").json()
        assert st["total_messages"] == 10 and st["drops_24h"] == 0
        assert c.get("/api/version").json()["designed_by"] == "Guy Dvir"
