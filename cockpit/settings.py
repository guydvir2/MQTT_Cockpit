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

    @classmethod
    def load(cls, base_dir: str | Path = ".") -> "Settings":
        base = Path(base_dir)
        cp = configparser.ConfigParser()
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
        return s
