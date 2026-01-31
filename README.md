# MQTT Monitor

IoT device monitoring utility with GUI for MQTT pub/sub messages.

## Features
- Subscribe to multiple MQTT topics
- Real-time message display
- Filter by topic and date range
- Export to CSV
- Message format: `[timestamp][topic][msg]`

## Installation
```bash
pip install -r requirements.txt
```

## Usage
1. Edit `main.py` and configure:
   - `host`: MQTT broker address
   - `port`: MQTT broker port (default 1883)
   - `username`: MQTT username
   - `password`: MQTT password
   - `topics`: List of topics to subscribe

2. Run:
```bash
python main.py
```

## GUI Controls
- **Topic dropdown**: Filter by specific topic or "All"
- **Date fields**: Format `YYYY-MM-DD` (e.g., `2025-01-30`)
- **Apply Filter**: Show filtered messages
- **Clear**: Reset all filters
- **Save CSV**: Export current view to CSV file

## Message Format
Expected format: `[timestamp][topic][msg]`

Example: `[2025-01-30T10:30:45][sensor/temp][25.5]`
