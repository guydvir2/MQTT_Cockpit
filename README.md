# MQTT Monitor

Complete IoT MQTT monitoring application with GUI.

## Features
- Real-time MQTT message monitoring
- Filter by subscription, topic, and date range
- Auto-save to monthly CSV files
- Alternating row colors for readability
- Auto-reconnect on connection loss
- Clock and uptime display

## Installation

1. Install dependencies:
```bash
pip3 install -r requirements.txt
```

2. Edit config.ini with your MQTT broker details:
```ini
[MQTT]
host = your_broker_host
port = 1883
username = your_username
password = your_password

[TOPICS]
topics = topic1, topic2
```

3. Run:
```bash
python3 main.py
```

## Autostart on Raspberry Pi

1. Edit mqtt-monitor.service and replace YOUR_USERNAME with your actual username

2. Copy service file:
```bash
sudo cp mqtt-monitor.service /etc/systemd/system/
```

3. Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable mqtt-monitor.service
sudo systemctl start mqtt-monitor.service
```

4. Check status:
```bash
sudo systemctl status mqtt-monitor.service
```

## File Format

Messages are saved to monthly CSV files: `mqtt_data_YYYY-MM.csv`

Columns: Timestamp, From (subscription), Topic, Message

## Message Format

Expected format: `[timestamp][topic] message content`

Example: `[2026-01-31 02:03:39] [DvirHome/alarmMonitor] Status: [armed_home]`
