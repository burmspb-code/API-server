"""Публикация команд профиля через MQTT."""

from __future__ import annotations

import paho.mqtt.client as mqtt

from src.modules.camera.settings import CameraSettings


class MqttError(RuntimeError):
    """Ошибка публикации команды в MQTT."""


class MqttClient:
    """Обёртка над paho-mqtt для команды смены профиля."""

    def __init__(self, settings: CameraSettings) -> None:
        """Сохранить адрес брокера, тему и таймаут."""
        self._settings = settings

    def publish(self, profile: str) -> None:
        """Опубликовать профиль с qos=1 и без retain."""
        try:
            client = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2,
                client_id="api-server",
            )
            client.connect(
                self._settings.mqtt_host,
                self._settings.mqtt_port,
                keepalive=10,
            )
            client.loop_start()
            try:
                message = client.publish(
                    self._settings.mqtt_topic,
                    profile,
                    qos=1,
                    retain=False,
                )
                message.wait_for_publish(timeout=self._settings.mqtt_timeout)
                if message.rc != mqtt.MQTT_ERR_SUCCESS:
                    raise MqttError("MQTT publish failed")
            finally:
                client.loop_stop()
                client.disconnect()
        except MqttError:
            raise
        except (OSError, mqtt.MQTTException, RuntimeError) as exc:
            raise MqttError(str(exc)) from exc
