"""WakeBot: despierta, apaga y reinicia los equipos de tu red desde Telegram.

Este fichero es el arranque de la imagen, /app/wakebot.py, y no se puede mover
ni cambiar de nombre: al actualizar recreando el contenedor sin su compose, como
hace docker-controller-bot, se puede quedar la orden de arranque del antiguo.
"""

import os
import signal
import sys
import time

import config
from i18n import get_text
from logger import debug, error, warning


def stop(_signal, _frame):
	"""Sin esto, docker stop espera diez segundos y mata el proceso"""
	debug("Parando WakeBot")
	sys.stdout.flush()
	os._exit(0)


def connect(bot):
	"""Espera a que haya red. False si Telegram no reconoce el token"""
	from telebot.apihelper import ApiTelegramException
	while True:
		try:
			debug(f"Conectado a Telegram como @{bot.get_me().username}")
			return True
		except ApiTelegramException as e:
			if e.error_code in (401, 404):
				return False
			warning(f"Telegram no contesta: {e}")
		except Exception as e:
			warning(f"No se puede conectar con Telegram: {e}")
		time.sleep(10)


def watch_polling(bot):
	"""Toca un fichero cada vez que Telegram responde. infinity_polling se traga
	todos los errores, así que un bot sin red, o con otro usando su token, sigue
	en marcha sin atender a nadie: el HEALTHCHECK mira cuándo se tocó"""
	get_updates = bot.get_updates

	def watched(*arguments, **options):
		updates = get_updates(*arguments, **options)
		with open(config.HEARTBEAT_PATH, "w", encoding="utf-8"):
			pass
		return updates

	bot.get_updates = watched


def main():
	signal.signal(signal.SIGTERM, stop)
	problem = config.problem()
	if problem:
		error(get_text(*problem))
		sys.exit(1)

	import chat
	import handlers
	import screens
	import stats
	from storage import is_volume

	debug(f"Iniciando WakeBot (v{config.VERSION})")
	if not connect(chat.bot):
		error(get_text("error_token_refused"))
		sys.exit(1)
	volume = is_volume(config.DATA_PATH)
	if not volume:
		warning(f"{config.DATA_PATH} no es un volumen: los dispositivos se perderán al recrear el contenedor")
	handlers.register()
	handlers.set_commands()
	where, topic = handlers.home()
	chat.send(where, *screens.started(volume), thread_id=topic)
	stats.client.start()
	watch_polling(chat.bot)
	chat.bot.infinity_polling(timeout=60, allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
	main()
