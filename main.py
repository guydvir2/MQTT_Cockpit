from config import Config
from datastore import DataStore
from mqtt_client import MQTTClient
from gui import GUI


def main():
    # Load configuration from config.ini
    config = Config('config.ini')

    # Initialize components
    datastore = DataStore()
    mqtt_client = MQTTClient(config, datastore)

    # Connect and start MQTT client
    mqtt_client.connect()
    mqtt_client.start()

    # Start GUI with auto-save enabled and subscribed topics
    gui = GUI(datastore, subscribed_topics=config.topics, auto_save_file="mqtt_data")

    try:
        gui.run()
    finally:
        mqtt_client.stop()


if __name__ == "__main__":
    main()