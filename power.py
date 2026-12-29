import shlex
import subprocess

# Apagado y reinicio de un dispositivo por SSH.
# Sin dependencias del bot: el ejecutor se recibe como parámetro para
# poder testear la lógica sin lanzar ssh de verdad.

DEFAULT_SHUTDOWN_COMMAND = "poweroff"
DEFAULT_REBOOT_COMMAND = "reboot"
SSH_TIMEOUT_SECONDS = 20

# Al apagarse o reiniciarse, el equipo suele cortar la conexión antes de
# que ssh reciba el código de salida del comando, y ssh sale con 255: el
# mismo código que cuando no consigue conectar. Estos mensajes indican
# que la sesión ya estaba abierta y fue el equipo quien la cerró, así que
# el comando llegó: se trata como enviado, no como error de conexión.
def _connection_was_cut(detail):
	text = detail.lower()
	if "closed by remote host" in text or "broken pipe" in text:
		return True
	if "connection reset by" in text:
		return True
	# "Connection to <host> closed." solo aparece con la sesión abierta;
	# el cierre previo a autenticar dice "Connection closed by <host> port".
	return "connection to" in text and "closed" in text


def power(device, reboot=False, runner=subprocess.run):
	"""
	Ejecuta el comando de apagado o reinicio del dispositivo por SSH.

	Devuelve (ok, código, detalle):
	- (True, "ok", "") si el comando terminó bien.
	- (True, "sent", detalle) si ssh salió con 255 porque el equipo cortó
	  la conexión al apagarse/reiniciarse: el comando llegó.
	- (False, "no_ssh", "") si el dispositivo no tiene destino SSH.
	- (False, "no_command", "") si el comando está vacío.
	- (False, "ssh", detalle) si ssh no pudo conectar o autenticar.
	- (False, "timeout", "") si tardó demasiado.
	- (False, "error", detalle) para cualquier otro fallo.

	El comando va como un solo argumento, tal cual se escribió: ssh une sus
	argumentos y pasa la línea al shell remoto, así que "shutdown /s /t 0"
	funciona en un OpenSSH de Windows igual que "poweroff" en uno de Linux.
	La autenticación es solo por clave (BatchMode): la clave privada y el
	known_hosts viven en el ~/.ssh del contenedor, nunca en el bot.
	"""
	target = (device.get("ssh") or "").strip()
	if not target:
		return False, "no_ssh", ""
	default = DEFAULT_REBOOT_COMMAND if reboot else DEFAULT_SHUTDOWN_COMMAND
	command = (device.get("reboot" if reboot else "shutdown") or default).strip()
	try:
		parts = shlex.split(command)
	except ValueError:
		parts = []
	if not parts:
		return False, "no_command", ""
	argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", target, command]
	try:
		result = runner(argv, capture_output=True, text=True, timeout=SSH_TIMEOUT_SECONDS)
	except subprocess.TimeoutExpired:
		return False, "timeout", ""
	except OSError as e:
		return False, "error", str(e)
	if result.returncode == 0:
		return True, "ok", ""
	detail = (result.stderr or result.stdout or "").strip()
	if result.returncode == 255:
		if _connection_was_cut(detail):
			return True, "sent", detail
		return False, "ssh", detail
	return False, "error", detail or f"exit {result.returncode}"
