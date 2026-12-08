"""Settings: config.ini, then config.local.ini (git-ignored), then env vars.

Secrets belong in config.local.ini or env (COCKPIT_MQTT_PASSWORD), never in git.
"""
from __future__ import annotations

import configparser
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_client_id: str = "mqtt-cockpit"
    topics: list[str] = field(default_factory=lambda: ["#"])

    db_path: str = "data/cockpit.db"
    retention_days: int = 365          # 0 = keep forever

    http_host: str = "0.0.0.0"
    http_port: int = 8080

    # Rate watch (level 1)
    rate_min_per_min: int = 10         # never alert below this rate
    rate_factor: float = 5.0           # alert when rate > factor x normal
    repeat_threshold: int = 10         # same payload N times in a row
    repeat_window_s: int = 300         # ...within this many seconds
    rate_ignore: list[str] = field(default_factory=list)  # topic prefixes

    # Reboot watch (level 2)
    reboot_per_hour: int = 2           # alert at N reboots/hour (red at 2N)
    reboot_regex: str = r"\b(re)?boot(ed|ing)?\b|\brestart(ed|ing)?\b|\bstart(ed)? ?up\b|\bpower[- ]?on reset\b"

    # Alerts out (all off until configured)
    alert_mqtt_topic: str = ""         # e.g. your Telegram bridge's input topic
    alert_mqtt_format: str = "text"    # text | json
    telegram_token: str = ""           # direct Bot API (secret: config.local.ini / env)
    telegram_chat_id: str = ""
    alert_min_level: str = "red"       # red | yellow
    alert_cooldown_min: int = 15

    # Self-update button (off until a PIN is set in config.local.ini: [UPDATE] pin = ...)
    update_pin: str = ""

    @classmethod
    def load(cls, base_dir: str | Path = ".") -> "Settings":
        base = Path(base_dir)
        cp = configparser.ConfigParser(interpolation=None)
        cp.read([base / "config.ini", base / "config.local.ini"])
        s = cls()

        def get(sec, key, cast=str, default=None):
            env = os.environ.get(f"COCKPIT_{sec}_{key}".upper())
            if env is not None:
                return cast(env)
            if cp.has_option(sec, key):
                return cast(cp.get(sec, key))
            return default

        def as_list(v):
            return [t.strip() for t in v.split(",") if t.strip()]

        s.mqtt_host = get("MQTT", "host", default=s.mqtt_host)
        s.mqtt_port = get("MQTT", "port", int, s.mqtt_port)
        s.mqtt_username = get("MQTT", "username", default=s.mqtt_username)
        s.mqtt_password = get("MQTT", "password", default=s.mqtt_password)
        s.mqtt_client_id = get("MQTT", "client_id", default=s.mqtt_client_id)
        s.topics = get("TOPICS", "topics", as_list, s.topics)
        s.db_path = get("STORAGE", "db_path", default=s.db_path)
        s.retention_days = get("STORAGE", "retention_days", int, s.retention_days)
        s.http_host = get("HTTP", "host", default=s.http_host)
        s.http_port = get("HTTP", "port", int, s.http_port)
        s.rate_min_per_min = get("RATEWATCH", "min_per_min", int, s.rate_min_per_min)
        s.rate_factor = get("RATEWATCH", "factor", float, s.rate_factor)
        s.repeat_threshold = get("RATEWATCH", "repeat_threshold", int, s.repeat_threshold)
        s.repeat_window_s = get("RATEWATCH", "repeat_window_s", int, s.repeat_window_s)
        s.rate_ignore = get("RATEWATCH", "ignore", as_list, s.rate_ignore)
        s.reboot_per_hour = get("RATEWATCH", "reboot_per_hour", int, s.reboot_per_hour)
        s.reboot_regex = get("RATEWATCH", "reboot_regex", default=s.reboot_regex)
        s.alert_mqtt_topic = get("ALERTS", "mqtt_topic", default=s.alert_mqtt_topic)
        s.alert_mqtt_format = get("ALERTS", "mqtt_format", default=s.alert_mqtt_format)
        s.telegram_token = get("ALERTS", "telegram_token", default=s.telegram_token)
        s.telegram_chat_id = get("ALERTS", "telegram_chat_id", default=s.telegram_chat_id)
        s.alert_min_level = get("ALERTS", "min_level", default=s.alert_min_level)
        s.alert_cooldown_min = get("ALERTS", "cooldown_min", int, s.alert_cooldown_min)
        s.update_pin = get("UPDATE", "pin", default=s.update_pin)
        return s
