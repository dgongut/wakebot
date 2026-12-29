"""Las pantallas del bot que salen en el README, para readme_images.sh.

Salen del código del bot, así que una imagen dice lo que dice el bot. Lo
inventado son los equipos. Cada pantalla va, en los dos idiomas, a un fichero que
carga page.html, en el mismo HTML que se le manda a Telegram.
"""

import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "src"))
os.environ.update({"TELEGRAM_TOKEN": "1:fake", "TELEGRAM_ADMIN": "1", "TELEMETRY": "false"})

import chat
import power
import screens
import settings
from i18n import get_text

KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEjemploDeClavePublicaQueNoEsDeNadie0123456 wakebot"
WORDS = {
	"es": {"server": "Servidor", "tower": "PC del salón", "nas": "NAS", "tv": "Raspberry", "workshop": "PC del taller"},
	"en": {"server": "Server", "tower": "Living room PC", "nas": "NAS", "tv": "Raspberry", "workshop": "Workshop PC"},
}


def fleet(words):
	def device(name, number, ip, **more):
		mac = f"d8:5e:d3:4a:10:{number:02x}"
		return {"name": words[name], "mac": mac, "key": mac, "ip": ip, **more}
	return [
		device("nas", 0x11, "192.168.1.10", ssh="root@192.168.1.10", shutdown="poweroff", reboot="reboot"),
		device("server", 0x2C, "192.168.1.20", ssh="ana@192.168.1.20", shutdown="sudo -n poweroff", reboot="sudo -n reboot"),
		device("tower", 0x37, "192.168.1.35"),
		device("tv", 0x4B, "192.168.1.40"),
		device("workshop", 0x5E, "192.168.20.15"),
	]


def shown(language):
	settings.put("language", language)
	devices = fleet(WORDS[language])
	nas, server, tower, tv, workshop = devices
	online = {nas["key"]: True, server["key"]: True, tv["key"]: True}
	relayed = {**workshop, "via": nas["mac"]}
	found = [("192.168.1.1", "9c:05:d6:00:a1:01"), ("192.168.1.52", "a4:bb:6d:91:0e:33"), ("192.168.1.60", "00:11:32:c4:7f:08"), ("192.168.1.71", "b8:27:eb:5d:22:90")]
	return {
		"panel": screens.panel(devices, online),
		"wake": screens.pick("wake", devices, {device["key"]: bool(online.get(device["key"])) for device in devices}),
		"woken": screens.woken(server, 41),
		"device": screens.device(server, devices, True),
		"off": screens.power_result(server, "shutdown_done", 23),
		"confirm": screens.confirm_power(server, "shutdown"),
		"denied": screens.ssh_failed(server, power.Result(False, "denied", "ana@192.168.1.20: Permission denied (publickey).")),
		"add": screens.add_start(),
		"scan": screens.scan_results(found, {"192.168.1.1": "router", "192.168.1.52": "portatil" if language == "es" else "laptop", "192.168.1.60": "synology"}),
		"name": screens.add_name("192.168.1.60", "00:11:32:c4:7f:08", "synology"),
		"added": screens.device({"name": "synology", "mac": "00:11:32:c4:7f:08", "key": "x", "ip": "192.168.1.60"}, [], True, get_text("added", "synology") + "\n"),
		"ssh": screens.ssh(server, KEY),
		"works": screens.device(server, devices, True, get_text("ssh_works", server["name"]) + "\n"),
		"route": screens.route(relayed, devices, False),
		"relay": screens.waking(relayed, nas),
		"not_woken": screens.not_woken(workshop, 180, False),
	}


data = {language: {name: chat.rich_html(*screen) for name, screen in shown(language).items()} for language in WORDS}
with open(sys.argv[1], "w", encoding="utf-8") as output:
	output.write(f"window.DATA = {json.dumps(data, ensure_ascii=False)};\n")
