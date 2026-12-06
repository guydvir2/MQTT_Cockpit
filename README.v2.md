# MQTT Cockpit v2 (alpha) — web backend

Designed by Guy Dvir · version shown at `/api/version`

## Run
```bash
pip3 install -r requirements.txt
python3 -m cockpit            # open http://<host>:8080  (API docs: /docs)
```
Config: `config.ini`, overridden by `config.local.ini` (git-ignored — put the password there) or env vars like `COCKPIT_MQTT_PASSWORD`.

Optional sections: `[STORAGE] db_path, retention_days` · `[HTTP] host, port` · `[RATEWATCH] min_per_min, factor, repeat_threshold, repeat_window_s, ignore`

## Import v1 logs
```bash
python3 -m cockpit.import_csv logs/mqtt_data_*.csv
```

## Service
`mqtt-cockpit.service` (no display needed). The v1 Tkinter app still runs as before.

## Tests
`python3 -m pytest tests` (end-to-end test needs `mosquitto`).
