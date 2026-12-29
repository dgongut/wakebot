"""Los ajustes de /settings, en settings.json."""

import threading

import config
from logger import error
from storage import read_json, write_json

DEFAULTS = {"language": None, "telemetry": True}
_lock = threading.Lock()
_values = None


def _load():
	global _values
	if _values is None:
		try:
			stored = read_json(config.SETTINGS_PATH, {})
		except (OSError, ValueError) as e:
			error(f"No se puede leer {config.SETTINGS_PATH}, se usan los ajustes por defecto: {e}")
			stored = {}
		_values = {**DEFAULTS, **(stored if isinstance(stored, dict) else {})}
	return _values


def get(key):
	with _lock:
		return _load()[key]


def put(key, value):
	with _lock:
		_load()[key] = value
		write_json(config.SETTINGS_PATH, _values)
