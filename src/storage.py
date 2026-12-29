"""Los ficheros JSON de la carpeta de datos."""

import json
import os


def read_json(path, default):
	"""Lo que hay en el fichero, o default si no existe. Uno que no es JSON da ValueError"""
	try:
		with open(path, encoding="utf-8") as handle:
			return json.load(handle)
	except FileNotFoundError:
		return default


def write_json(path, data):
	"""Lo escribe entero o no lo toca: un corte a la mitad no deja el fichero roto"""
	os.makedirs(os.path.dirname(path), exist_ok=True)
	temporary = f"{path}.tmp"
	with open(temporary, "w", encoding="utf-8") as handle:
		json.dump(data, handle, indent=4, ensure_ascii=False)
		handle.flush()
		os.fsync(handle.fileno())
	os.replace(temporary, path)


def is_volume(path):
	"""Si lo que hay en la carpeta sigue ahí al recrear el contenedor"""
	path = os.path.abspath(path)
	if os.path.ismount(path):
		return True
	try:
		with open("/proc/mounts", encoding="utf-8") as mounts:
			return any(line.split()[1] == path for line in mounts)
	except (OSError, IndexError):
		return False
