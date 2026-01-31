from config import Config
from datastore import DataStore
from mqtt_client import MQTTClient
from gui import GUI


def main():
    # Configuration - modify these parameters
    config = Config(
        host="192.168.30.2",  # MQTT broker host
        port=1883,  # MQTT broker port
        username="guy",  # MQTT username
        password="kupelu9e",  # MQTT password
        topics=["DvirHome/Messages", "DvirHome/log"]  # List of topics to subscribe
    )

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
