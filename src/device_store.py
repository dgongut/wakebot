"""Los dispositivos guardados.

Cada uno es un diccionario con name, mac e ip, y si los tiene:

- ssh, shutdown y reboot: el destino y los comandos para apagarlo y reiniciarlo
- broadcast: a qué dirección se manda la señal para despertarlo
- via: la MAC de otro dispositivo, con SSH, que la manda desde su red

Los botones llevan la clave de un dispositivo: su MAC, y si hay varios con la
misma (se podía hasta la 1.0), MAC/2, MAC/3… Así siguen valiendo los de los
mensajes de versiones anteriores, que llevan la MAC.
"""

import re
import threading

from storage import read_json, write_json

_HEX = re.compile(r"[0-9a-f]{12}")


class Unreadable(Exception):
	"""El fichero no se entiende. No se toca, para no perder lo que haya en él"""


def normalize_mac(text):
	"""La MAC como aa:bb:cc:dd:ee:ff, o None si no lo es. Vale con cualquier separador, o sin él"""
	digits = re.sub(r"[\s:.\-]", "", str(text)).lower()
	if not _HEX.fullmatch(digits) or digits in ("0" * 12, "f" * 12):
		return None
	return ":".join(digits[i:i + 2] for i in range(0, 12, 2))


def relay_of(device, devices):
	"""El equipo que manda la señal por él, si sigue estando y tiene SSH"""
	return next((other for other in devices if device.get("via") and other["mac"] == device["via"] and other.get("ssh")), None)


class DeviceStore:
	def __init__(self, path):
		self.path = path
		self._lock = threading.RLock()

	def all(self):
		"""Los dispositivos en su orden, cada uno con su clave en key"""
		devices, seen = [], {}
		for stored in self._read():
			mac = normalize_mac(stored["mac"]) or str(stored["mac"]).lower()
			seen[mac] = seen.get(mac, 0) + 1
			devices.append({**stored, "mac": mac, "key": mac if seen[mac] == 1 else f"{mac}/{seen[mac]}"})
		return devices

	def get(self, key):
		"""El de esa clave. Los botones de la 0.9 y la 1.0 llevan la MAC con puntos"""
		mac, slash, number = key.lower().partition("/")
		key = f"{normalize_mac(mac) or mac}{slash}{number}"
		return next((device for device in self.all() if device["key"] == key), None)

	def find(self, name):
		"""El que se llama así, sin mirar mayúsculas si no hay uno exacto"""
		devices = self.all()
		return (next((device for device in devices if device["name"] == name), None)
				or next((device for device in devices if device["name"].lower() == name.lower()), None))

	def add(self, name, mac, ip):
		with self._lock:
			self._write(self.all() + [{"name": name, "mac": mac, "ip": ip}])
			return self.find(name)

	def update(self, key, **fields):
		"""Cambia esos campos, y quita los que son None. Devuelve cómo queda"""
		with self._lock:
			devices = self.all()
			index = next((i for i, device in enumerate(devices) if device["key"] == key), None)
			if index is None:
				return None
			old_mac = devices[index]["mac"]
			devices[index].update(fields)
			if fields.get("mac"):
				for device in devices:
					if device.get("via") == old_mac:
						device["via"] = fields["mac"]
			self._write(devices)
			return self.all()[index]

	def remove(self, key):
		with self._lock:
			devices = self.all()
			gone = next((device for device in devices if device["key"] == key), None)
			if gone is None:
				return None
			left = [device for device in devices if device is not gone]
			if not any(device["mac"] == gone["mac"] for device in left):
				for device in left:
					if device.get("via") == gone["mac"]:
						device["via"] = None
			self._write(left)
			return gone

	def _read(self):
		try:
			devices = read_json(self.path, [])
		except ValueError as e:
			raise Unreadable(str(e)) from e
		if not isinstance(devices, list) or not all(isinstance(device, dict) and {"name", "mac", "ip"} <= device.keys() for device in devices):
			raise Unreadable("no es una lista de dispositivos")
		return devices

	def _write(self, devices):
		write_json(self.path, [{field: value for field, value in device.items() if field != "key" and value is not None} for device in devices])
