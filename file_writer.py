import csv
from datetime import datetime

class FileWriter:
    @staticmethod
    def save_to_csv(messages, filename=None):
        if not filename:
            filename = f"mqtt_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Timestamp', 'From', 'Topic', 'Message'])
            
            for msg in messages:
                writer.writerow([
                    msg['timestamp'].isoformat(),
                    msg.get('from_topic', 'Unknown'),
                    msg['topic'],
                    msg['message']
                ])
        
        return filename
