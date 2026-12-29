"""Las pantallas del bot: qué dice cada una y qué botones lleva.

Cada función devuelve (texto, botones) y no manda nada, así que también se usan
para probarlas y para dibujar las imágenes del README. Las órdenes que mandan
los botones están en handlers.py.
"""

import html
import json

import config
import i18n
import network
import power
import stats
from chat import BLUE, GREEN, RED, button, copy_button, keyboard
from device_store import relay_of
from i18n import get_text
from rich_text import bullets, folded, numbered, table

MAX_SCAN_SHOWN = 40


def _name(device):
	return html.escape(device["name"])


def _close():
	return button(get_text("button_close"), "close")


def _back(data):
	return button(get_text("button_back"), data)


def _to_device(device):
	return button(get_text("button_device"), f"dev|{device['key']}")


def _to_panel():
	return button(get_text("button_panel"), "panel")


def _light(online):
	return "🟢" if online else "🔴"


def _lines(*parts):
	return "\n".join(part for part in parts if part)


def duration(seconds):
	minutes, rest = divmod(max(1, round(seconds)), 60)
	if not minutes:
		return get_text("seconds", rest)
	return get_text("minutes", minutes, rest) if rest else get_text("minutes_only", minutes)


# ---------------------------------------------------------------------------
# PANEL Y FICHA
# ---------------------------------------------------------------------------

def panel(devices, online, notice=""):
	if not devices:
		return _lines(notice, get_text("panel_empty")), keyboard(
			button(get_text("button_add_first"), "add", BLUE),
			[button(get_text("button_settings"), "settings"), _close()])
	return _lines(notice, get_text("panel_title"), get_text("panel_hint")), keyboard(
		*([button(f"{_light(online.get(device['key']))} {device['name']}", f"dev|{device['key']}"),
			None if online.get(device["key"]) else button(get_text("button_wake"), f"wake|{device['key']}", GREEN)] for device in devices),
		[button(get_text("button_add"), "add"), button(get_text("button_refresh"), "panel")],
		[button(get_text("button_settings"), "settings"), _close()])


def pick(action, devices, online):
	"""Elegir uno para algo. Con online, dice cuál responde"""
	text = f"pick_{action}"
	if action in ("shutdown", "reboot"):
		ready = [device for device in devices if device.get("ssh")]
		text, action, devices = (text, action, ready) if ready else ("pick_ssh_first", "ssh", devices)
	return get_text(text), keyboard(
		*(button(f"{_light(online[device['key']])} {device['name']}" if device["key"] in online else device["name"], f"{action}|{device['key']}") for device in devices),
		[_to_panel(), _close()])


def _route(device, devices):
	"""Por dónde se le despierta, cuando no es lo de siempre"""
	relay = relay_of(device, devices)
	if relay:
		return get_text("route_via", _name(relay))
	return get_text("route_broadcast", f"<code>{device['broadcast']}</code>") if device.get("broadcast") else ""


def device(shown, devices, online, notice=""):
	key = shown["key"]
	rows = [[get_text("row_state"), get_text("state_on" if online else "state_off")], ["IP", f"<code>{html.escape(shown['ip'])}</code>"], ["MAC", f"<code>{shown['mac'].upper()}</code>"]]
	if shown.get("ssh"):
		rows.append(["SSH", f"<code>{html.escape(shown['ssh'])}</code>"])
	route = _route(shown, devices)
	if route:
		rows.append([get_text("row_route"), route])
	shares = sum(1 for other in devices if other["mac"] == shown["mac"]) > 1
	return _lines(notice, f"<h3>{_light(online)} {_name(shown)}</h3>", table(rows), get_text("shared_mac") if shares else ""), keyboard(
		None if online else button(get_text("button_wake"), f"wake|{key}", GREEN),
		[button(get_text("button_shutdown"), f"shutdown|{key}", RED), button(get_text("button_reboot"), f"reboot|{key}")] if shown.get("ssh")
		else button(get_text("button_set_ssh"), f"ssh|{key}"),
		[copy_button(get_text("button_copy", "IP"), shown["ip"]), copy_button(get_text("button_copy", "MAC"), shown["mac"].upper())],
		[button(get_text("button_edit"), f"edit|{key}"), button(get_text("button_refresh"), f"dev|{key}")],
		[_to_panel(), _close()])


# ---------------------------------------------------------------------------
# EDITAR Y ELIMINAR
# ---------------------------------------------------------------------------

def edit(shown):
	key = shown["key"]
	return get_text("edit", _name(shown)), keyboard(
		[button(get_text("button_name"), f"rename|{key}"), button("IP", f"editIp|{key}"), button("MAC", f"editMac|{key}")],
		button(get_text("button_route"), f"route|{key}"),
		button(get_text("button_ssh"), f"ssh|{key}"),
		button(get_text("button_remove"), f"remove|{key}", RED),
		_back(f"dev|{key}"))


def ask(question, back, problem=""):
	"""Algo que se contesta escribiendo. Cancelar es volver a donde se estaba"""
	return (f"{problem}\n\n{question}" if problem else question), keyboard(button(get_text("button_cancel"), back))


def confirm_remove(shown):
	key = shown["key"]
	return get_text("confirm_remove", _name(shown)), keyboard(
		[button(get_text("button_remove_yes"), f"removeOk|{key}", RED), button(get_text("button_no"), f"dev|{key}")])


# ---------------------------------------------------------------------------
# AÑADIR
# ---------------------------------------------------------------------------

def add_start(problem=""):
	return (f"{problem}\n\n" if problem else "") + get_text("add_start"), keyboard(
		button(get_text("button_scan"), "scan", BLUE), button(get_text("button_cancel"), "panel"))


def scan_results(found, names):
	"""Los que hay en la red y no se tienen, como (ip, mac)"""
	again = button(get_text("button_scan_again"), "scan")
	if not found:
		return get_text("scan_none"), keyboard(again, button(get_text("button_cancel"), "panel"))
	shown = found[:MAX_SCAN_SHOWN]
	hidden = len(found) - len(shown)
	return _lines(get_text("scan_found"), get_text("scan_hidden", hidden) if hidden else ""), keyboard(
		# De los que no tienen nombre, la MAC ayuda a saber cuál es
		*(button(f"{names[ip]} · {ip}" if ip in names else f"{ip} · {mac.upper()}", f"found|{ip}") for ip, mac in shown),
		[again, button(get_text("button_cancel"), "panel")])


def add_name(ip, mac, suggested=None, problem=""):
	return (f"{problem}\n\n" if problem else "") + _lines(
		get_text("add_name"), table([["IP", f"<code>{ip}</code>"], ["MAC", f"<code>{mac.upper()}</code>"]]), get_text("add_name_hint")), keyboard(
		button(get_text("button_named", suggested), "addNamed", GREEN) if suggested else None,
		[button(get_text("button_other_mac"), "addMac"), button(get_text("button_cancel"), "panel")])


# ---------------------------------------------------------------------------
# DESPERTAR
# ---------------------------------------------------------------------------

def waking(shown, relay=None):
	text = get_text("waking_via", _name(shown), _name(relay)) if relay else get_text("waking", _name(shown))
	return text, keyboard(_to_panel())


def woken(shown, seconds):
	return get_text("woken", _name(shown), duration(seconds)) if seconds is not None else get_text("already_on", _name(shown)), keyboard([_to_device(shown), _to_panel()])


def wake_failed(shown, reason, relay=None):
	reason = html.escape(reason)
	text = get_text("wake_relay_failed", _name(shown), _name(relay), reason) if relay else get_text("wake_failed", _name(shown), reason)
	return text, keyboard(button(get_text("button_retry"), f"wake|{shown['key']}"), button(get_text("button_route"), f"route|{shown['key']}"), _to_panel())


def not_woken(shown, seconds, local):
	checks = [] if local or shown.get("via") else ["not_woken_network"]
	checks += ["not_woken_bios", "not_woken_cable", "not_woken_ping"]
	return _lines(get_text("not_woken", _name(shown), duration(seconds)), folded(get_text("not_woken_title"), bullets(map(get_text, checks)))), keyboard(
		button(get_text("button_retry"), f"wake|{shown['key']}", GREEN),
		None if local else button(get_text("button_route"), f"route|{shown['key']}"),
		[_to_device(shown), _to_panel()])


def route(shown, devices, local):
	key = shown["key"]
	chosen = "via" if relay_of(shown, devices) else "broadcast" if shown.get("broadcast") else "auto"
	relays = [other for other in devices if other.get("ssh") and other["mac"] != shown["mac"]]
	broadcast = get_text("button_route_broadcast") + (f": {shown['broadcast']}" if chosen == "broadcast" else "")
	helped = numbered([get_text("route_help_auto", network.guessed_broadcast(shown["ip"])), get_text("route_help_broadcast"), get_text("route_help_via")])
	return _lines(get_text("route", _name(shown)), get_text("route_local" if local else "route_remote"), "",
			folded(get_text("route_help_title"), helped), "" if relays else get_text("route_no_relay")), keyboard(
		button(get_text("button_route_auto"), f"routeAuto|{key}", GREEN if chosen == "auto" else None),
		button(broadcast, f"routeCast|{key}", GREEN if chosen == "broadcast" else None),
		*(button(get_text("button_route_via", relay["name"]), f"routeVia|{key}|{relay['mac']}", GREEN if shown.get("via") == relay["mac"] else None) for relay in relays),
		_back(f"dev|{key}"))


# ---------------------------------------------------------------------------
# APAGAR Y REINICIAR
# ---------------------------------------------------------------------------

def confirm_power(shown, action):
	key = shown["key"]
	return get_text(f"confirm_{action}", _name(shown)), keyboard(
		[button(get_text(f"button_{action}_yes"), f"{action}Ok|{key}", RED if action == "shutdown" else GREEN), button(get_text("button_no"), f"dev|{key}")])


def power_result(shown, text, seconds=None):
	arguments = [] if seconds is None else [duration(seconds)]
	return get_text(text, _name(shown), *arguments), keyboard([_to_device(shown), _to_panel()])


def power_going(shown, action):
	return get_text(f"{action}_going", _name(shown)), keyboard(_to_panel())


# ---------------------------------------------------------------------------
# SSH
# ---------------------------------------------------------------------------

def ssh_failed(shown, result):
	return get_text("ssh_fail", _name(shown), get_text(f"ssh_fail_{result.code}"), html.escape(result.detail)), keyboard(
		button(get_text("button_ssh_test_again"), f"sshTest|{shown['key']}"),
		[button(get_text("button_ssh_open"), f"ssh|{shown['key']}"), _to_device(shown)])


def ssh_system(shown):
	key = shown["key"]
	return get_text("ssh_system", _name(shown)), keyboard(
		[button(get_text(f"button_{system}"), f"sshSystem|{key}|{system}") for system in ("linux", "windows")],
		[button(get_text("button_macos"), f"sshSystem|{key}|macos"), button(get_text("button_custom"), f"sshSystem|{key}|custom")],
		button(get_text("button_cancel"), f"dev|{key}"))


def ssh(shown, public_key):
	"""Cómo entra, y qué hay que hacer en el equipo para que le deje"""
	key, (shutdown, reboot) = shown["key"], power.commands_of(shown)
	windows = shutdown.startswith("shutdown /")
	authorize = power.authorize_windows_command(public_key) if windows else power.authorize_command(public_key)
	sudo = power.sudoers_command(shown)
	return _lines(
		get_text("ssh_screen", _name(shown)),
		table([[get_text("row_enter"), f"<code>{html.escape(shown['ssh'])}</code>"], [get_text("row_shutdown"), f"<code>{html.escape(shutdown)}</code>"], [get_text("row_reboot"), f"<code>{html.escape(reboot)}</code>"]]),
		get_text("ssh_authorize_windows" if windows else "ssh_authorize"), f"<pre>{html.escape(authorize)}</pre>",
		get_text("ssh_sudo") + f"\n<pre>{html.escape(sudo)}</pre>" if sudo else ""), keyboard(
		copy_button(get_text("button_copy_authorize"), authorize),
		copy_button(get_text("button_copy_sudo"), sudo) if sudo else None,
		button(get_text("button_ssh_test"), f"sshTest|{key}", BLUE),
		[button(get_text("button_ssh_change"), f"sshChange|{key}"), button(get_text("button_ssh_remove"), f"sshRemove|{key}", RED)],
		_back(f"dev|{key}"))


# ---------------------------------------------------------------------------
# AJUSTES
# ---------------------------------------------------------------------------

def settings():
	return get_text("settings"), keyboard(
		button(get_text("button_language", i18n.LANGUAGES[i18n.language()]), "language"),
		button(get_text("button_key"), "key"),
		button(get_text("button_telemetry"), "telemetry"),
		[_to_panel(), _close()])


def language():
	return get_text("language"), keyboard(
		[button(name, f"language|{code}", GREEN if code == i18n.language() else None) for code, name in i18n.LANGUAGES.items()],
		_back("settings"))


def key(public_key):
	return get_text("key", html.escape(public_key)), keyboard(copy_button(get_text("button_copy_key"), public_key), _back("settings"))


def telemetry():
	forced = stats.forced_off()
	switch = None
	if not forced:
		switch = button(get_text("button_telemetry_on"), "telemetry|off", GREEN) if stats.enabled() else button(get_text("button_telemetry_off"), "telemetry|on", RED)
	return _lines(get_text("telemetry"), get_text(f"telemetry_forced_{forced}", config.DATA_PATH) if forced else ""), keyboard(
		switch, button(get_text("button_telemetry_show"), "telemetryShow"), _back("settings"))


def telemetry_preview():
	payload = json.dumps(stats.client.preview(), indent=1, ensure_ascii=False)
	return get_text("telemetry_preview", html.escape(payload)), keyboard(_back("telemetry"))


def started(volume):
	return _lines(get_text("started", config.VERSION), "" if volume else "\n" + get_text("started_no_volume", config.DATA_PATH)), keyboard(button(get_text("button_open_panel"), "panel"))
