"""Variables de entorno y constantes."""

import os
import time

VERSION = "2.0.0"


def _env(name, default=""):
	"""Una variable vacía, que es lo que da «- TELEGRAM_GROUP=» en un compose, es
	como no ponerla. Y «abc» también: es lo que traían de relleno las imágenes
	hasta la 1.0, y un contenedor puede seguir arrastrándolo al actualizarse"""
	value = os.environ.get(name, "").strip()
	return default if value in ("", "abc") else value


TELEGRAM_TOKEN = _env("TELEGRAM_TOKEN")
ADMINS = [admin.strip() for admin in _env("TELEGRAM_ADMIN").split(",") if admin.strip()]
TELEGRAM_GROUP = _env("TELEGRAM_GROUP")
TELEGRAM_THREAD = _env("TELEGRAM_THREAD", "1")
# Solo hasta que se elige otro en /settings
LANGUAGE = _env("LANGUAGE", "es").lower()

os.environ["TZ"] = _env("TZ", "UTC")
time.tzset()

# Sin documentar, solo para desarrollo: las estadísticas salen un minuto después
# de cada arranque y a un servidor local. Nunca al de verdad, donde contarían
# como una instalación más
TELEMETRY_DEBUG = _env("TELEMETRY_DEBUG").lower() in ("1", "true", "yes")
TELEMETRY_ENDPOINT = _env(
	"TELEMETRY_ENDPOINT",
	"http://127.0.0.1:8000/v1/ping" if TELEMETRY_DEBUG else "https://telemetry.dgongut.com/v1/ping")

# La carpeta que se mapea como volumen. «devices» no lleva extensión desde la
# primera versión, y cambiarlo dejaría sin dispositivos a quien actualice
DATA_PATH = _env("DATA_PATH", "/app/data")
DEVICES_PATH = os.path.join(DATA_PATH, "devices")
SETTINGS_PATH = os.path.join(DATA_PATH, "settings.json")
TELEMETRY_PATH = os.path.join(DATA_PATH, "telemetry.json")
SSH_PATH = os.path.join(DATA_PATH, "ssh")

ANONYMOUS_USER_ID = "1087968824"
MAX_NAME_LENGTH = 46
QUESTION_SECONDS = 600  # Lo que espera el bot la respuesta a algo que ha preguntado
NOTICE_SECONDS = 45  # Lo que duran /version y /donate antes de borrarse solos
WAKE_SECONDS = 180  # Lo que se espera a que un equipo encienda
SHUTDOWN_SECONDS = 120  # Lo que se espera a que deje de responder
# Se toca cada vez que Telegram responde. Lo mira el HEALTHCHECK del Dockerfile
HEARTBEAT_PATH = _env("HEARTBEAT_PATH", "/tmp/wakebot.heartbeat")


def problem():
	"""Por qué no se puede arrancar, como (clave del texto, argumentos), o None"""
	if not TELEGRAM_TOKEN:
		return ("error_token",)
	if ":" not in TELEGRAM_TOKEN or any(char.isspace() for char in TELEGRAM_TOKEN):
		return ("error_token_invalid",)
	if not ADMINS:
		return ("error_admin",)
	if ANONYMOUS_USER_ID in ADMINS:
		return ("error_admin_anonymous",)
	if not TELEGRAM_THREAD.isdigit():
		return ("error_thread", TELEGRAM_THREAD)
	return None
