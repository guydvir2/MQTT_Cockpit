import re
from datetime import datetime


class MessageParser:
    @staticmethod
    def parse(raw_message):
        """Parse message formats:
        1. [timestamp][topic] + free format
        2. [timestamp] Topic[topic] msg
        """
        # Try format 2 first if message contains "Topic["
        if 'Topic[' in raw_message:
            pattern2 = r'\[([^\]]+)\]\s*Topic\[([^\]]+)\]\s*(.*)'
            match = re.match(pattern2, raw_message)
            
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
        
        # Try format 1: [timestamp][topic] message
        pattern1 = r'\[([^\]]+)\]\s*\[([^\]]+)\]\s*(.*)'
        match = re.match(pattern1, raw_message)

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