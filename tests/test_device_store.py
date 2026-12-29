import json
import os
import tempfile
import unittest

import support
from device_store import DeviceStore, Unreadable, normalize_mac, relay_of

PC, NAS = "aa:bb:cc:dd:ee:01", "aa:bb:cc:dd:ee:02"


class NormalizeMacTest(support.TestCase):
	def test_any_separator_or_none(self):
		for written in ("AA:BB:CC:DD:EE:FF", "aa-bb-cc-dd-ee-ff", "aa.bb.cc.dd.ee.ff", "aabb.ccdd.eeff", "AABBCCDDEEFF", " Aa:bB:cc:DD:ee:Ff "):
			self.assertEqual(normalize_mac(written), "aa:bb:cc:dd:ee:ff", written)

	def test_not_a_mac(self):
		for written in ("", "hola", "aa:bb:cc:dd:ee", "aa:bb:cc:dd:ee:ff:00", "gg:bb:cc:dd:ee:ff", "00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff"):
			self.assertIsNone(normalize_mac(written), written)


class DeviceStoreTest(support.TestCase):
	def setUp(self):
		super().setUp()
		self.folder = tempfile.TemporaryDirectory()
		self.addCleanup(self.folder.cleanup)
		self.path = os.path.join(self.folder.name, "devices")
		self.store = DeviceStore(self.path)

	def write(self, content):
		with open(self.path, "w", encoding="utf-8") as handle:
			handle.write(content if isinstance(content, str) else json.dumps(content))

	def stored(self):
		with open(self.path, encoding="utf-8") as handle:
			return json.load(handle)

	def test_without_a_file_there_are_none(self):
		self.assertEqual(self.store.all(), [])

	def test_add_keeps_the_format_of_the_1x(self):
		self.store.add("pc", PC, "192.168.1.10")
		self.store.add("nas", NAS, "192.168.1.11")
		self.assertEqual(self.stored(), [{"name": "pc", "mac": PC, "ip": "192.168.1.10"}, {"name": "nas", "mac": NAS, "ip": "192.168.1.11"}])

	def test_reads_a_mac_written_in_another_way(self):
		self.write([{"name": "pc", "mac": "AA-BB-CC-DD-EE-01", "ip": "192.168.1.10"}])
		self.assertEqual(self.store.get(PC)["name"], "pc")

	def test_a_button_of_the_first_versions_finds_its_device(self):
		self.write([{"name": "pc", "mac": "AA.BB.CC.DD.EE.01", "ip": "192.168.1.10"}, {"name": "raro", "mac": "ZZ.BB.CC.DD.EE.01", "ip": "192.168.1.11"}])
		self.assertEqual(self.store.get("AA.BB.CC.DD.EE.01")["name"], "pc")
		self.assertEqual(self.store.get("ZZ.BB.CC.DD.EE.01")["name"], "raro", "la 0.9 aceptaba letras que no valen")

	def test_devices_that_share_a_mac_have_each_its_key(self):
		self.write([{"name": "pc", "mac": PC, "ip": "192.168.1.10"}, {"name": "copia", "mac": PC, "ip": "192.168.1.11"}])
		self.assertEqual([device["key"] for device in self.store.all()], [PC, f"{PC}/2"])
		self.store.update(f"{PC}/2", name="otro")
		self.assertEqual([device["name"] for device in self.stored()], ["pc", "otro"])
		self.store.remove(PC)
		self.assertEqual([device["name"] for device in self.stored()], ["otro"])

	def test_find_by_name(self):
		self.store.add("PC", PC, "192.168.1.10")
		self.store.add("pc", NAS, "192.168.1.11")
		self.assertEqual(self.store.find("pc")["mac"], NAS)
		self.store.remove(NAS)
		self.assertEqual(self.store.find("pc")["mac"], PC)
		self.assertIsNone(self.store.find("nas"))

	def test_update_sets_and_removes_fields(self):
		self.store.add("pc", PC, "192.168.1.10")
		self.store.update(PC, ssh="root@192.168.1.10", shutdown="poweroff")
		self.assertEqual(self.stored()[0]["ssh"], "root@192.168.1.10")
		self.store.update(PC, ssh=None, shutdown=None)
		self.assertEqual(self.stored(), [{"name": "pc", "mac": PC, "ip": "192.168.1.10"}])
		self.assertIsNone(self.store.update(NAS, name="x"))

	def test_unknown_fields_are_kept(self):
		self.write([{"name": "pc", "mac": PC, "ip": "192.168.1.10", "later": 1}])
		self.store.update(PC, name="otro")
		self.assertEqual(self.stored()[0]["later"], 1)

	def test_the_relay_follows_its_mac_and_goes_with_it(self):
		self.store.add("nas", NAS, "192.168.1.11")
		self.store.add("pc", PC, "192.168.20.10")
		self.store.update(PC, via=NAS)
		self.assertIsNone(relay_of(self.store.get(PC), self.store.all()), "sin SSH no puede")
		self.store.update(NAS, ssh="root@nas", mac="aa:bb:cc:dd:ee:03")
		self.assertEqual(relay_of(self.store.get(PC), self.store.all())["name"], "nas")
		self.store.remove("aa:bb:cc:dd:ee:03")
		self.assertNotIn("via", self.stored()[0])

	def test_an_unreadable_file_is_not_overwritten(self):
		for content in ("[{", '{"a": 1}', '[{"name": "pc"}]'):
			self.write(content)
			with self.assertRaises(Unreadable):
				self.store.add("pc", PC, "192.168.1.10")
			with open(self.path, encoding="utf-8") as handle:
				self.assertEqual(handle.read(), content)


if __name__ == "__main__":
	unittest.main()
