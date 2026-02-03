import csv
from datetime import datetime
import os

class FileWriter:
    @staticmethod
    def save_to_csv(messages, filename=None):
        # Create logs directory if it doesn't exist
        logs_dir = "logs"
        if not os.path.exists(logs_dir):
            os.makedirs(logs_dir)
        
        if not filename:
            filename = f"mqtt_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        # Add logs directory to filename if not already included
        if not filename.startswith(logs_dir + os.sep):
            filename = os.path.join(logs_dir, os.path.basename(filename))
        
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
