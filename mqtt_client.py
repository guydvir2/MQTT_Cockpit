import paho.mqtt.client as mqtt
from parser import MessageParser
from datastore import DataStore

class MQTTClient:
    def __init__(self, config, datastore):
        self.config = config
        self.datastore = datastore
        self.parser = MessageParser()
        self.client = mqtt.Client()
        
        self.client.username_pw_set(config.username, config.password)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
    
    def on_connect(self, client, userdata, flags, rc):
        print(f"Connected with result code {rc}")
        for topic in self.config.topics:
            client.subscribe(topic)
            print(f"Subscribed to {topic}")

    def on_message(self, client, userdata, msg):
        raw = msg.payload.decode('utf-8')
        parsed = self.parser.parse(raw)
        if parsed:
            parsed['from_topic'] = msg.topic  # Add this line - the actual MQTT topic
            self.datastore.add(parsed)
    
    def connect(self):
        self.client.connect(self.config.host, self.config.port, 60)
    
    def start(self):
        self.client.loop_start()
    
    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()
