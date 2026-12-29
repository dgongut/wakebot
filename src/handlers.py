"""Lo que hace el bot con cada comando, cada botón y cada respuesta."""

import html
import re
import subprocess
import threading
import time
import traceback
from dataclasses import dataclass, field

import telebot

import chat
import config
import i18n
import network
import power
import screens
import settings
import stats
from device_store import DeviceStore, Unreadable, normalize_mac, relay_of
from i18n import get_text
from logger import debug, error, warning

MAX_COMMAND_LENGTH = 200
REBOOT_SECONDS = 300
_COMMAND = re.compile(r"/([A-Za-z0-9_]+)(?:@(\w+))?(?:\s+(.*))?", re.DOTALL)

store = DeviceStore(config.DEVICES_PATH)


@dataclass
class Context:
	"""Quién habla, desde dónde, y el mensaje del bot sobre el que se pinta"""
	chat_id: int
	user_id: int
	thread_id: int = None
	message_id: int = None

	def show(self, screen):
		shown = chat.show(self.chat_id, *screen, thread_id=self.thread_id, message_id=self.message_id)
		self.message_id = shown.message_id if shown else None
		return shown


@dataclass
class Question:
	"""Algo que el bot ha preguntado y se contesta escribiendo"""
	kind: str
	message_id: int
	data: dict = field(default_factory=dict)
	asked_at: float = field(default_factory=time.monotonic)


_questions = {}
_told = set()  # A quién se le ha dicho ya que el bot no es suyo


def _ask(ctx, kind, screen, **data):
	shown = ctx.show(screen)
	if shown:
		_questions[ctx.chat_id, ctx.user_id] = Question(kind, shown.message_id, data)


def _question(ctx, *kinds):
	"""La pregunta pendiente, si es de esas y no ha caducado"""
	question = _questions.get((ctx.chat_id, ctx.user_id))
	if question and time.monotonic() - question.asked_at > config.QUESTION_SECONDS:
		_questions.pop((ctx.chat_id, ctx.user_id), None)
		return None
	return question if question and (not kinds or question.kind in kinds) else None


def _in_background(work, *arguments):
	def run():
		try:
			work(*arguments)
		except Exception:
			error(traceback.format_exc())
	threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------------------
# PANEL Y FICHA
# ---------------------------------------------------------------------------

def show_panel(ctx, notice=""):
	devices = store.all()
	ctx.show(screens.panel(devices, network.statuses(devices), notice))


def show_device(ctx, device, notice=""):
	ctx.show(screens.device(device, store.all(), network.is_online(device["ip"]), notice))


def with_device(action):
	"""Para lo que necesita un dispositivo: lo busca por la clave del botón"""
	def run(ctx, key="", *arguments):
		device = store.get(key)
		if device is None:
			return show_panel(ctx, get_text("not_found") + "\n")
		return action(ctx, device, *arguments)
	return run


def pick(ctx, action):
	devices = store.all()
	if not devices:
		return show_panel(ctx)
	online = network.statuses(devices) if action in ("wake", "shutdown", "reboot") else {}
	return ctx.show(screens.pick(action, devices, online))


def close(ctx):
	if ctx.message_id and not chat.delete(ctx.chat_id, ctx.message_id):
		chat.show(ctx.chat_id, "❌", message_id=ctx.message_id)


# ---------------------------------------------------------------------------
# DESPERTAR
# ---------------------------------------------------------------------------

def wake(ctx, device):
	relay = relay_of(device, store.all())
	shown = ctx.show(screens.waking(device, relay))
	if shown:
		_in_background(_wake, shown, device, relay)


def _wake(shown, device, relay):
	start = time.monotonic()
	debug(f"Despertando a {device['name']} [{device['mac']}] [{device['ip']}]")
	was_on = False
	if relay:
		was_on = network.is_online(device["ip"])
		result = power.run(relay["ssh"], network.relay_command(device["mac"], device["ip"], device.get("broadcast")))
		if not result.ok:
			stats.count("wake_relay_failed")
			shown.update(*screens.wake_failed(device, result.detail or result.code, relay))
			return
	else:
		try:
			debug(f"Señal enviada a {', '.join(network.wake(device['mac'], device['ip'], device.get('broadcast')))}")
		except (OSError, ValueError) as e:
			stats.count("wake_failed")
			error(f"No se ha podido despertar a {device['name']}: {e}")
			shown.update(*screens.wake_failed(device, str(e)))
			return
		# Nadie enciende en el segundo que tarda esto
		was_on = network.is_online(device["ip"])
	if was_on:
		stats.count("wake_already_on")
		shown.update(*screens.woken(device, None))
		return
	if network.wait_until(device["ip"], True, config.WAKE_SECONDS) is not None:
		stats.count("wake_answered")
		shown.update(*screens.woken(device, time.monotonic() - start))
	else:
		stats.count("wake_no_answer")
		shown.update(*screens.not_woken(device, time.monotonic() - start, network.is_local(device["ip"])))


def _show_route(ctx, device):
	ctx.show(screens.route(device, store.all(), network.is_local(device["ip"])))


def route_auto(ctx, device):
	_show_route(ctx, store.update(device["key"], broadcast=None, via=None))


def route_via(ctx, device, relay=""):
	if any(other["mac"] == relay and other.get("ssh") for other in store.all()):
		device = store.update(device["key"], broadcast=None, via=relay)
	_show_route(ctx, device)


def route_broadcast(ctx, device, problem=""):
	_ask(ctx, "broadcast", screens.ask(get_text("ask_broadcast", html.escape(device["name"]), network.guessed_broadcast(device["ip"])), f"route|{device['key']}", problem), key=device["key"])


# ---------------------------------------------------------------------------
# APAGAR Y REINICIAR
# ---------------------------------------------------------------------------

def confirm_power(action):
	def ask(ctx, device):
		if not device.get("ssh"):
			return show_ssh(ctx, device)
		return ctx.show(screens.confirm_power(device, action))
	return ask


def run_power(action):
	def start(ctx, device):
		if not device.get("ssh"):
			return show_ssh(ctx, device)
		shown = ctx.show(screens.power_going(device, action))
		if shown:
			_in_background(_power, shown, device, action)
	return start


def _power(shown, device, action):
	# Uno que no responde al ping no se puede seguir: se le manda, y ya está
	followed = network.is_online(device["ip"])
	start = time.monotonic()
	result = power.power(device, reboot=action == "reboot")
	debug(f"{action} de {device['name']}: {result.code} {result.detail}")
	stats.count(f"{action}_{result.code}")
	if not result.ok:
		shown.update(*screens.ssh_failed(device, result))
		return
	shown.update(*screens.power_result(device, f"{action}_sent"))
	if not followed:
		return
	if network.wait_until(device["ip"], False, config.SHUTDOWN_SECONDS, pause=1) is None:
		# Un reinicio que no se ha visto pudo ser muy rápido: ahí no se dice nada
		if action == "shutdown":
			shown.update(*screens.power_result(device, "shutdown_late", time.monotonic() - start))
		return
	if action == "reboot" and network.wait_until(device["ip"], True, REBOOT_SECONDS) is None:
		shown.update(*screens.power_result(device, "reboot_late", time.monotonic() - start))
		return
	shown.update(*screens.power_result(device, f"{action}_done", time.monotonic() - start))


# ---------------------------------------------------------------------------
# SSH
# ---------------------------------------------------------------------------

def _public_key(ctx, back):
	try:
		return power.public_key()
	except (OSError, subprocess.SubprocessError) as e:
		error(f"No se puede crear la clave SSH: {e}")
		ctx.show((get_text("ssh_no_key", config.SSH_PATH, html.escape(str(e))), chat.keyboard(chat.button(get_text("button_back"), back))))
		return None


def show_ssh(ctx, device):
	if not device.get("ssh"):
		return ask_ssh(ctx, device)
	key = _public_key(ctx, f"dev|{device['key']}")
	return ctx.show(screens.ssh(device, key)) if key else None


def ask_ssh(ctx, device, problem=""):
	_ask(ctx, "ssh", screens.ask(get_text("ssh_ask", html.escape(device["name"]), device["ip"]), f"dev|{device['key']}", problem), key=device["key"])


def ssh_system(ctx, device, system=""):
	question = _question(ctx, "ssh_system")
	if not question or question.data["key"] != device["key"]:
		return ask_ssh(ctx, device)
	if system in power.SYSTEMS:
		return _save_ssh(ctx, device, question.data["target"], *power.commands_for(system, question.data["target"]))
	return _ask_command(ctx, device, "shutdown", target=question.data["target"])


def _ask_command(ctx, device, action, problem="", **data):
	_ask(ctx, f"{action}_command", screens.ask(get_text(f"ask_{action}_command", html.escape(device["name"])), f"dev|{device['key']}", problem), key=device["key"], **data)


def _save_ssh(ctx, device, target, shutdown, reboot):
	power.forget_host(target)
	stats.count("ssh_set")
	show_ssh(ctx, store.update(device["key"], ssh=target, shutdown=shutdown, reboot=reboot))


def test_ssh(ctx, device):
	if not device.get("ssh"):
		return ask_ssh(ctx, device)
	shown = ctx.show((get_text("ssh_testing", html.escape(device["name"])), None))
	if shown:
		_in_background(_test_ssh, shown, device)
	return None


def _test_ssh(shown, device):
	result = power.check(device)
	stats.count(f"ssh_test_{result.code}")
	shown.update(*(screens.device(device, store.all(), True, get_text("ssh_works", html.escape(device["name"])) + "\n") if result.ok else screens.ssh_failed(device, result)))


def remove_ssh(ctx, device):
	if device.get("ssh"):
		power.forget_host(device["ssh"])
	show_device(ctx, store.update(device["key"], ssh=None, shutdown=None, reboot=None))


# ---------------------------------------------------------------------------
# AÑADIR
# ---------------------------------------------------------------------------

def add(ctx, problem=""):
	_ask(ctx, "add_ip", screens.add_start(problem))


def scan(ctx):
	shown = ctx.show((get_text("scanning"), None))
	have = {device["mac"] for device in store.all()}
	found = [(ip, mac) for ip, mac in network.scan() if mac not in have]
	names = network.hostnames([ip for ip, _mac in found[:screens.MAX_SCAN_SHOWN]])
	if shown and shown.is_current():  # Si no, se ha cerrado o ya se está en otra cosa
		_ask(ctx, "add_ip", screens.scan_results(found, names))


def add_ip(ctx, ip):
	"""Con la IP se busca lo demás, y se pregunta solo lo que no se sabe"""
	ctx.show((get_text("looking_mac", ip), None))
	mac = network.mac_of(ip)
	if not mac:
		return _ask(ctx, "add_mac", screens.ask(get_text("add_mac"), "panel"), ip=ip)
	stats.count("add_mac_found")
	return _add_mac(ctx, ip, mac)


def _add_mac(ctx, ip, mac):
	known = store.get(mac)
	if known:
		return show_device(ctx, known, get_text("add_exists", html.escape(known["name"])) + "\n")
	name = network.hostnames([ip]).get(ip)
	if name and (store.find(name) or not _good_name(name)):
		name = None
	return _ask(ctx, "add_name", screens.add_name(ip, mac, name), ip=ip, mac=mac, suggested=name)


def add_other_mac(ctx):
	question = _question(ctx, "add_name")
	if not question:
		return add(ctx)
	ip = question.data["ip"]
	return _ask(ctx, "add_mac", screens.ask(get_text("add_mac_other", ip), "panel"), ip=ip)


def add_named(ctx):
	question = _question(ctx, "add_name")
	if not question or not question.data["suggested"]:
		return add(ctx)
	return _save_new(ctx, question.data["suggested"], question.data)


def _save_new(ctx, name, data):
	_questions.pop((ctx.chat_id, ctx.user_id), None)
	device = store.add(name, data["mac"], data["ip"])
	stats.count("add_done")
	show_device(ctx, device, get_text("added", html.escape(name)) + "\n")


# ---------------------------------------------------------------------------
# EDITAR Y ELIMINAR
# ---------------------------------------------------------------------------

def _asks(field_name):
	def ask(ctx, device, problem=""):
		_ask(ctx, field_name, screens.ask(get_text(f"ask_{field_name}", html.escape(device["name"]), html.escape(device[field_name]).upper()), f"edit|{device['key']}", problem), key=device["key"])
	return ask


def remove(ctx, device):
	store.remove(device["key"])
	if device.get("ssh"):
		power.forget_host(device["ssh"])
	show_panel(ctx, get_text("removed", html.escape(device["name"])) + "\n")


# ---------------------------------------------------------------------------
# LO QUE SE ESCRIBE
# ---------------------------------------------------------------------------

def _good_name(name):
	return 0 < len(name) <= config.MAX_NAME_LENGTH and "\n" not in name


def answer_question(ctx, question, text):
	"""Lo que se ha contestado: si no vale, se dice y se vuelve a preguntar"""
	kind, data = question.kind, question.data
	if kind == "add_ip":
		ip = network.valid_ip(text)
		return add_ip(ctx, ip) if ip else add(ctx, get_text("bad_ip"))
	if kind == "add_mac":
		mac = normalize_mac(text)
		return _add_mac(ctx, data["ip"], mac) if mac else _ask(ctx, kind, screens.ask(get_text("add_mac_other", data["ip"]), "panel", get_text("bad_mac")), **data)
	if kind == "add_name":
		if _good_name(text) and not store.find(text):
			return _save_new(ctx, text, data)
		return _ask(ctx, kind, screens.add_name(data["ip"], data["mac"], data["suggested"], get_text("bad_name", config.MAX_NAME_LENGTH)), **data)

	device = store.get(data["key"])
	if device is None:
		_questions.pop((ctx.chat_id, ctx.user_id), None)
		return show_panel(ctx, get_text("not_found") + "\n")
	return _ANSWERS[kind](ctx, device, text, data)


def _done(ctx, device, **fields):
	_questions.pop((ctx.chat_id, ctx.user_id), None)
	show_device(ctx, store.update(device["key"], **fields))


def _new_name(ctx, device, text, _data):
	other = store.find(text)
	if not _good_name(text) or (other and other["key"] != device["key"]):
		return ASK_NAME(ctx, device, get_text("bad_name", config.MAX_NAME_LENGTH))
	return _done(ctx, device, name=text)


def _new_ip(ctx, device, text, _data):
	ip = network.valid_ip(text)
	if not ip:
		return ASK_IP(ctx, device, get_text("bad_ip"))
	return _done(ctx, device, ip=ip, ssh=power.moved(device["ssh"], device["ip"], ip) if device.get("ssh") else None)


def _new_mac(ctx, device, text, _data):
	mac = normalize_mac(text)
	if not mac:
		return ASK_MAC(ctx, device, get_text("bad_mac"))
	other = store.get(mac)
	if other and mac != device["mac"]:
		return ASK_MAC(ctx, device, get_text("taken_mac", html.escape(other["name"])))
	return _done(ctx, device, mac=mac)


def _new_broadcast(ctx, device, text, _data):
	ip = network.valid_ip(text)
	if not ip:
		return route_broadcast(ctx, device, get_text("bad_ip"))
	_questions.pop((ctx.chat_id, ctx.user_id), None)
	return _show_route(ctx, store.update(device["key"], broadcast=ip, via=None))


def _new_ssh(ctx, device, text, _data):
	target = power.parse_target(text, device["ip"])
	if not target:
		return ask_ssh(ctx, device, get_text("bad_ssh"))
	return _ask(ctx, "ssh_system", screens.ssh_system(device), key=device["key"], target=target)


def _new_command(action):
	def answered(ctx, device, text, data):
		rest = {name: value for name, value in data.items() if name != "key"}
		if not 0 < len(text) <= MAX_COMMAND_LENGTH or "\n" in text:
			return _ask_command(ctx, device, action, get_text("bad_command", MAX_COMMAND_LENGTH), **rest)
		if action == "shutdown":
			return _ask_command(ctx, device, "reboot", shutdown=text, **rest)
		_questions.pop((ctx.chat_id, ctx.user_id), None)
		return _save_ssh(ctx, device, data["target"], data["shutdown"], text)
	return answered


ASK_NAME, ASK_IP, ASK_MAC = _asks("name"), _asks("ip"), _asks("mac")
_ANSWERS = {
	"name": _new_name, "ip": _new_ip, "mac": _new_mac, "broadcast": _new_broadcast, "ssh": _new_ssh,
	# Aquí se elige con un botón: lo que se escriba solo repite la pregunta
	"ssh_system": lambda ctx, device, _text, data: _ask(ctx, "ssh_system", screens.ssh_system(device), **data),
	"shutdown_command": _new_command("shutdown"), "reboot_command": _new_command("reboot"),
}


# ---------------------------------------------------------------------------
# AJUSTES
# ---------------------------------------------------------------------------

def language(ctx, code=""):
	if code in i18n.LANGUAGES:
		settings.put("language", code)
		set_commands()
	ctx.show(screens.language())


def show_key(ctx):
	key = _public_key(ctx, "settings")
	if key:
		ctx.show(screens.key(key))


def telemetry(ctx, state=""):
	if state in ("on", "off") and not stats.forced_off():
		stats.switch(state == "on")
	ctx.show(screens.telemetry())


# ---------------------------------------------------------------------------
# QUÉ HACE CADA COSA
# ---------------------------------------------------------------------------

BUTTONS = {
	"panel": show_panel,
	"close": close,
	"dev": with_device(show_device),
	"edit": with_device(lambda ctx, device: ctx.show(screens.edit(device))),
	"rename": with_device(lambda ctx, device: ASK_NAME(ctx, device)),
	"editIp": with_device(lambda ctx, device: ASK_IP(ctx, device)),
	"editMac": with_device(lambda ctx, device: ASK_MAC(ctx, device)),
	"remove": with_device(lambda ctx, device: ctx.show(screens.confirm_remove(device))),
	"removeOk": with_device(remove),
	"wake": with_device(wake),
	"route": with_device(_show_route),
	"routeAuto": with_device(route_auto),
	"routeVia": with_device(route_via),
	"routeCast": with_device(lambda ctx, device: route_broadcast(ctx, device)),
	"shutdown": with_device(confirm_power("shutdown")),
	"shutdownOk": with_device(run_power("shutdown")),
	"reboot": with_device(confirm_power("reboot")),
	"rebootOk": with_device(run_power("reboot")),
	"ssh": with_device(show_ssh),
	"sshChange": with_device(lambda ctx, device: ask_ssh(ctx, device)),
	"sshSystem": with_device(ssh_system),
	"sshTest": with_device(test_ssh),
	"sshRemove": with_device(remove_ssh),
	"add": lambda ctx: add(ctx),
	"scan": scan,
	"found": lambda ctx, ip="": add_ip(ctx, ip) if network.valid_ip(ip) else add(ctx),
	"addMac": add_other_mac,
	"addNamed": add_named,
	"settings": lambda ctx: ctx.show(screens.settings()),
	"language": language,
	"key": show_key,
	"telemetry": telemetry,
	"telemetryShow": lambda ctx: ctx.show(screens.telemetry_preview()),
	# Los de los mensajes de la 1.x que sigan en el chat
	"cerrar": close,
	"cancelAdd": close,
	"cancelRename": close,
}
# Los que siguen con la pregunta que hay en su mensaje. Los demás la dejan
_KEEP_QUESTION = {"scan", "found", "addMac", "addNamed", "sshSystem"}


def _on_named(action):
	"""Un comando que vale solo, y elige con botones, o con el nombre detrás"""
	def run(ctx, name):
		if not name:
			return pick(ctx, action)
		device = store.find(name)
		if device is None:
			return show_panel(ctx, get_text("not_found_named", html.escape(name)) + "\n")
		return BUTTONS[action](ctx, device["key"])
	return run


def _notice(key, *arguments):
	return lambda ctx, _argument: chat.notice(ctx.chat_id, get_text(key, *arguments), ctx.thread_id)


COMMANDS = {
	"start": lambda ctx, _argument: show_panel(ctx),
	"list": lambda ctx, _argument: show_panel(ctx),
	"add": lambda ctx, _argument: add(ctx),
	"settings": lambda ctx, _argument: ctx.show(screens.settings()),
	**{action: _on_named(action) for action in ("wake", "shutdown", "reboot", "ssh", "remove", "rename")},
	"version": _notice("version", config.VERSION),
	"donate": _notice("donate"),
}
# Los que salen en el menú de Telegram. Los demás también funcionan
MENU = ("start", "wake", "shutdown", "reboot", "add", "settings", "version", "donate")


def set_commands():
	try:
		chat.bot.set_my_commands([telebot.types.BotCommand(command, get_text(f"menu_{command}")) for command in MENU])
	except Exception as e:
		warning(f"No se ha podido poner el menú de comandos: {e}")


# ---------------------------------------------------------------------------
# LO QUE LLEGA DE TELEGRAM
# ---------------------------------------------------------------------------

def home():
	"""Dónde habla el bot por su cuenta: el grupo si lo hay, o el primer administrador"""
	if not config.TELEGRAM_GROUP:
		return config.ADMINS[0], None
	return config.TELEGRAM_GROUP, int(config.TELEGRAM_THREAD) if int(config.TELEGRAM_THREAD) > 1 else None


def is_admin(user):
	return str(user.id) in config.ADMINS


def _topic(message):
	"""El tema de un grupo. Una respuesta en un grupo sin temas también trae message_thread_id"""
	return message.message_thread_id if message.is_topic_message else None


def _is_for_us(message):
	"""En privado siempre; en el grupo, en su tema o contestando al bot. En
	cualquier otro sitio no se enseñan los dispositivos"""
	if message.chat.type == "private":
		return True
	if str(message.chat.id) != config.TELEGRAM_GROUP:
		return False
	answered = message.reply_to_message
	return (_topic(message) or 1) == int(config.TELEGRAM_THREAD) or bool(answered and answered.from_user and answered.from_user.id == chat.bot.user.id)


def _safely(ctx, work, *arguments):
	try:
		work(ctx, *arguments)
	except Unreadable as e:
		error(f"No se puede leer {config.DEVICES_PATH}: {e}")
		ctx.show((get_text("data_unreadable", config.DEVICES_PATH, html.escape(str(e))), None))
	except Exception:
		error(traceback.format_exc())
		ctx.show((get_text("failed"), chat.keyboard(chat.button(get_text("button_open_panel"), "panel"))))


def on_message(message):
	text = (message.text or "").strip()
	command = _COMMAND.fullmatch(text)
	name = command.group(1).lower() if command else None
	ctx = Context(message.chat.id, message.from_user.id, _topic(message))
	question = None if command else _question(ctx)
	if name not in COMMANDS and not question:
		return
	if command and command.group(2) and command.group(2).lower() != (chat.bot.user.username or "").lower():
		return  # Es para otro bot del grupo
	if not _is_for_us(message):
		return
	if not is_admin(message.from_user):
		warning(f"El usuario {message.from_user.id} (@{message.from_user.username}) no es administrador y ha escrito al bot")
		if message.chat.type == "private" and message.from_user.id not in _told:
			_told.add(message.from_user.id)
			chat.send(message.chat.id, get_text("not_admin"))
		return

	if name != "start":
		chat.delete(message.chat.id, message.message_id)
	if question:
		ctx.message_id = question.message_id
		_safely(ctx, answer_question, question, text)
		return
	pending = _questions.pop((ctx.chat_id, ctx.user_id), None)
	if pending:
		chat.delete(ctx.chat_id, pending.message_id)
	stats.count(f"cmd_{name}")
	_safely(ctx, COMMANDS[name], (command.group(3) or "").strip())


def on_button(call):
	if not is_admin(call.from_user):
		warning(f"El usuario {call.from_user.id} (@{call.from_user.username}) no es administrador y ha pulsado un botón")
		chat.answer(call, get_text("not_admin_short"))
		return
	chat.answer(call)
	name, *arguments = (call.data or "").split("|")
	if name not in BUTTONS or not call.message:
		return
	message = call.message
	ctx = Context(message.chat.id, call.from_user.id, _topic(message) if isinstance(message, telebot.types.Message) else None, message.message_id)
	question = _questions.get((ctx.chat_id, ctx.user_id))
	if question and question.message_id == ctx.message_id and name not in _KEEP_QUESTION:
		_questions.pop((ctx.chat_id, ctx.user_id), None)
	stats.count(f"btn_{name}")
	_safely(ctx, BUTTONS[name], *arguments)


def register():
	chat.bot.register_message_handler(on_message, content_types=["text"], func=lambda message: message.from_user is not None)
	chat.bot.register_callback_query_handler(on_button, func=lambda call: True)
