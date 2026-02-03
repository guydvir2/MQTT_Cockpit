from config import Config
from datastore import DataStore
from mqtt_client import MQTTClient
from gui import GUI

def main():
    config = Config('config.ini')
    
    datastore = DataStore()
    mqtt_client = MQTTClient(config, datastore)
    
    mqtt_client.connect()
    mqtt_client.start()
    
    gui = GUI(datastore, subscribed_topics=config.topics, auto_save_file="mqtt_data", mqtt_client=mqtt_client)
    
    try:
        gui.run()
    finally:
        mqtt_client.stop()

if __name__ == "__main__":
    main()
