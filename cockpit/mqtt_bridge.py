"""MQTT client running in paho's own thread; hands events to asyncio safely.

v1 touched shared lists from the paho thread while Tk read them. Here every
event crosses into the asyncio loop via call_soon_threadsafe -> Queue.
"""
from __future__ import annotations

import asyncio
import logging
import time

import paho.mqtt.client as mqtt

log = logging.getLogger("cockpit.mqtt")


class MqttBridge:
    def __init__(self, settings, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue):
        self.s = settings
        self.loop = loop
        self.queue = queue
        self.connected = False
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=f"{settings.mqtt_client_id}-{int(time.time()) % 100000}")
        if settings.mqtt_username:
            self.client.username_pw_set(settings.mqtt_username, settings.mqtt_password or None)
        self.client.reconnect_delay_set(min_delay=1, max_delay=60)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    # ---- paho thread ----
    def _emit(self, item: tuple) -> None:
        self.loop.call_soon_threadsafe(self.queue.put_nowait, item)

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.warning("connect refused: %s", reason_code)
            self._emit(("conn", "DISCONNECTED", f"refused: {reason_code}", time.time()))
            return
        self.connected = True
        for t in self.s.topics:
            client.subscribe(t)
        log.info("connected to %s:%s, subscribed %s", self.s.mqtt_host, self.s.mqtt_port, self.s.topics)
        self._emit(("conn", "CONNECTED", f"{self.s.mqtt_host}:{self.s.mqtt_port}", time.time()))

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        was = self.connected
        self.connected = False
        if was:
            log.warning("disconnected: %s", reason_code)
            self._emit(("conn", "DISCONNECTED", str(reason_code), time.time()))

    def _on_message(self, client, userdata, msg):
        payload = msg.payload.decode("utf-8", errors="replace")
        self._emit(("msg", msg.topic, payload, time.time()))

    # ---- control (any thread) ----
    def start(self) -> None:
        self.client.connect_async(self.s.mqtt_host, self.s.mqtt_port, keepalive=60)
        self.client.loop_start()

    def stop(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()

    def publish(self, topic: str, payload: str, retain: bool = False, qos: int = 0) -> None:
        if not self.connected:
            raise RuntimeError("Not connected to MQTT broker")
        info = self.client.publish(topic, payload, qos=qos, retain=retain)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"Publish failed (rc={info.rc})")
