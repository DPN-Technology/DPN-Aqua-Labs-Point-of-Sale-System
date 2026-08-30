"""Aquarium hardware gateway.

Production tank telemetry enters DPN Aqua Labs through MQTT. The desktop
application is supervisory software; pumps, heaters and other safety-critical
hardware must retain independent physical fail-safes/controllers.
"""
from __future__ import annotations

import json
from datetime import datetime

try:
    import paho.mqtt.client as mqtt
except Exception:
    mqtt = None


class MQTTGateway:
    def __init__(self, on_reading=None, on_status=None):
        self.client = None
        self.on_reading = on_reading
        self.on_status = on_status
        self.connected = False
        self.subscriptions = []

    def connect(self, host, port=1883, username=None, password=None, tls=False, ca_certs=None):
        if mqtt is None:
            raise RuntimeError("paho-mqtt is not installed")
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if username:
            self.client.username_pw_set(username, password or "")
        if tls:
            self.client.tls_set(ca_certs=ca_certs)
        self.client.on_connect = self._connect
        self.client.on_disconnect = self._disconnect
        self.client.on_message = self._message
        self.client.connect(host, int(port), 60)
        self.client.loop_start()

    def _connect(self, client, userdata, flags, reason_code, properties=None):
        self.connected = True
        for topic, qos in list(self.subscriptions):
            try:
                client.subscribe(topic, qos=qos)
            except Exception:
                pass
        if self.on_status:
            self.on_status(True)

    def _disconnect(self, client, userdata, disconnect_flags, reason_code, properties=None):
        self.connected = False
        if self.on_status:
            self.on_status(False)

    def subscribe(self, topic, qos=1):
        item=(str(topic), int(qos))
        if item not in self.subscriptions:
            self.subscriptions.append(item)
        if self.client and self.connected:
            self.client.subscribe(item[0], qos=item[1])

    def publish(self, topic, payload):
        if self.client:
            self.client.publish(topic, json.dumps(payload), qos=1, retain=False)

    def _message(self, client, userdata, msg):
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            if isinstance(data, dict) and self.on_reading:
                self.on_reading(msg.topic, data, datetime.now())
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
            # Invalid device payloads are ignored instead of contaminating the
            # operational database with fabricated/default values.
            return

    def close(self):
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
            self.client = None
        self.connected = False
