"""Los mensajes: mandarlos, cambiarlos y borrarlos.

Los botones van dentro del mensaje y con color, y el color dice algo:

- verde: lo que está activado o elegido, o seguir adelante con lo que se ha pedido
- rojo: lo que borra o apaga
- azul: lo que el bot propone
- ninguno: todo lo demás
"""

import html
import re
import threading
import time
from collections import OrderedDict

import telebot
from requests.exceptions import ConnectionError as NoConnection
from requests.exceptions import ConnectTimeout
from telebot.apihelper import ApiTelegramException
from telebot.types import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup, InputRichMessage, LinkPreviewOptions

import config
import rich_text
from logger import debug, error, mask_everything, warning

GREEN, RED, BLUE = "success", "danger", "primary"
ATTEMPTS = 3
MAX_LENGTH = 4096  # De un mensaje normal

bot = telebot.TeleBot(config.TELEGRAM_TOKEN or "0:0", threaded=True, num_threads=8)
mask_everything(telebot.logger)


# ---------------------------------------------------------------------------
# BOTONES
# ---------------------------------------------------------------------------

def button(text, data, style=None):
	return InlineKeyboardButton(text, callback_data=data, style=style)


def copy_button(text, copied):
	return InlineKeyboardButton(text, copy_text=CopyTextButton(copied))


def keyboard(*rows):
	"""Cada fila es un botón o varios. Las vacías no cuentan"""
	rows = [list(row) if isinstance(row, (list, tuple)) else [row] for row in rows if row]
	return InlineKeyboardMarkup(keyboard=[[one for one in row if one] for row in rows if any(row)])


def _tag(one):
	style = f' style="{one.style}"' if one.style else ""
	does = f'type="copy_text"{style} text="{html.escape(one.copy_text.text)}"' if one.copy_text else f'type="callback_data"{style} data="{html.escape(one.callback_data)}"'
	return f"<tg-button {does}>{html.escape(one.text)}</tg-button>"


def rich_html(text, markup=None):
	"""Una pantalla en el HTML de los mensajes ricos: el texto y, debajo, sus
	botones. Ninguno va en mitad del texto o en una tabla: Telegram deja, pero
	son tan pequeños y van tan juntos que se pulsa el de al lado"""
	return rich_text.to_rich(text) + "".join(f"<tg-button-row>{''.join(map(_tag, row))}</tg-button-row>" for row in (markup.keyboard if markup else []))


# ---------------------------------------------------------------------------
# HABLAR CON TELEGRAM
# ---------------------------------------------------------------------------

def _patiently(call):
	"""Lo repite si Telegram pide esperar o si no se ha llegado a él. Con
	cualquier otro fallo no: puede que el mensaje ya se haya mandado"""
	for attempt in range(1, ATTEMPTS + 1):
		try:
			return call()
		except ApiTelegramException as e:
			if e.error_code != 429 or attempt == ATTEMPTS:
				raise
			time.sleep(((e.result_json or {}).get("parameters") or {}).get("retry_after", 2))
		except (ConnectTimeout, NoConnection) as e:
			if attempt == ATTEMPTS or not (isinstance(e, ConnectTimeout) or "NewConnectionError" in repr(e) or "NameResolutionError" in repr(e)):
				raise
			time.sleep(attempt)


def _rich_or_plain(rich, plain):
	"""El mensaje rico o, si Telegram no lo admite, el mismo con los botones debajo"""
	try:
		return _patiently(rich)
	except ApiTelegramException as e:
		reason = str(e).lower()
		if e.error_code != 400 or any(known in reason for known in ("not modified", "not found", "can't be edited")):
			raise
		warning(f"Telegram no admite un mensaje rico, va como uno normal: {e}")
		return _patiently(plain)


def _plain(text):
	plain = rich_text.to_plain(text)
	return plain if len(plain) <= MAX_LENGTH else html.escape(rich_text.without_tags(plain)[:MAX_LENGTH // 2]) + "…"


# Cuántas veces ha cambiado lo que enseña cada mensaje. Lo que tarda (esperar a
# que un equipo encienda) solo se pinta si nadie lo ha llevado a otra pantalla
_stamps = OrderedDict()
_lock = threading.Lock()


def _stamp(chat_id, message_id):
	with _lock:
		_stamps[chat_id, message_id] = _stamps.pop((chat_id, message_id), 0) + 1
		while len(_stamps) > 500:
			_stamps.popitem(last=False)
		return _stamps[chat_id, message_id]


class Screen:
	"""Un mensaje del bot, y lo que enseñaba al pintarlo"""

	def __init__(self, chat_id, message_id):
		self.chat_id, self.message_id = chat_id, message_id
		self._was = _stamp(chat_id, message_id)

	def is_current(self):
		with _lock:
			return _stamps.get((self.chat_id, self.message_id)) == self._was

	def update(self, text, markup=None):
		"""Lo cambia si sigue enseñando lo mismo. Devuelve si lo ha hecho"""
		if not self.is_current() or not _edit(self.chat_id, self.message_id, text, markup):
			return False
		self._was = _stamp(self.chat_id, self.message_id)
		return True


def send(chat_id, text, markup=None, thread_id=None):
	"""Manda un mensaje. Devuelve su Screen, o None si no se ha podido"""
	where = {"message_thread_id": thread_id} if thread_id else {}

	def plain():
		return bot.send_message(chat_id, _plain(text), parse_mode="HTML", reply_markup=markup, link_preview_options=LinkPreviewOptions(is_disabled=True), **where)

	try:
		if markup or rich_text.has_blocks(text):
			sent = _rich_or_plain(lambda: bot.send_rich_message(chat_id, InputRichMessage(html=rich_html(text, markup)), **where), plain)
		else:
			sent = _patiently(plain)
		return Screen(chat_id, sent.message_id)
	except Exception as e:
		error(f"No se ha podido mandar un mensaje a {chat_id}: {e}")
		return None


def _edit(chat_id, message_id, text, markup):
	def plain():
		return bot.edit_message_text(_plain(text), chat_id, message_id, parse_mode="HTML", reply_markup=markup, link_preview_options=LinkPreviewOptions(is_disabled=True))

	try:
		_rich_or_plain(lambda: bot.edit_message_text(chat_id=chat_id, message_id=message_id, rich_message=InputRichMessage(html=rich_html(text, markup))), plain)
		return True
	except Exception as e:
		if "not modified" in str(e).lower():
			return True
		warning(f"No se ha podido cambiar el mensaje {message_id}: {e}")
		return False


def show(chat_id, text, markup=None, thread_id=None, message_id=None):
	"""Pinta una pantalla en ese mensaje, o en uno nuevo si no hay o ya no se puede cambiar"""
	if message_id and _edit(chat_id, message_id, text, markup):
		return Screen(chat_id, message_id)
	return send(chat_id, text, markup, thread_id)


def delete(chat_id, message_id):
	"""Lo borra. Devuelve si ya no está: uno de hace más de 48 horas no se puede"""
	_stamp(chat_id, message_id)
	try:
		bot.delete_message(chat_id, message_id)
		return True
	except Exception as e:
		debug(f"No se ha podido borrar el mensaje {message_id}: {re.sub(r'\s+', ' ', str(e))}")
		return False


def notice(chat_id, text, thread_id=None, seconds=config.NOTICE_SECONDS):
	"""Un mensaje que se borra solo"""
	screen = send(chat_id, text, thread_id=thread_id)
	if screen:
		timer = threading.Timer(seconds, delete, (chat_id, screen.message_id))
		timer.daemon = True
		timer.start()


def answer(call, text=None):
	"""Le quita el reloj al botón pulsado. Con texto, sale en una ventana"""
	try:
		bot.answer_callback_query(call.id, text, show_alert=bool(text))
	except Exception as e:
		debug(f"No se ha podido contestar a un botón: {e}")
