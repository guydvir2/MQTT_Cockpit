import re
from datetime import datetime

class MessageParser:
    @staticmethod
    def parse(raw_message):
        """Parse message format: [timestamp][topic] + free format"""
        pattern = r'\[([^\]]+)\]\s*\[([^\]]+)\]\s*(.*)'
        match = re.match(pattern, raw_message)
        
        if match:
            timestamp_str, topic, msg = match.groups()
            try:
                timestamp = datetime.fromisoformat(timestamp_str.strip())
            except:
                try:
                    timestamp = datetime.strptime(timestamp_str.strip(), '%Y-%m-%d %H:%M:%S')
                except:
                    timestamp = datetime.now()
            
            return {
                'timestamp': timestamp,
                'topic': topic.strip(),
                'message': msg.strip(),
                'raw': raw_message
            }
        return None
