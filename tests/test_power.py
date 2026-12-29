import os
import shutil
import subprocess
import unittest

import support
import config
import power

DEVICE = {"name": "pc", "mac": "aa:bb:cc:dd:ee:ff", "ip": "192.168.1.10", "ssh": "user@192.168.1.10"}
ENTERED = f"{power._ENTERED}\n"


def fake(returncode=0, stdout="", stderr="", calls=None):
	def runner(arguments, **_options):
		if calls is not None:
			calls.append(arguments)
		return subprocess.CompletedProcess(arguments, returncode, stdout=stdout, stderr=stderr)
	return runner


class TargetTest(support.TestCase):
	def test_what_is_understood(self):
		for written, expected in (
			("root", "root@10.0.0.5"), ("pi@nas", "pi@nas"), ("pi@nas.lan:2222", "pi@nas.lan:2222"), ("ssh://pi@10.0.0.9:22", "pi@10.0.0.9"),
			(" root ", "root@10.0.0.5"), ("CASA\\ana", "CASA\\ana@10.0.0.5"),
		):
			self.assertEqual(power.parse_target(written, "10.0.0.5"), expected, written)

	def test_what_is_not(self):
		for written in ("", "-", "a b", "pi@", "@nas", "pi@nas:0", "pi@nas:99999", "pi@10.0.0", "192.168.1.10",
						"-oProxyCommand=touch${IFS}/tmp/x@y", "pi@-oProxyCommand=x", "pi@nas;reboot", "pi@nas\nx"):
			self.assertIsNone(power.parse_target(written, "10.0.0.5"), written)


class RunTest(support.TestCase):
	def test_shutdown_and_reboot_use_their_commands(self):
		calls = []
		self.assertTrue(power.power(DEVICE, runner=fake(calls=calls)).ok)
		windows = dict(DEVICE, shutdown="shutdown /s /t 0", reboot="shutdown /r /t 0")
		power.power(windows, reboot=True, runner=fake(calls=calls))
		self.assertEqual(calls[0][-3:], ["--", "192.168.1.10", "poweroff"])
		self.assertEqual(calls[1][-1], "shutdown /r /t 0")
		self.assertIn("BatchMode=yes", calls[0])

	def test_the_port_goes_apart(self):
		calls = []
		power.run("pi@nas:2222", "true", fake(calls=calls))
		self.assertEqual(calls[0][calls[0].index("-p") + 1], "2222")
		self.assertEqual(calls[0][-2], "nas")

	def test_a_command_with_a_lone_quote_goes_as_it_is(self):
		calls = []
		device = dict(DEVICE, shutdown="shutdown /s /c \"it's off")
		self.assertTrue(power.power(device, runner=fake(calls=calls)).ok)
		self.assertEqual(calls[0][-1], device["shutdown"])

	def test_cut_after_entering_is_a_shutdown(self):
		for stderr in ("", "Connection to 192.168.1.10 closed by remote host.", "Timeout, server 192.168.1.10 not responding."):
			self.assertEqual(power.power(DEVICE, runner=fake(255, ENTERED, stderr))[:2], (True, "cut"), stderr)

	def test_the_same_words_without_entering_are_a_failure(self):
		for stderr, code in (
			("kex_exchange_identification: Connection closed by remote host\nConnection closed by 192.168.1.10 port 22", "other"),
			("kex_exchange_identification: read: Connection reset by peer\nConnection reset by 192.168.1.10 port 22", "other"),
			("ssh: connect to host 192.168.1.10 port 22: Connection refused", "refused"),
			("ssh: connect to host 192.168.1.10 port 22: Operation timed out", "unreachable"),
			("ssh: connect to host 192.168.1.10 port 22: Host is unreachable", "unreachable"),
			("user@192.168.1.10: Permission denied (publickey).", "denied"),
			("@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @\nHost key verification failed.", "host_key"),
			("ssh: Could not resolve hostname pc: Name does not resolve", "unknown_host"),
		):
			result = power.power(DEVICE, runner=fake(255, "", stderr))
			self.assertEqual((result.ok, result.code), (False, code), stderr)
			self.assertEqual(result.detail, stderr.splitlines()[-1])

	def test_the_command_can_fail_inside(self):
		result = power.power(DEVICE, runner=fake(1, ENTERED, "sudo: a password is required"))
		self.assertEqual(result, (False, "failed", "sudo: a password is required"))
		self.assertEqual(power.power(DEVICE, runner=fake(127, ENTERED)).detail, "exit 127")

	def test_a_machine_that_goes_without_a_word(self):
		def runner(entered):
			def run(arguments, timeout, **_options):
				raise subprocess.TimeoutExpired(arguments, timeout, output=entered)
			return run
		self.assertEqual(power.power(DEVICE, runner=runner(ENTERED.encode())).code, "cut")
		self.assertEqual(power.power(DEVICE, runner=runner(None)).code, "unreachable")

	def test_no_ssh_in_the_image(self):
		def runner(_arguments, **_options):
			raise FileNotFoundError("ssh")
		self.assertEqual(power.power(DEVICE, runner=runner), (False, "other", "ssh"))

	def test_check_never_shuts_down(self):
		calls = []
		power.check(DEVICE, fake(calls=calls))
		power.check(dict(DEVICE, shutdown="sudo -n poweroff"), fake(calls=calls))
		self.assertEqual([call[-1] for call in calls], ["exit 0", "sudo -n -l poweroff >/dev/null"])


class CommandsTest(support.TestCase):
	def test_only_root_goes_without_sudo(self):
		self.assertEqual(power.commands_for("linux", "root@nas"), ("poweroff", "reboot"))
		self.assertEqual(power.commands_for("linux", "pi@nas"), ("sudo -n poweroff", "sudo -n reboot"))
		self.assertEqual(power.commands_for("windows", "ana@pc"), ("shutdown /s /t 0", "shutdown /r /t 0"))

	def test_sudoers_only_when_it_is_needed(self):
		pi = dict(DEVICE, ssh="pi@nas", shutdown="sudo -n poweroff", reboot="sudo -n reboot")
		self.assertIn("pi ALL=(root) NOPASSWD: /sbin/poweroff, /usr/sbin/poweroff, /sbin/reboot, /usr/sbin/reboot", power.sudoers_command(pi))
		self.assertIsNone(power.sudoers_command(DEVICE))
		self.assertIsNone(power.sudoers_command(dict(pi, shutdown="sudo -n systemctl suspend")))

	@unittest.skipUnless(shutil.which("ssh-keygen"), "sin ssh-keygen")
	def test_the_key_is_made_once_and_its_commands_fit_in_a_button(self):
		key = power.public_key()
		self.assertTrue(key.startswith("ssh-ed25519 "))
		self.assertEqual(power.public_key(), key)
		self.assertEqual(os.stat(os.path.join(config.SSH_PATH, "id_ed25519")).st_mode & 0o777, 0o600)
		for command in (key, power.authorize_command(key), power.authorize_windows_command(key)):
			self.assertLessEqual(len(command), 256)


if __name__ == "__main__":
	unittest.main()
