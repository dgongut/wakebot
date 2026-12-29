"""La red: despertar equipos, saber si responden y descubrirlos.

Un equipo dormido no tiene IP: la señal que lo despierta es un paquete a todos
los de su red, y no pasa de una red a otra. Por eso se manda por varios sitios:

- a la difusión de cada interfaz del host. 255.255.255.255 solo sale por la de
  la ruta por defecto, así que un host con una pata en cada VLAN no llegaba
- si el equipo está en otra red, a la difusión de esa red y a su IP: llega si
  el router deja pasar la difusión dirigida, o tiene fijada la IP a su MAC

Y si el router no deja, otro equipo de aquella red la puede mandar: relay_command.
"""

import fcntl
import ipaddress
import re
import socket
import struct
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

import wakeonlan

from device_store import normalize_mac
from logger import debug

EVERYONE = "255.255.255.255"
WAKE_PORT = 9
MAX_SCANNED = 1024  # Una red mayor se busca solo alrededor de la IP del host
_IFADDR, _NETMASK, _BROADCAST = 0x8915, 0x891B, 0x8919  # SIOCGIFADDR y compañía
# Las redes de los contenedores, donde no hay nada que despertar
_OF_DOCKER = re.compile(r"docker.*|br-[0-9a-f]{12}|veth.*")


class Interface(NamedTuple):
	name: str
	ip: str
	network: ipaddress.IPv4Network
	broadcast: str


def valid_ip(text):
	"""La IP escrita como se debe, o None. Ni la de una red ni la de nadie"""
	try:
		ip = ipaddress.IPv4Address(text.strip())
	except ValueError:
		return None
	return None if ip.is_multicast or ip.is_unspecified or ip.is_loopback or str(ip) == EVERYONE else str(ip)


def interfaces():
	"""Las del host que tienen IPv4 y a quién difundir. Dentro de un contenedor, con network_mode: host"""
	found = []
	with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
		for _index, name in socket.if_nameindex():
			if name == "lo" or _OF_DOCKER.fullmatch(name):
				continue
			request = struct.pack("256s", name.encode()[:15])
			try:
				ip, mask, broadcast = (socket.inet_ntoa(fcntl.ioctl(sock, asked, request)[20:24]) for asked in (_IFADDR, _NETMASK, _BROADCAST))
			except OSError:
				continue  # Apagada, o sin IP
			if broadcast != "0.0.0.0":  # Un túnel no tiene
				found.append(Interface(name, ip, ipaddress.IPv4Network(f"{ip}/{mask}", strict=False), broadcast))
	return found


def is_local(ip, among=None):
	"""Si está en una red del host. De lo que no sea una IP no se sabe, y se deja como si lo estuviera"""
	if not valid_ip(ip):
		return True
	return any(ipaddress.IPv4Address(ip) in interface.network for interface in (interfaces() if among is None else among))


def guessed_broadcast(ip):
	"""La difusión de una red que no se ve desde aquí: casi todas las de casa son /24"""
	return str(ipaddress.IPv4Network(f"{ip}/24", strict=False).broadcast_address) if valid_ip(ip) else EVERYONE


# ---------------------------------------------------------------------------
# DESPERTAR
# ---------------------------------------------------------------------------

def wake_targets(ip, broadcast=None, among=None):
	"""A qué direcciones se manda la señal. Con broadcast, solo a esa y a la IP"""
	if broadcast:
		return [broadcast, ip]
	among = interfaces() if among is None else among
	targets = [EVERYONE, *(interface.broadcast for interface in among)]
	if not is_local(ip, among):
		targets += [guessed_broadcast(ip), ip]
	return list(dict.fromkeys(targets))


def wake(mac, ip, broadcast=None):
	"""Manda la señal. Devuelve a dónde ha salido; OSError si no ha salido a ninguna parte"""
	sent, failure = [], None
	for target in wake_targets(ip, broadcast):
		try:
			wakeonlan.wake(mac, host=target, port=WAKE_PORT)
			sent.append(target)
		except OSError as e:
			failure = e
			debug(f"La señal no ha salido a {target}: {e}")
	if not sent:
		raise failure
	return sent


def relay_command(mac, ip, broadcast=None):
	"""El comando para que otro equipo mande la señal en su red, con lo primero
	que tenga: Python, Perl, wakeonlan, o el etherwake de un router"""
	packet = "ff" * 6 + mac.replace(":", "") * 16
	targets = [EVERYONE, broadcast or guessed_broadcast(ip)]
	listed = ",".join(f"'{target}'" for target in targets)
	python = ("import socket as s;k=s.socket(s.AF_INET,s.SOCK_DGRAM);k.setsockopt(s.SOL_SOCKET,s.SO_BROADCAST,1);"
				f"[k.sendto(bytes.fromhex('{packet}'),(t,{WAKE_PORT})) for t in ({listed})]")
	perl = ("use Socket;socket(S,PF_INET,SOCK_DGRAM,17);setsockopt(S,SOL_SOCKET,SO_BROADCAST,1);"
			f"send(S,pack(q(H*),q({packet})),0,sockaddr_in({WAKE_PORT},inet_aton($_)))||die for ({listed})")
	attempts = [f'python3 -c "{python}"', f"perl -e \"{perl.replace('$', chr(92) + '$')}\"", f"wakeonlan -i {targets[1]} {mac}",
				# Estos mandan por una interfaz, y la de por defecto no tiene por qué ser la de esa red
				f'etherwake -b -i "${{i:-eth0}}" {mac}', f'ether-wake -b -i "${{i:-eth0}}" {mac}']
	interface = f"i=$(ip route get {ip} 2>/dev/null | sed -n 's/.* dev \\([^ ]*\\).*/\\1/p'); "
	return interface + " || ".join(f"{attempt} 2>/dev/null" for attempt in attempts) + " || { echo 'python3, perl, wakeonlan, etherwake: not found' >&2; exit 1; }"


# ---------------------------------------------------------------------------
# SABER SI RESPONDEN
# ---------------------------------------------------------------------------

def is_online(ip):
	"""Si responde al ping. Uno que lo tenga bloqueado parece apagado"""
	try:
		return subprocess.run(["ping", "-c", "1", "-W", "1", ip], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode == 0
	except (OSError, subprocess.TimeoutExpired):
		return False


def statuses(devices):
	"""Cuáles responden, por su clave"""
	if not devices:
		return {}
	with ThreadPoolExecutor(max_workers=min(32, len(devices))) as pool:
		return dict(zip([device["key"] for device in devices], pool.map(lambda device: is_online(device["ip"]), devices)))


def wait_until(ip, online, seconds, pause=2):
	"""Espera a que responda, o a que deje de hacerlo. Los segundos que ha tardado, o None"""
	start = time.monotonic()
	while time.monotonic() - start < seconds:
		if is_online(ip) == online and (online or not is_online(ip)):  # Un ping perdido no es estar apagado
			return time.monotonic() - start
		time.sleep(pause)
	return None


# ---------------------------------------------------------------------------
# DESCUBRIR
# ---------------------------------------------------------------------------

def neighbours():
	"""La MAC de cada IP con la que ha hablado el host, que son las de sus redes"""
	found = {}
	try:
		with open("/proc/net/arp", encoding="utf-8") as table:
			for line in table.readlines()[1:]:
				ip, _type, flags, mac, _mask, name = line.split()
				if int(flags, 16) & 2 and normalize_mac(mac) and not _OF_DOCKER.fullmatch(name):
					found[ip] = normalize_mac(mac)
	except (OSError, ValueError) as e:
		debug(f"No se puede leer la tabla ARP: {e}")
	return found


def _ask(ips):
	"""Que el host pregunte la MAC de cada una. Lo que se envía da igual, y
	contesta también quien tiene bloqueado el ping, como Windows"""
	with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
		sock.setblocking(False)
		for number, ip in enumerate(ips):
			try:
				sock.sendto(b"", (str(ip), WAKE_PORT))
			except OSError:
				pass
			if number % 64 == 63:
				time.sleep(0.05)


def mac_of(ip):
	"""Su MAC, o None si está apagado o en otra red"""
	if not is_local(ip):
		return None
	for _attempt in range(3):
		_ask([ip])
		time.sleep(0.5)
		if ip in neighbours():
			return neighbours()[ip]
	return None


def scan():
	"""Los equipos encendidos en las redes del host, como (ip, mac)"""
	mine = interfaces()
	for interface in mine:
		network = interface.network
		if network.num_addresses > MAX_SCANNED:
			network = ipaddress.IPv4Network(f"{interface.ip}/24", strict=False)
		_ask(network.hosts())
	time.sleep(2)
	return sorted(((ip, mac) for ip, mac in neighbours().items() if is_local(ip, mine)), key=lambda found: ipaddress.IPv4Address(found[0]))


def _hostname(ip):
	try:
		return socket.gethostbyaddr(ip)[0].split(".")[0]
	except OSError:
		return None


def hostnames(ips, seconds=3):
	"""Cómo llama el router a cada una. Sin las que no se saben a tiempo"""
	if not ips:
		return {}
	pool = ThreadPoolExecutor(max_workers=min(32, len(ips)))
	asked = {ip: pool.submit(_hostname, ip) for ip in ips}
	deadline = time.monotonic() + seconds
	names = {}
	for ip, answer in asked.items():
		try:
			name = answer.result(timeout=max(0, deadline - time.monotonic()))
		except TimeoutError:
			continue
		if name and not name.isdigit():
			names[ip] = name
	pool.shutdown(wait=False, cancel_futures=True)
	return names
