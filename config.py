import configparser
import os

class Config:
    def __init__(self, config_file='config.ini'):
        self.config = configparser.ConfigParser()
        
        if not os.path.exists(config_file):
            raise FileNotFoundError(f"Config file '{config_file}' not found")
        
        self.config.read(config_file)
        
        self.host = self.config.get('MQTT', 'host')
        self.port = self.config.getint('MQTT', 'port')
        self.username = self.config.get('MQTT', 'username')
        self.password = self.config.get('MQTT', 'password')
        
        topics_str = self.config.get('TOPICS', 'topics')
        self.topics = [t.strip() for t in topics_str.split(',')]
