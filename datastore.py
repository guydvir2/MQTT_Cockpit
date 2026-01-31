from datetime import datetime

class DataStore:
    def __init__(self):
        self.messages = []
    
    def add(self, parsed_msg):
        if parsed_msg:
            self.messages.append(parsed_msg)
    
    def filter(self, topics=None, start_date=None, end_date=None):
        """Filter messages by topic and/or date range"""
        filtered = self.messages
        
        if topics:
            filtered = [m for m in filtered if m['topic'] in topics]
        
        if start_date:
            filtered = [m for m in filtered if m['timestamp'] >= start_date]
        
        if end_date:
            filtered = [m for m in filtered if m['timestamp'] <= end_date]
        
        return sorted(filtered, key=lambda x: x['timestamp'])
    
    def filter_list(self, message_list, topics=None, start_date=None, end_date=None):
        """Filter an existing list of messages"""
        filtered = message_list
        
        if topics:
            filtered = [m for m in filtered if m['topic'] in topics]
        
        if start_date:
            filtered = [m for m in filtered if m['timestamp'] >= start_date]
        
        if end_date:
            filtered = [m for m in filtered if m['timestamp'] <= end_date]
        
        return sorted(filtered, key=lambda x: x['timestamp'])
    
    def get_all_topics(self):
        return sorted(set(m['topic'] for m in self.messages))
