"""Lo que comparten los tests: el bot con una carpeta de datos propia y un
Telegram de mentira que apunta lo que se le manda."""

import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
DATA = tempfile.mkdtemp(prefix="wakebot-tests-")
os.environ.update({"TELEGRAM_TOKEN": "1:fake", "TELEGRAM_ADMIN": "10,11", "TELEGRAM_GROUP": "-100", "TELEGRAM_THREAD": "1",
					"DATA_PATH": DATA, "TELEMETRY": "false", "LANGUAGE": "es", "TZ": "UTC"})

import chat
import handlers
import logger

ADMIN, STRANGER, GROUP, BOT_ID = 10, 99, -100, 1


class TestCase(unittest.TestCase):
	"""Sin el log del bot entre los resultados"""

	def setUp(self):
		quiet = mock.patch.object(logger, "_log", lambda _level, _message: None)
		quiet.start()
		self.addCleanup(quiet.stop)


class FakeTelegram:
	"""Los mensajes que hay en el chat, como los ha dejado el bot"""

	def __init__(self):
		self.messages, self.deleted, self.alerts, self.refuse_rich = {}, [], [], False
		self.user = SimpleNamespace(id=BOT_ID, username="wake_bot")
		self._next = 1000

	def _put(self, message_id, chat_id, text, markup=None, rich=False):
		self.messages[message_id] = SimpleNamespace(message_id=message_id, chat_id=chat_id, text=text, markup=markup, rich=rich)
		return self.messages[message_id]

	def _refused(self, reason):
		return chat.ApiTelegramException("x", None, {"error_code": 400, "description": reason})

	def send_message(self, chat_id, text, reply_markup=None, **_options):
		self._next += 1
		return self._put(self._next, chat_id, text, reply_markup)

	def send_rich_message(self, chat_id, rich_message, **_options):
		if self.refuse_rich:
			raise self._refused("Bad Request: can't parse rich message")
		self._next += 1
		return self._put(self._next, chat_id, rich_message.html, rich=True)

	def edit_message_text(self, text=None, chat_id=None, message_id=None, rich_message=None, reply_markup=None, **_options):
		if message_id not in self.messages:
			raise self._refused("Bad Request: message to edit not found")
		if rich_message and self.refuse_rich:
			raise self._refused("Bad Request: can't parse rich message")
		return self._put(message_id, chat_id, rich_message.html if rich_message else text, reply_markup, bool(rich_message))

	def delete_message(self, chat_id, message_id):
		self.deleted.append((chat_id, message_id))
		self.messages.pop(message_id, None)

	def answer_callback_query(self, _id, text=None, show_alert=False):
		self.alerts.append(text)

	def set_my_commands(self, commands):
		self.commands = commands

	@property
	def last(self):
		return self.messages[max(self.messages)]


def fresh(devices=()):
	"""Un bot recién arrancado con esos dispositivos. Devuelve su Telegram"""
	for name in ("devices", "settings.json"):
		if os.path.exists(os.path.join(DATA, name)):
			os.remove(os.path.join(DATA, name))
	handlers.settings._values = None
	if devices:
		with open(os.path.join(DATA, "devices"), "w", encoding="utf-8") as handle:
			json.dump(list(devices), handle)
	handlers._questions.clear()
	handlers._told.clear()
	chat.bot = FakeTelegram()
	return chat.bot


_ids = iter(range(1, 10**6))


def write(text, user=ADMIN, chat_id=None, kind="private", topic=None, reply_to=None):
	message = SimpleNamespace(
		text=text, message_id=next(_ids), message_thread_id=topic, is_topic_message=bool(topic),
		chat=SimpleNamespace(id=user if chat_id is None else chat_id, type=kind), from_user=SimpleNamespace(id=user, username="someone"),
		reply_to_message=SimpleNamespace(from_user=SimpleNamespace(id=reply_to)) if reply_to else None)
	handlers.on_message(message)
	return message


def press(data, message_id=None, user=ADMIN, chat_id=ADMIN):
	message_id = message_id or chat.bot.last.message_id
	handlers.on_button(SimpleNamespace(id="1", data=data, from_user=SimpleNamespace(id=user, username="someone"),
						message=SimpleNamespace(message_id=message_id, chat=SimpleNamespace(id=chat_id))))
