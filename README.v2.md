# MQTT Cockpit v2 (alpha) — web backend

Designed by Guy Dvir · version shown at `/api/version`

## Run
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m cockpit            # open http://<host>:8080  (API docs: /docs)
```
Config: `config.ini`, overridden by `config.local.ini` (git-ignored — put the password there) or env vars like `COCKPIT_MQTT_PASSWORD`.

Optional sections: `[STORAGE] db_path, retention_days` · `[HTTP] host, port` · `[RATEWATCH] min_per_min, factor, repeat_threshold, repeat_window_s, ignore`

## Import v1 logs
```bash
python3 -m cockpit.import_csv logs/mqtt_data_*.csv   # safe to re-run
python3 -m cockpit.import_csv --dedupe              # remove duplicate imported rows
```

## Service
`mqtt-cockpit.service` (no display needed). The v1 Tkinter app still runs as before.

## Tests
`python3 -m pytest tests` (end-to-end test needs `mosquitto`).

## Charts
- **Activity**: messages over time for the current filter (amber bars = unusual peaks).
- **Values over time**: click a message; numbers in its payload (JSON fields, `Temp: 21.5`, `solar 54°C`) become charts.

## Rate watch level 2 — reboots
Counted from: boot/restart text, `.../LWT` going Offline → Online, or an uptime counter going down.
`[RATEWATCH] reboot_per_hour = 2` (red at 2x), `reboot_regex = ...`

## Telegram alerts (off by default)
```ini
[ALERTS]
mqtt_topic = DvirHome/Telegram     ; your Telegram bridge's input topic
mqtt_format = text                 ; or json
; or direct, secrets in config.local.ini:
; telegram_token = ...
; telegram_chat_id = ...
min_level = red                    ; red | yellow
cooldown_min = 15
```
All alerts are kept in history (`/api/alerts`, "Recent alerts" panel).

## Update button (self-update from GitHub)
Off until you set a PIN in `config.local.ini`:
```ini
[UPDATE]
pin = 1234
```
The header shows **Update available (n)** when GitHub has newer commits on the running branch (checked hourly, or click the footer).
Update = `git pull --ff-only` (+ `pip install` if requirements.txt changed) and a restart. If the new version doesn't answer within 45 s,
it goes back to the previous commit by itself. **Roll back** returns to the version before the last update.
Refused when tracked files were edited on the machine. Needs `git` and network access to GitHub on the server.
