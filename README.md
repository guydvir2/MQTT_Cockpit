# MQTT Monitor

Complete IoT MQTT monitoring application with GUI.

## Features
- Real-time MQTT message monitoring
- Filter by subscription, topic, and date range
- Send MQTT messages directly from the GUI
- Connection status indicator (green/red light)
- Auto-save to monthly CSV files in logs/ folder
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

## File Storage

All log files are automatically saved to the `logs/` folder:
- Monthly received messages: `logs/mqtt_data_YYYY-MM.csv`
- Sent messages log: `logs/sent_messages.log`
- Connection events log: `logs/connection_events.log`
- The logs folder is created automatically if it doesn't exist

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

Messages are saved to monthly CSV files: `logs/mqtt_data_YYYY-MM.csv`

Columns: Timestamp, From (subscription), Topic, Message

## Message Format

Supported formats:
1. `[timestamp][topic] message content`
2. `[timestamp] Topic[topic] message content`

Examples: 
- `[2026-01-31 02:03:39][DvirHome/alarmMonitor] Status: [armed_home]`
- `[2026-01-31T10:49:13] Topic[DvirHome/Windows/1Floors/ParentsBath] IP[192.168.30.14]`
