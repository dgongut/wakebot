"""El log del bot, por la salida estándar.

Nada de lo que escribe lleva el token. Va en la URL de cada petición a Telegram,
y una petición que falla dice su URL en el error: tal cual, el log que alguien
pega al pedir ayuda le daría el control del bot a quien lo leyera.
"""

import logging
import re
import sys
import threading
import traceback
from datetime import datetime

import config

_TOKEN = re.compile(r"\d{6,}(?::|%3[Aa])[A-Za-z0-9_-]{30,}")
MASK = "<token>"


def mask(text):
	text = str(text)
	if config.TELEGRAM_TOKEN:
		text = text.replace(config.TELEGRAM_TOKEN, MASK)
	return _TOKEN.sub(MASK, text)


def _log(level, message):
	print(f"{datetime.now():%Y-%m-%d %H:%M:%S} - {level}: {mask(message)}", flush=True)


def debug(message):
	_log("DEBUG", message)


def warning(message):
	_log("WARNING", message)


def error(message):
	_log("ERROR", message)


class _Masking(logging.Formatter):
	"""El formato que ya había, sin el token"""

	def __init__(self, formatter):
		super().__init__()
		self._formatter = formatter or logging.Formatter()

	def format(self, record):
		return mask(self._formatter.format(record))


def mask_everything(library_logger):
	"""Lo que escriben otros: la librería de Telegram cuando falla, y Python con una excepción que nadie recoge"""
	for handler in library_logger.handlers:
		handler.setFormatter(_Masking(handler.formatter))

	def show(kind, value, trace):
		sys.stderr.write(mask("".join(traceback.format_exception(kind, value, trace))))

	sys.excepthook = show
	threading.excepthook = lambda args: show(args.exc_type, args.exc_value, args.exc_traceback)
