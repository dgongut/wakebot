"""El bot entero, con un Telegram y una red de mentira."""

import html
import re
import unittest
from unittest import mock

import support
from support import ADMIN, BOT_ID, GROUP, STRANGER, fresh, press, write
import chat
import config
import handlers
import i18n
import network
import power

PC = {"name": "PC <salón>", "mac": "aa:bb:cc:dd:ee:01", "ip": "192.168.1.10"}
NAS = {"name": "nas_1", "mac": "aa:bb:cc:dd:ee:02", "ip": "192.168.1.11", "ssh": "root@192.168.1.11"}
FAR = {"name": "Lejos", "mac": "aa:bb:cc:dd:ee:03", "ip": "192.168.20.5"}
LAN = [network.Interface("eth0", "192.168.1.5", network.ipaddress.IPv4Network("192.168.1.0/24"), "192.168.1.255")]


class BotTest(support.TestCase):
	def setUp(self):
		super().setUp()
		self.online, self.woken, self.ran, self.result = set(), [], [], power.Result(True, "ok")
		self.arp = {}
		for target, name, value in (
			(network, "is_online", lambda ip: ip in self.online),
			(network, "interfaces", lambda: LAN),
			(network, "wait_until", self.wait),
			(network, "mac_of", self.arp.get),
			(network, "hostnames", lambda ips, seconds=3: {ip: "mi-pc" for ip in ips if ip == "192.168.1.50"}),
			(network, "scan", lambda: sorted(self.arp.items())),
			(network.wakeonlan, "wake", lambda mac, host, port: self.woken.append((mac, host))),
			(power, "run", self.ssh),
			(power, "public_key", lambda: "ssh-ed25519 " + "A" * 68 + " wakebot"),
			(power, "forget_host", lambda _target: None),
			# Al momento, para no tener que esperarlo
			(handlers, "_in_background", lambda work, *arguments: work(*arguments)),
		):
			patcher = mock.patch.object(target, name, value)
			patcher.start()
			self.addCleanup(patcher.stop)
		self.wakes = True

	def wait(self, ip, online, _seconds, pause=2):
		if online and not self.wakes:
			return None
		(self.online.add if online else self.online.discard)(ip)
		return 34

	def ssh(self, target, command, _runner=None):
		self.ran.append((target, command))
		return self.result

	def buttons(self):
		"""Lo que manda cada botón de la última pantalla"""
		return [html.unescape(data) for data in re.findall(r'data="([^"]*)"', chat.bot.last.text)]

	# -- quién y dónde ---------------------------------------------------

	def test_the_panel(self):
		telegram = fresh([PC, NAS])
		self.online = {NAS["ip"]}
		write("/start")
		self.assertIn("🔴 PC &lt;salón&gt;</tg-button>", telegram.last.text)
		self.assertIn(f"wake|{PC['mac']}", self.buttons())
		self.assertNotIn(f"wake|{NAS['mac']}", self.buttons())

	def test_no_devices(self):
		telegram = fresh()
		write("/wake")
		self.assertEqual(self.buttons(), ["add", "settings", "close"])
		self.assertEqual(len(telegram.messages), 1)

	def test_a_stranger_is_told_once_in_private_and_never_in_the_group(self):
		telegram = fresh([PC])
		write("/start", user=STRANGER)
		write("/start", user=STRANGER)
		write("hola", user=STRANGER, chat_id=GROUP, kind="supergroup")
		write("/start", user=STRANGER, chat_id=GROUP, kind="supergroup")
		self.assertEqual(len(telegram.messages), 1)
		self.assertIn("no te pertenece", telegram.last.text)
		self.assertEqual(telegram.deleted, [])

	def test_a_stranger_cannot_press(self):
		fresh([PC])
		write("/start")
		press(f"wake|{PC['mac']}", user=STRANGER)
		self.assertEqual(self.woken, [])
		self.assertIn("no te pertenece", chat.bot.alerts[-1])

	def test_a_command_for_another_bot_is_left_alone(self):
		telegram = fresh([PC])
		write("/wake@otro_bot", chat_id=GROUP, kind="supergroup")
		self.assertEqual((telegram.messages, telegram.deleted), ({}, []))
		write("/wake@Wake_Bot", chat_id=GROUP, kind="supergroup")
		self.assertEqual(telegram.last.chat_id, GROUP)

	def test_it_answers_where_it_is_asked_and_deletes_there(self):
		telegram = fresh([PC])
		sent = write("/wake")
		self.assertEqual(telegram.last.chat_id, ADMIN)
		self.assertEqual(telegram.deleted, [(ADMIN, sent.message_id)])

	def test_not_in_other_groups_nor_topics(self):
		telegram = fresh([PC])
		write("/wake", chat_id=-200, kind="supergroup")
		write("/wake", chat_id=GROUP, kind="supergroup", topic=7)
		self.assertEqual(telegram.messages, {})
		write("/wake", chat_id=GROUP, kind="supergroup", topic=7, reply_to=BOT_ID)
		self.assertEqual(len(telegram.messages), 1)

	def test_buttons_of_the_1x_still_work(self):
		telegram = fresh([PC])
		for data, expected in ((f"wake|{PC['mac']}", "está encendido"), (f"remove|{PC['mac']}", "¿Eliminar"), (f"rename|{PC['mac']}", "nombre nuevo")):
			self.online.clear()
			old = telegram.send_message(ADMIN, "antiguo").message_id
			press(data, old)
			self.assertIn(expected, telegram.messages[old].text)
		old = telegram.send_message(ADMIN, "antiguo").message_id
		press("cerrar", old)
		self.assertNotIn(old, telegram.messages)

	# -- despertar -------------------------------------------------------

	def test_wake(self):
		telegram = fresh([PC])
		write("/wake")
		press(f"wake|{PC['mac']}")
		self.assertEqual(self.woken, [(PC["mac"], "255.255.255.255"), (PC["mac"], "192.168.1.255")])
		self.assertIn("está encendido", telegram.last.text)
		self.assertEqual(len(telegram.messages), 1)

	def test_wake_by_name(self):
		telegram = fresh([PC, NAS])
		self.online = {NAS["ip"]}
		write("/wake NAS_1")
		self.assertIn("ya estaba encendido", telegram.last.text)
		write("/wake otro <x>")
		self.assertIn("otro &lt;x&gt;", telegram.last.text)

	def test_a_signal_that_does_not_go_out_is_not_told_as_sent(self):
		telegram = fresh([PC])
		with mock.patch.object(network.wakeonlan, "wake", mock.Mock(side_effect=OSError("Network is unreachable"))):
			write("/wake PC <salón>")
		self.assertIn("No he podido mandar", telegram.last.text)
		self.assertIn("Network is unreachable", telegram.last.text)

	def test_no_answer_says_what_to_check(self):
		telegram, self.wakes = fresh([PC, FAR]), False
		write("/wake PC <salón>")
		self.assertNotIn("route|", telegram.last.text)
		write("/wake Lejos")
		self.assertIn(f"route|{FAR['mac']}", self.buttons())
		self.assertIn((FAR["mac"], "192.168.20.255"), self.woken)

	def test_what_ends_late_is_not_painted_over_another_screen(self):
		telegram = fresh([PC])

		def leaves(*_arguments, **_options):
			press("settings")
			return 5
		with mock.patch.object(network, "wait_until", leaves):
			write("/wake PC <salón>")
		self.assertIn("Ajustes", telegram.last.text)

	def test_wake_from_another_machine(self):
		telegram = fresh([PC, NAS, FAR])
		press(f"route|{FAR['mac']}", telegram.send_message(ADMIN, "x").message_id)
		self.assertIn(f"routeVia|{FAR['mac']}|{NAS['mac']}", self.buttons())
		self.assertNotIn(f"routeVia|{FAR['mac']}|{PC['mac']}", self.buttons())
		press(f"routeVia|{FAR['mac']}|{NAS['mac']}")
		press(f"wake|{FAR['mac']}")
		self.assertEqual(self.woken, [])
		self.assertEqual(self.ran[0][0], NAS["ssh"])
		self.assertIn("192.168.20.255", self.ran[0][1])
		self.result = power.Result(False, "unreachable", "timed out")
		press(f"wake|{FAR['mac']}")
		self.assertIn("nas_1</b> no ha podido", telegram.last.text)

	def test_a_broadcast_address(self):
		telegram = fresh([FAR])
		press(f"routeCast|{FAR['mac']}", telegram.send_message(ADMIN, "x").message_id)
		write("no")
		self.assertIn("no es una IP", telegram.last.text)
		write("192.168.23.255")
		press(f"wake|{FAR['mac']}")
		self.assertEqual([host for _mac, host in self.woken], ["192.168.23.255", FAR["ip"]])
		press(f"routeAuto|{FAR['mac']}")
		self.assertNotIn("broadcast", handlers.store.all()[0])

	# -- añadir ----------------------------------------------------------

	def test_add_with_just_the_ip(self):
		telegram, self.arp["192.168.1.50"] = fresh(), "aa:bb:cc:00:00:50"
		write("/add")
		write("192.168.1.50")
		self.assertIn("AA:BB:CC:00:00:50", telegram.last.text)
		press("addNamed")
		self.assertEqual(handlers.store.all(), [{"name": "mi-pc", "mac": "aa:bb:cc:00:00:50", "ip": "192.168.1.50", "key": "aa:bb:cc:00:00:50"}])
		self.assertEqual(len(telegram.messages), 1)

	def test_add_by_hand(self):
		telegram = fresh([PC])
		write("/add")
		for text, expected in (("nada", "no es una IP"), ("192.168.20.9", "Falta su MAC"), ("nada", "no es una MAC"), ("AABBCC000009", "Cómo lo llamamos"),
								("pc <SALÓN>", "Ese nombre no vale"), ("x" * 47, "Ese nombre no vale"), ("Otro", "Otro</b> añadido")):
			write(text)
			self.assertIn(expected, telegram.last.text, text)
		self.assertEqual(handlers.store.find("Otro")["mac"], "aa:bb:cc:00:00:09")
		write("esto ya no es una respuesta")
		self.assertEqual(len(handlers.store.all()), 2)

	def test_add_one_it_already_has(self):
		telegram, self.arp["192.168.1.99"] = fresh([PC]), PC["mac"]
		write("/add")
		write("192.168.1.99")
		self.assertIn("Ese ya lo tienes", telegram.last.text)
		self.assertEqual(len(handlers.store.all()), 1)

	def test_scan(self):
		telegram = fresh([PC])
		self.arp.update({PC["ip"]: PC["mac"], "192.168.1.50": "aa:bb:cc:00:00:50", "192.168.1.51": "aa:bb:cc:00:00:51"})
		write("/add")
		press("scan")
		self.assertEqual(self.buttons(), ["found|192.168.1.50", "found|192.168.1.51", "scan", "panel"])
		press("found|192.168.1.51")
		write("Tele")
		self.assertEqual(handlers.store.find("tele")["ip"], "192.168.1.51")
		self.assertEqual(len(telegram.messages), 1)

	def test_scan_finds_nothing(self):
		telegram = fresh()
		write("/add")
		press("scan")
		self.assertIn("No he encontrado", telegram.last.text)
		write("192.168.20.9")
		self.assertIn("Falta su MAC", telegram.last.text)

	def test_cancelling_leaves_nothing_pending(self):
		fresh([PC])
		write("/add")
		press("panel")
		write("192.168.1.77")
		self.assertEqual(handlers._questions, {})

	def test_a_question_expires(self):
		telegram = fresh()
		write("/add")
		handlers._questions[ADMIN, ADMIN].asked_at -= config.QUESTION_SECONDS + 1
		write("192.168.1.77")
		self.assertIn("Añadir un dispositivo", telegram.last.text)

	# -- editar ----------------------------------------------------------

	def test_edit_everything(self):
		telegram = fresh([PC, NAS])
		start = telegram.send_message(ADMIN, "x").message_id
		press(f"rename|{PC['mac']}", start)
		write("nas_1")
		self.assertIn("Ese nombre no vale", telegram.last.text)
		write("Torre")
		press(f"editIp|{PC['mac']}")
		write("192.168.1.12")
		press(f"editMac|{PC['mac']}")
		write(NAS["mac"])
		self.assertIn("ya la tiene <b>nas_1", telegram.last.text)
		write("aa:bb:cc:dd:ee:0f")
		self.assertEqual(handlers.store.all()[0], {"name": "Torre", "ip": "192.168.1.12", "mac": "aa:bb:cc:dd:ee:0f", "key": "aa:bb:cc:dd:ee:0f"})

	def test_ssh_follows_the_ip(self):
		telegram = fresh([{**NAS, "ssh": "pi@192.168.1.11:2222"}, {**PC, "ssh": "ana@torre.lan"}])
		for device, expected in ((NAS, "pi@192.168.1.70:2222"), (PC, "ana@torre.lan")):
			press(f"editIp|{device['mac']}", telegram.send_message(ADMIN, "x").message_id)
			write("192.168.1.70")
			self.assertEqual(handlers.store.get(device["mac"])["ssh"], expected)

	def test_remove_asks_first(self):
		telegram = fresh([PC])
		press(f"remove|{PC['mac']}", telegram.send_message(ADMIN, "x").message_id)
		self.assertEqual(len(handlers.store.all()), 1)
		press(f"removeOk|{PC['mac']}")
		self.assertEqual(handlers.store.all(), [])
		press(f"removeOk|{PC['mac']}")
		self.assertIn("ya no existe", telegram.last.text)

	# -- apagar ----------------------------------------------------------

	def test_shutdown(self):
		telegram = fresh([PC, NAS])
		self.online = {NAS["ip"]}
		write("/shutdown")
		self.assertEqual(self.buttons(), [f"shutdown|{NAS['mac']}", "panel", "close"])
		press(f"shutdown|{NAS['mac']}")
		self.assertEqual(self.ran, [])
		self.result = power.Result(True, "cut")
		press(f"shutdownOk|{NAS['mac']}")
		self.assertEqual(self.ran, [(NAS["ssh"], "poweroff")])
		self.assertIn("está apagado", telegram.last.text)

	def test_reboot(self):
		telegram = fresh([NAS])
		self.online = {NAS["ip"]}
		write("/reboot nas_1")
		press(f"rebootOk|{NAS['mac']}")
		self.assertEqual(self.ran, [(NAS["ssh"], "reboot")])
		self.assertIn("ha reiniciado", telegram.last.text)

	def test_a_failure_says_why(self):
		telegram = fresh([NAS])
		self.result = power.Result(False, "denied", "root_x@nas: Permission denied (publickey) <&>")
		press(f"shutdownOk|{NAS['mac']}", telegram.send_message(ADMIN, "x").message_id)
		self.assertIn("mi clave no está autorizada", telegram.last.text)
		self.assertIn("(publickey) &lt;&amp;&gt;", telegram.last.text)

	def test_shutdown_without_ssh_sets_it_up(self):
		telegram = fresh([PC])
		write("/shutdown")
		self.assertIn("Falta configurar SSH", telegram.last.text)
		press(f"ssh|{PC['mac']}")
		write("-oProxyCommand=x@y")
		self.assertIn("Eso no vale", telegram.last.text)
		write("ana")
		press(f"sshSystem|{PC['mac']}|linux")
		self.assertEqual(handlers.store.all()[0]["shutdown"], "sudo -n poweroff")
		self.assertIn("ana@192.168.1.10", telegram.last.text)
		self.assertIn("sudoers.d", telegram.last.text)
		press(f"sshTest|{PC['mac']}")
		self.assertIn("He podido entrar", telegram.last.text)
		press(f"sshRemove|{PC['mac']}")
		self.assertNotIn("ssh", handlers.store.all()[0])

	def test_own_commands(self):
		telegram = fresh([PC])
		press(f"ssh|{PC['mac']}", telegram.send_message(ADMIN, "x").message_id)
		write("root@10.0.0.9:2222")
		press(f"sshSystem|{PC['mac']}|custom")
		write("/usr/sbin/poweroff -f")
		write("systemctl reboot")
		stored = handlers.store.all()[0]
		self.assertEqual((stored["ssh"], stored["shutdown"], stored["reboot"]), ("root@10.0.0.9:2222", "/usr/sbin/poweroff -f", "systemctl reboot"))

	# -- lo demás --------------------------------------------------------

	def test_language(self):
		telegram = fresh([PC])
		write("/settings")
		press("language")
		press("language|en")
		self.assertIn("Language", telegram.last.text)
		self.assertEqual(i18n.language(), "en")
		self.assertEqual(telegram.commands[0].description, "Panel with your devices")

	def test_telemetry_screen(self):
		telegram = fresh()
		write("/settings")
		press("telemetry")
		self.assertIn("TELEMETRY", telegram.last.text)
		press("telemetryShow")
		self.assertIn("devices_other_network", telegram.last.text)

	def test_an_unreadable_file_is_told_and_left_as_it_is(self):
		telegram = fresh()
		with open(config.DEVICES_PATH, "w", encoding="utf-8") as handle:
			handle.write("[{")
		write("/start")
		self.assertIn("No puedo leer", telegram.last.text)
		with open(config.DEVICES_PATH, encoding="utf-8") as handle:
			self.assertEqual(handle.read(), "[{")

	def test_a_refused_rich_message_goes_as_a_plain_one_with_every_button(self):
		telegram = fresh([PC, NAS])
		telegram.refuse_rich = True
		write("/start")
		sent = {one.callback_data for row in telegram.last.markup.keyboard for one in row}
		self.assertFalse(telegram.last.rich)
		self.assertTrue({f"dev|{PC['mac']}", f"wake|{PC['mac']}", f"dev|{NAS['mac']}", "add"} <= sent)

	def test_every_button_does_something_and_fits(self):
		"""Se recorre el bot entero pulsándolo todo, en los dos idiomas"""
		for language in i18n.LANGUAGES:
			telegram = fresh([{**PC, "name": "x" * 46}, NAS, {**FAR, "via": NAS["mac"]}, {**PC, "name": "copia"}])
			handlers.settings.put("language", language)
			self.arp["192.168.1.50"] = "aa:bb:cc:00:00:50"
			pending, seen = ["panel", "add"], set()
			while pending:
				data = pending.pop()
				name = data.split("|")[0]
				seen.add(data)
				if name in ("removeOk", "sshRemove", "close"):
					continue
				self.assertIn(name, handlers.BUTTONS)
				self.assertLessEqual(len(data.encode()), 64, data)
				press(data, telegram.send_message(ADMIN, "x").message_id)
				self.assertNotIn("Algo ha fallado", telegram.last.text, data)
				# Todos en su fila, de tamaño normal: en el texto o en una tabla se pulsa el de al lado
				self.assertNotIn("<tg-button ", re.sub(r"<tg-button-row>.*?</tg-button-row>", "", telegram.last.text), data)
				self.assertNotIn("Something went wrong", telegram.last.text, data)
				self.assertIsNone(re.search(r"\$\d", telegram.last.text.split("<pre>")[0]), data)
				pending += [found for found in self.buttons() if found not in seen and found not in pending]
			self.assertTrue({"settings", "telemetryShow", "language|en", "scan", "key"} <= seen)


if __name__ == "__main__":
	unittest.main()
