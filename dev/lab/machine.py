"""Un equipo de mentira que se apaga y se despierta como uno de verdad.

Apagado no tiene IP ni SSH, así que no contesta a nada, y solo queda la tarjeta
de red mirando lo que pasa por el cable: arranca si ve el paquete mágico con su
MAC, venga de donde venga. poweroff y reboot (ver Dockerfile) escriben la orden
en /run/power, y solo se lo dejan a root.
"""

import os
import re
import select
import signal
import socket
import subprocess
import sys
import time

BOOT_SECONDS = int(os.environ.get("BOOT_SECONDS", "8"))
ROUTE = os.environ.get("ROUTE", "")  # «red via router», para contestar a los de la otra red
ORDERS = "/run/power"


def sh(command):
	return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.strip()


def say(text):
	print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)


def turn_on():
	sh(f"ip addr add {ADDRESS} broadcast + dev eth0; ip route replace default via {GATEWAY}")
	if ROUTE:
		sh(f"ip route replace {ROUTE}")
	sh("/usr/sbin/sshd")
	say("🟢 encendido")


def turn_off():
	# Sin despedirse, como al apagar: la sesión SSH que lo ha pedido se corta
	sh("pkill -9 sshd; ip addr flush dev eth0")
	say("🔴 apagado")


def route(frame):
	"""Cómo ha venido: a todos los de la red, o solo a esta tarjeta"""
	to = "a todos" if frame[:6] == b"\xff" * 6 else "solo a él"
	if frame[12:14] != b"\x08\x00":
		return to
	return f"{to}, de {socket.inet_ntoa(frame[26:30])} a {socket.inet_ntoa(frame[30:34])}"


def boot(reason):
	say(f"⚡️ {reason}, arrancando")
	time.sleep(BOOT_SECONDS)
	turn_on()


signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
ADDRESS = re.search(r"inet (\S+)", sh("ip -4 addr show eth0")).group(1)
GATEWAY = re.search(r"default via (\S+)", sh("ip route")).group(1)
MAC = sh("cat /sys/class/net/eth0/address")
MAGIC = b"\xff" * 6 + bytes.fromhex(MAC.replace(":", "")) * 16

sh("ssh-keygen -A; mkdir -p /run/sshd")
if not os.path.exists(ORDERS):
	os.mkfifo(ORDERS, 0o600)
orders = os.open(ORDERS, os.O_RDWR)
card = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
say(f"{socket.gethostname()} {ADDRESS} {MAC}")
turn_off()
on = os.environ.get("START", "on") == "on"
if on:
	turn_on()

while True:
	for ready in select.select([card, orders], [], [])[0]:
		if ready is card:
			frame = card.recv(2048)
			if not on and MAGIC in frame:
				boot(f"ha llegado su señal ({route(frame)})")
				on = True
		else:
			order = os.read(orders, 100).decode().strip()
			if on and order:
				time.sleep(1)  # Lo que tarda en cerrar
				turn_off()
				on = False
				if order.startswith("reboot"):
					boot("reinicio")
					on = True
	sys.stdout.flush()
