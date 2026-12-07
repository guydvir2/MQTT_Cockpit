"""Alert delivery: Telegram via your MQTT bridge and/or the Telegram Bot API.

Off by default. Each topic+kind is sent at most once per cooldown, and only
alerts at or above min_level ("yellow" or "red").
"""
from __future__ import annotations

import json
import logging
import time
import urllib.parse
import urllib.request

log = logging.getLogger("cockpit.notify")

ICON = {"red": "🔴", "yellow": "🟡", "green": "🟢"}
TITLE = {"flood": "Message flood", "repeat": "Re-trigger loop", "reboot": "Device reboots"}


def format_alert(a: dict, version: str = "") -> str:
    kind = a.get("kind", "")
    if kind == "flood":
        normal = a.get("normal")
        detail = f"{a.get('rate')} msgs/min" + (f" (normal {normal})" if normal is not None else "")
    elif kind == "repeat":
        detail = f"same payload x{a.get('count')}: {str(a.get('payload', ''))[:60]}"
    elif kind == "reboot":
        detail = f"{a.get('count')} reboots in the last hour"
    else:
        detail = ""
    return f"{ICON.get(a.get('level'), '')} MQTT Cockpit: {TITLE.get(kind, kind)}\n{a.get('topic')}\n{detail}".strip()


class Notifier:
    def __init__(self, settings, publish=None, sender=None):
        """publish(topic, payload) -> sends over MQTT; sender(url, data) -> HTTP POST (for tests)."""
        self.s = settings
        self.publish = publish
        self.sender = sender or _http_post
        self._last: dict[tuple, float] = {}
        self.sent_count = 0

    @property
    def enabled(self) -> bool:
        return bool(self.s.alert_mqtt_topic or (self.s.telegram_token and self.s.telegram_chat_id))

    def channels(self) -> list[str]:
        ch = []
        if self.s.alert_mqtt_topic:
            ch.append(f"MQTT {self.s.alert_mqtt_topic}")
        if self.s.telegram_token and self.s.telegram_chat_id:
            ch.append("Telegram bot")
        return ch

    def notify(self, alert: dict, now: float | None = None) -> bool:
        if not self.enabled:
            return False
        if self.s.alert_min_level == "red" and alert.get("level") != "red":
            return False
        now = time.time() if now is None else now
        key = (alert.get("topic"), alert.get("kind"), alert.get("level"))
        last = self._last.get(key)
        if last is not None and now - last < self.s.alert_cooldown_min * 60:
            return False
        self._last[key] = now
        text = format_alert(alert)
        ok = False
        if self.s.alert_mqtt_topic and self.publish:
            try:
                payload = text if self.s.alert_mqtt_format == "text" else json.dumps({**alert, "text": text})
                self.publish(self.s.alert_mqtt_topic, payload)
                ok = True
            except Exception as e:
                log.warning("alert via MQTT failed: %s", e)
        if self.s.telegram_token and self.s.telegram_chat_id:
            try:
                url = f"https://api.telegram.org/bot{self.s.telegram_token}/sendMessage"
                self.sender(url, {"chat_id": self.s.telegram_chat_id, "text": text})
                ok = True
            except Exception as e:
                log.warning("alert via Telegram failed: %s", e)
        self.sent_count += ok
        return ok


def _http_post(url: str, data: dict) -> None:
    body = urllib.parse.urlencode(data).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=10) as r:
        r.read()
