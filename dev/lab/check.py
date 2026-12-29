"""El bot entero contra la casa del laboratorio: su código, la red y el SSH de
verdad. Lo único fingido es Telegram. Lo lanza lab.sh check."""

import html
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tests"))
from support import fresh, press, write
import chat
import config
import network

SHARED = "/shared"
config.WAKE_SECONDS = 14  # Los equipos tardan 4 en arrancar
start = time.monotonic()


def device(name, number, taller=False, **more):
	return {"name": name, "mac": f"02:77:{'20' if taller else '01'}:00:00:{number}", "ip": f"10.77.{'20' if taller else '1'}.{int(number)}", **more}


NAS, SERVER, SALON = device("NAS", "10"), device("Servidor", "20"), device("PC del salón", "35")
PI, TALLER = device("Pi del taller", "10", True), device("PC del taller", "15", True)


def shown():
	return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", chat.bot.last.text))).strip()


def step(what, expected, seconds=30):
	"""Espera a que el mensaje del bot diga eso"""
	end = time.monotonic() + seconds
	while not re.search(expected, shown()):
		if time.monotonic() > end:
			sys.exit(f"❌ {what}\n   esperaba: {expected}\n   dice: {shown()}")
		time.sleep(0.2)
	print(f"✅ {time.monotonic() - start:5.1f} s  {what}: {re.search(expected, shown()).group(0)}", flush=True)


def check(what, condition):
	if not condition:
		sys.exit(f"❌ {what}\n   dice: {shown()}")
	print(f"✅ {time.monotonic() - start:5.1f} s  {what}", flush=True)


def execute(machine, user, position=0, command=None):
	"""Ejecuta en un equipo, con ese usuario, un comando de los que enseña el bot"""
	command = command or html.unescape(re.findall(r"<pre>(.*?)</pre>", chat.bot.last.text, re.DOTALL)[position])
	path = os.path.join(SHARED, f"{machine}.{user}.sh")
	with open(f"{path}.tmp", "w", encoding="utf-8") as handle:
		handle.write(command + "\n")
	os.rename(f"{path}.tmp", path)
	while os.path.exists(path):
		time.sleep(0.1)


def is_on(which):
	return network.is_online(which["ip"])


fresh([NAS, SERVER, SALON, PI, TALLER])
time.sleep(1)

write("/start")
check("el panel ve cuáles están encendidos", all(f"🟢 {d['name']}" in shown() for d in (NAS, SERVER, PI)) and all(f"🔴 {d['name']}" in shown() for d in (SALON, TALLER)))

write("/add")
press("scan")
check("la búsqueda encuentra raspberry y no los que ya tiene", "raspberry" in shown() and "10.77.1.40" in shown() and "10.77.1.10 " not in shown())
press("found|10.77.1.40")
step("averigua su MAC", r"02:77:01:00:00:40")
write("Raspberry")
step("la añade", r"Raspberry añadido")

write("/wake pc del salón")
step("despierta un equipo apagado", r"PC del salón está encendido\. Ha tardado \d+ s")
check("y responde de verdad", is_on(SALON))
write("/wake pc del salón")
step("al repetirlo", r"ya estaba encendido")

# Mientras el router recuerda la MAC de uno recién apagado, le entrega lo que va a su IP
execute("router", "root", command="ip neigh flush dev eth0 >/dev/null; ip neigh flush dev eth1 >/dev/null")
write("/wake pc del taller")
step("otra VLAN, con un router que no deja pasar la señal", r"PC del taller no responde", 40)
check("y sigue apagado", not is_on(TALLER))

press(f"ssh|{PI['mac']}")
write("root")
press(f"sshSystem|{PI['mac']}|linux")
press(f"sshTest|{PI['mac']}")
step("SSH sin autorizar la clave", r"mi clave no está autorizada")
press(f"ssh|{PI['mac']}")
execute("pi-taller", "root")
press(f"sshTest|{PI['mac']}")
step("SSH con la clave autorizada", r"He podido entrar en Pi del taller")
press(f"routeVia|{TALLER['mac']}|{PI['mac']}")
write("/wake pc del taller")
step("otra VLAN, desde otro equipo", r"PC del taller está encendido\. Ha tardado \d+ s")
check("y responde de verdad", is_on(TALLER))

press(f"ssh|{SERVER['mac']}")
write("ana")
press(f"sshSystem|{SERVER['mac']}|linux")
execute("servidor", "ana")
press(f"sshTest|{SERVER['mac']}")
step("un usuario sin permiso para apagar", r"el comando ha fallado\. sudo: a password is required")
press(f"ssh|{SERVER['mac']}")
execute("servidor", "root", 1)
press(f"sshTest|{SERVER['mac']}")
step("con el permiso que da el bot", r"He podido entrar en Servidor")

write("/shutdown servidor")
press(f"shutdownOk|{SERVER['mac']}")
step("lo apaga", r"Servidor está apagado\. Ha tardado \d+ s")
check("y deja de responder de verdad", not is_on(SERVER))
write("/wake servidor")
step("lo vuelve a despertar", r"Servidor está encendido\. Ha tardado \d+ s")
write("/reboot servidor")
press(f"rebootOk|{SERVER['mac']}")
step("lo reinicia", r"Servidor ha reiniciado\. Ha tardado \d+ s")
check("y vuelve a responder", is_on(SERVER))

print("Todo bien")
