import ipaddress
import subprocess
import sys
import unittest
from unittest import mock

import support
import network

LAN = network.Interface("eth0", "192.168.1.5", ipaddress.IPv4Network("192.168.1.0/24"), "192.168.1.255")
VLAN = network.Interface("eth0.20", "192.168.20.5", ipaddress.IPv4Network("192.168.20.0/23"), "192.168.21.255")
MAC = "aa:bb:cc:dd:ee:ff"


class IpTest(support.TestCase):
	def test_valid(self):
		self.assertEqual(network.valid_ip(" 192.168.1.32 "), "192.168.1.32")
		for written in ("", "192.168.1", "192.168.1.256", "192.168.1.01", "nas", "0.0.0.0", "127.0.0.1", "224.0.0.1", "255.255.255.255", "::1"):
			self.assertIsNone(network.valid_ip(written), written)


class WakeTest(support.TestCase):
	def test_goes_out_of_every_interface(self):
		self.assertEqual(network.wake_targets("192.168.1.10", among=[LAN, VLAN]), ["255.255.255.255", "192.168.1.255", "192.168.21.255"])

	def test_another_network_gets_it_too(self):
		self.assertEqual(network.wake_targets("10.0.30.7", among=[LAN])[2:], ["10.0.30.255", "10.0.30.7"])

	def test_a_chosen_address_is_the_only_one(self):
		self.assertEqual(network.wake_targets("10.0.30.7", "10.0.31.255", [LAN]), ["10.0.31.255", "10.0.30.7"])

	def test_one_that_does_not_go_out_does_not_stop_the_others(self):
		sent = []

		def wake(_mac, host, port):
			if host == "255.255.255.255":
				raise OSError("Network is unreachable")
			sent.append((host, port))
		with mock.patch.object(network, "interfaces", lambda: [LAN]), mock.patch.object(network.wakeonlan, "wake", wake):
			self.assertEqual(network.wake(MAC, "192.168.1.10"), ["192.168.1.255"])
		self.assertEqual(sent, [("192.168.1.255", 9)])

	def test_none_going_out_is_an_error(self):
		with mock.patch.object(network, "interfaces", lambda: []), mock.patch.object(network.wakeonlan, "wake", mock.Mock(side_effect=OSError("no"))):
			with self.assertRaises(OSError):
				network.wake(MAC, "192.168.1.10")

	def test_the_relay_command_is_valid_for_a_shell_and_python(self):
		command = network.relay_command(MAC, "10.0.30.7")
		self.assertEqual(subprocess.run(["sh", "-n", "-c", command]).returncode, 0)
		code = command.split('python3 -c "')[1].split('" 2>/dev/null')[0]
		compile(code, "relay", "exec")
		self.assertIn("ff" * 6 + MAC.replace(":", "") * 16, code)
		self.assertIn("10.0.30.255", code)


class WaitTest(support.TestCase):
	def test_a_lost_ping_is_not_being_off(self):
		answers = iter([False, True, False, False])
		with mock.patch.object(network, "is_online", lambda _ip: next(answers)):
			self.assertIsNotNone(network.wait_until("x", False, 5, pause=0))
		self.assertEqual(list(answers), [])

	def test_gives_up(self):
		with mock.patch.object(network, "is_online", lambda _ip: False):
			self.assertIsNone(network.wait_until("x", True, 0.05, pause=0.01))


class NeighboursTest(support.TestCase):
	def test_only_complete_ones_of_real_networks(self):
		table = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.10     0x1         0x2         AA:BB:CC:DD:EE:FF     *        eth0
192.168.1.11     0x1         0x0         00:00:00:00:00:00     *        eth0
172.17.0.2       0x1         0x2         02:42:ac:11:00:02     *        docker0
172.19.0.2       0x1         0x2         02:42:ac:13:00:02     *        docker-1a2b3c4d
172.18.0.2       0x1         0x2         02:42:ac:12:00:02     *        br-0123456789ab
192.168.2.10     0x1         0x2         aa:bb:cc:dd:ee:01     *        br0
"""
		with mock.patch("builtins.open", mock.mock_open(read_data=table)):
			self.assertEqual(network.neighbours(), {"192.168.1.10": MAC, "192.168.2.10": "aa:bb:cc:dd:ee:01"})

	@unittest.skipUnless(sys.platform == "linux", "las interfaces se leen como en Linux")
	def test_interfaces_are_read(self):
		for interface in network.interfaces():
			self.assertIn(ipaddress.IPv4Address(interface.ip), interface.network)


if __name__ == "__main__":
	unittest.main()
