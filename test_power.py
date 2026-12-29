import subprocess
import unittest

import power


def fake_runner(returncode=0, stdout="", stderr="", calls=None):
	def runner(argv, capture_output, text, timeout):
		if calls is not None:
			calls.append(argv)
		return subprocess.CompletedProcess(argv, returncode, stdout=stdout, stderr=stderr)
	return runner


DEVICE = {"name": "pc", "mac": "aa:bb:cc:dd:ee:ff", "ip": "192.168.1.10", "ssh": "user@192.168.1.10"}


class PowerTest(unittest.TestCase):
	def test_shutdown_ok_uses_default_command(self):
		calls = []
		ok, code, _ = power.power(DEVICE, runner=fake_runner(calls=calls))
		self.assertTrue(ok)
		self.assertEqual(code, "ok")
		self.assertEqual(calls[0][0], "ssh")
		self.assertIn("BatchMode=yes", calls[0])
		self.assertEqual(calls[0][-2], "user@192.168.1.10")
		self.assertEqual(calls[0][-1], "poweroff")

	def test_reboot_uses_reboot_command(self):
		calls = []
		device = dict(DEVICE, shutdown="shutdown /s /t 0", reboot="shutdown /r /t 0")
		ok, code, _ = power.power(device, reboot=True, runner=fake_runner(calls=calls))
		self.assertTrue(ok)
		self.assertEqual(calls[0][-1], "shutdown /r /t 0")

	def test_no_ssh_target(self):
		ok, code, _ = power.power({"name": "pc"}, runner=fake_runner())
		self.assertFalse(ok)
		self.assertEqual(code, "no_ssh")

	def test_blank_command(self):
		device = dict(DEVICE, shutdown="   ")
		ok, code, _ = power.power(device, runner=fake_runner())
		self.assertFalse(ok)
		self.assertEqual(code, "no_command")

	def test_255_connection_cut_by_reboot_is_sent(self):
		for stderr in (
			"Connection to 192.168.1.10 closed by remote host.",
			"Connection reset by 192.168.1.10 port 22",
			"client_loop: send disconnect: Broken pipe",
			"Connection to 192.168.1.10 closed.",
		):
			ok, code, _ = power.power(DEVICE, reboot=True, runner=fake_runner(255, stderr=stderr))
			self.assertTrue(ok, stderr)
			self.assertEqual(code, "sent", stderr)

	def test_255_connection_failures_are_ssh_errors(self):
		for stderr in (
			"ssh: connect to host 192.168.1.10 port 22: Connection refused",
			"ssh: connect to host 192.168.1.10 port 22: Connection timed out",
			"user@192.168.1.10: Permission denied (publickey).",
			"Host key verification failed.",
			"Connection closed by 192.168.1.10 port 22",
			"ssh: Could not resolve hostname pc: Name or service not known",
		):
			ok, code, detail = power.power(DEVICE, runner=fake_runner(255, stderr=stderr))
			self.assertFalse(ok, stderr)
			self.assertEqual(code, "ssh", stderr)
			self.assertEqual(detail, stderr)

	def test_other_exit_code_is_error_with_detail(self):
		ok, code, detail = power.power(DEVICE, runner=fake_runner(1, stderr="poweroff: command not found"))
		self.assertFalse(ok)
		self.assertEqual(code, "error")
		self.assertEqual(detail, "poweroff: command not found")

	def test_timeout(self):
		def runner(argv, capture_output, text, timeout):
			raise subprocess.TimeoutExpired(argv, timeout)
		ok, code, _ = power.power(DEVICE, runner=runner)
		self.assertFalse(ok)
		self.assertEqual(code, "timeout")

	def test_ssh_binary_missing(self):
		def runner(argv, capture_output, text, timeout):
			raise FileNotFoundError("ssh")
		ok, code, _ = power.power(DEVICE, runner=runner)
		self.assertFalse(ok)
		self.assertEqual(code, "error")


if __name__ == "__main__":
	unittest.main()
