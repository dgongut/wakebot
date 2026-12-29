"""Las estadísticas anónimas.

Una vez al día, una foto de los ajustes y cuántas veces se ha usado cada comando
y cada botón, a telemetry.dgongut.com. Solo números, sí o no y valores de listas
cerradas. Lo que se puede enviar está declarado en projects/wakebot.yaml del
repositorio telemetry, cuyo servidor descarta lo demás, y se ve en
https://stats.dgongut.com/wakebot/privacy

Activadas por defecto. No se cuenta ni se envía nada si se apagan en /settings,
con TELEMETRY=false, o si la carpeta de datos no es un volumen: sin él, cada vez
que se recreara el contenedor contaría como una instalación nueva.
"""

import telemetry

import config
import i18n
import network
import settings
from device_store import DeviceStore
from logger import debug
from storage import is_volume

_persistent = None


def forced_off():
	"""Qué las apaga aunque el ajuste diga que sí: env, volume, o None"""
	global _persistent
	if telemetry.disabled_by_environment():
		return "env"
	if _persistent is None:
		_persistent = is_volume(config.DATA_PATH)
	return None if _persistent else "volume"


def enabled():
	return forced_off() is None and bool(settings.get("telemetry"))


def _metrics():
	devices = DeviceStore(config.DEVICES_PATH).all()
	mine = network.interfaces()
	return {
		"devices": len(devices),
		"devices_ssh": sum(1 for device in devices if device.get("ssh")),
		"devices_other_network": sum(1 for device in devices if network.valid_ip(device["ip"]) and not network.is_local(device["ip"], mine)),
		"devices_broadcast": sum(1 for device in devices if device.get("broadcast")),
		"devices_relay": sum(1 for device in devices if device.get("via")),
		"language": i18n.language(),
		"admins": len(config.ADMINS),
		"telegram_group": bool(config.TELEGRAM_GROUP),
	}


client = telemetry.Telemetry(
	project="wakebot",
	version=config.VERSION,
	state_path=config.TELEMETRY_PATH,
	metrics=_metrics,
	enabled=enabled,
	endpoint=config.TELEMETRY_ENDPOINT,
	log=debug,
	debug=config.TELEMETRY_DEBUG,
)


def count(key):
	try:
		client.count(key)
	except Exception as e:
		debug(f"No se ha podido contar {key}: {e}")


def switch(on):
	settings.put("telemetry", on)
	if not on:
		client.forget()
