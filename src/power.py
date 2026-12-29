"""Apagar y reiniciar un equipo por SSH, con el ssh del sistema.

Solo con clave, nunca con contraseña. Vale la del propio bot, que se crea la
primera vez en la carpeta de datos, y también las de /root/.ssh si se monta, con
su config y su known_hosts, como en docker-controller-bot.

El ejecutor se recibe como parámetro, para poder probar la lógica sin red.
"""

import os
import re
import subprocess
from typing import NamedTuple

import config
from network import valid_ip

SSH_SECONDS = 30
MOUNTED = "/root/.ssh"
# Lo escribe ssh aquí, no el otro equipo, en cuanto la clave ha valido. Al
# apagarse, el equipo corta la conexión y ssh sale con 255, lo mismo que cuando
# no consigue entrar: esto es lo que distingue un caso del otro, y no el mensaje,
# que en «Connection closed by remote host» es igual en los dos
_ENTERED = "wakebot-ssh-ok"
_USER = r"[A-Za-z0-9_][A-Za-z0-9_.\\-]*"
_HOST = r"[A-Za-z0-9][A-Za-z0-9.-]*"
_TARGET = re.compile(rf"(?:ssh://)?({_USER})(?:@({_HOST})(?::(\d{{1,5}}))?)?")

# Cómo se apaga y se reinicia cada sistema
SYSTEMS = {
	"linux": ("poweroff", "reboot"),
	"windows": ("shutdown /s /t 0", "shutdown /r /t 0"),
	"macos": ("shutdown -h now", "shutdown -r now"),
}

# Lo que dice ssh al fallar, y el nombre de cada fallo. Por orden
_FAILURES = (
	("host_key", ("host key verification failed", "host identification has changed")),
	("denied", ("permission denied", "too many authentication failures")),
	("refused", ("connection refused",)),
	("unknown_host", ("could not resolve",)),
	("unreachable", ("timed out", "no route to host", "network is unreachable", "host is down", "host is unreachable")),
)


class Result(NamedTuple):
	ok: bool
	code: str
	detail: str = ""


def parse_target(text, ip):
	"""usuario, usuario@equipo o usuario@equipo:puerto, como usuario@equipo[:puerto].
	Sin equipo es la IP del dispositivo. None si no se entiende: nunca puede
	empezar por un guion, que ssh tomaría por una opción"""
	match = _TARGET.fullmatch(text.strip())
	if not match:
		return None
	user, host, port = match.groups()
	if port and not 0 < int(port) < 65536:
		return None
	if host and re.fullmatch(r"[\d.]+", host) and not valid_ip(host):
		return None
	if not host and valid_ip(user):
		return None  # Una IP a secas: falta el usuario
	return f"{user}@{host or ip}" + (f":{int(port)}" if port and int(port) != 22 else "")


def moved(target, old_ip, new_ip):
	"""El mismo destino cuando el equipo cambia de IP, si era esa por la que se entraba"""
	user, host, port = _TARGET.fullmatch(target).groups()
	return target if host != old_ip else f"{user}@{new_ip}" + (f":{port}" if port else "")


def commands_for(system, target):
	"""(apagar, reiniciar) en ese sistema. Quien no es root necesita sudo, sin contraseña"""
	sudo = "sudo -n " if system != "windows" and not target.startswith("root@") else ""
	return tuple(sudo + command for command in SYSTEMS[system])


# ---------------------------------------------------------------------------
# LA CLAVE
# ---------------------------------------------------------------------------

def _own_key():
	return os.path.join(config.SSH_PATH, "id_ed25519")


def _known_hosts():
	return os.path.join(config.SSH_PATH, "known_hosts")


def public_key(runner=subprocess.run):
	"""La clave pública del bot. La crea si no la tiene; OSError si no puede"""
	path = _own_key()
	if not os.path.exists(path):
		os.makedirs(config.SSH_PATH, mode=0o700, exist_ok=True)
		made = runner(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "wakebot", "-f", path], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=SSH_SECONDS)
		if made.returncode:
			raise OSError(made.stderr.strip() or "ssh-keygen")
	with open(f"{path}.pub", encoding="utf-8") as handle:
		return handle.read().strip()


def authorize_command(key):
	"""Lo que hay que ejecutar en un Linux o un Mac para que deje entrar al bot"""
	return f"mkdir -p ~/.ssh && echo '{key}' >> ~/.ssh/authorized_keys"


def authorize_windows_command(key):
	"""Lo mismo en un PowerShell de administrador. Su OpenSSH solo lee ese fichero
	si es de los administradores y del sistema, aquí por su número: el nombre
	cambia con el idioma. Tiene que caber en lo que copia un botón"""
	return (f"$f=\"$env:ProgramData\\ssh\\administrators_authorized_keys\";ac $f '{key}';"
			"icacls $f /inheritance:r /grant *S-1-5-32-544:F /grant *S-1-5-18:F")


def commands_of(device):
	"""(apagar, reiniciar) de un dispositivo"""
	shutdown, reboot = SYSTEMS["linux"]
	return device.get("shutdown") or shutdown, device.get("reboot") or reboot


def sudoers_command(device):
	"""Lo que hay que ejecutar para que su usuario apague y reinicie sin
	contraseña, o None si no usa sudo o los comandos no son los de siempre"""
	commands = commands_of(device)
	if not any(commands == commands_for(system, device["ssh"]) for system in ("linux", "macos")) or not commands[0].startswith("sudo "):
		return None
	allowed = [f"{folder}/{command.removeprefix('sudo -n ')}" for command in commands for folder in ("/sbin", "/usr/sbin")]
	return f"echo '{device['ssh'].split('@')[0]} ALL=(root) NOPASSWD: {', '.join(allowed)}' | sudo tee /etc/sudoers.d/wakebot"


def forget_host(target):
	"""Olvida la clave de ese equipo, que cambia al reinstalarlo"""
	_user, host, port = _TARGET.fullmatch(target).groups()
	if os.path.exists(_known_hosts()):
		subprocess.run(["ssh-keygen", "-q", "-R", f"[{host}]:{port}" if port else host, "-f", _known_hosts()], stdin=subprocess.DEVNULL, capture_output=True, timeout=SSH_SECONDS)


# ---------------------------------------------------------------------------
# EJECUTAR
# ---------------------------------------------------------------------------

def _arguments(target, command):
	user, host, port = _TARGET.fullmatch(target).groups()
	options = {
		"BatchMode": "yes",
		"ConnectTimeout": "8",
		# Un equipo que se apaga sin despedirse dejaría a ssh esperando
		"ServerAliveInterval": "3",
		"ServerAliveCountMax": "2",
		"LogLevel": "ERROR",
		# La clave de un equipo nuevo se acepta y se guarda; una que cambia, no
		"StrictHostKeyChecking": "accept-new",
		"UserKnownHostsFile": f"{_known_hosts()} {MOUNTED}/known_hosts",
		"PermitLocalCommand": "yes",
		"LocalCommand": f"echo {_ENTERED}",
	}
	arguments = ["ssh"]
	for name, value in options.items():
		arguments += ["-o", f"{name}={value}"]
	# Con un -i, ssh deja de probar las de siempre: van todas
	for identity in (_own_key(), *(f"{MOUNTED}/{name}" for name in ("id_ed25519", "id_ecdsa", "id_rsa"))):
		if os.path.exists(identity):
			arguments += ["-i", identity]
	if port:
		arguments += ["-p", port]
	return [*arguments, "-l", user, "--", host, command]


def _text(output):
	return (output.decode(errors="replace") if isinstance(output, bytes) else output or "").strip()


def run(target, command, runner=subprocess.run):
	"""Ejecuta un comando en el equipo. El comando va tal cual en un solo
	argumento, así que vale igual para el shell de un Linux y el de un Windows.

	- ok: ha terminado bien
	- cut: ha entrado y el equipo ha cortado, que es lo que pasa al apagarse
	- failed: ha entrado y el comando ha fallado
	- y si no ha entrado: denied, host_key, refused, unknown_host, unreachable u other"""
	if not _TARGET.fullmatch(target or "") or "@" not in target:
		return Result(False, "other", target or "")
	try:
		done = runner(_arguments(target, command), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=SSH_SECONDS)
		code, output, complaint = done.returncode, _text(done.stdout), _text(done.stderr)
	except subprocess.TimeoutExpired as e:
		code, output, complaint = 255, _text(e.stdout), _text(e.stderr) or "timed out"
	except OSError as e:
		return Result(False, "other", str(e))
	entered = _ENTERED in output.split()
	if code == 0:
		return Result(True, "ok")
	if entered and code == 255:
		return Result(True, "cut")
	detail = (complaint or output.replace(_ENTERED, "").strip() or f"exit {code}").splitlines()[-1][:300]
	if entered or code != 255:
		return Result(False, "failed", detail)
	said = complaint.lower()
	return Result(False, next((name for name, messages in _FAILURES if any(message in said for message in messages)), "other"), detail)


def power(device, reboot=False, runner=subprocess.run):
	"""Apaga o reinicia un dispositivo que tiene SSH"""
	return run(device["ssh"], commands_of(device)[reboot], runner)


def check(device, runner=subprocess.run):
	"""Si se puede entrar y, con sudo, si le deja apagar sin contraseña, sin
	hacerlo. «exit 0» lo entienden sh, cmd y PowerShell"""
	command = commands_of(device)[0]
	return run(device["ssh"], command.replace("sudo -n ", "sudo -n -l ", 1) + " >/dev/null" if command.startswith("sudo -n ") else "exit 0", runner)
