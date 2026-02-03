import paho.mqtt.client as mqtt
from parser import MessageParser
from datastore import DataStore
import time

class MQTTClient:
    def __init__(self, config, datastore):
        self.config = config
        self.datastore = datastore
        self.parser = MessageParser()
        self.client = mqtt.Client()
        self.connected = False
        
        self.client.username_pw_set(config.username, config.password)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
    
    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(f"Connected successfully with result code {rc}")
            self.connected = True
            for topic in self.config.topics:
                client.subscribe(topic)
                print(f"Subscribed to {topic}")
        else:
            print(f"Connection failed with result code {rc}")
            self.connected = False
    
    def on_disconnect(self, client, userdata, rc):
        self.connected = False
        if rc != 0:
            print(f"Unexpected disconnection. Reconnecting...")
    
    def on_message(self, client, userdata, msg):
        raw = msg.payload.decode('utf-8')
        parsed = self.parser.parse(raw)
        if parsed:
            parsed['from_topic'] = msg.topic
            self.datastore.add(parsed)
    
    def connect(self):
        while True:
            try:
                print(f"Attempting to connect to {self.config.host}:{self.config.port}...")
                self.client.connect(self.config.host, self.config.port, 60)
                break
            except Exception as e:
                print(f"Connection failed: {e}. Retrying in 5 seconds...")
                time.sleep(5)
    
    def start(self):
        self.client.loop_start()
        self.client.reconnect_delay_set(min_delay=1, max_delay=60)
    
    def publish(self, topic, message):
        """Publish a message to a topic"""
        if not self.connected:
            raise Exception("Not connected to MQTT broker")
        
        result = self.client.publish(topic, message)
        if result.rc != 0:
            raise Exception(f"Publish failed with return code {result.rc}")
        return result
    
    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()
