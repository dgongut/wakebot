"""Los textos, y que el proyecto no se contradiga consigo mismo."""

import json
import os
import re
import unittest
from unittest import mock

import support
import config
import handlers
import i18n

SOURCES = os.path.join(support.ROOT, "src")


def read(*path):
	with open(os.path.join(support.ROOT, *path), encoding="utf-8") as handle:
		return handle.read()


class TextsTest(support.TestCase):
	def setUp(self):
		super().setUp()
		self.texts = {language: json.loads(read("src", "locale", f"{language}.json")) for language in i18n.LANGUAGES}
		self.code = "\n".join(read("src", name) for name in os.listdir(SOURCES) if name.endswith(".py"))

	def test_both_languages_have_the_same_ones(self):
		self.assertEqual(self.texts["es"].keys(), self.texts["en"].keys())
		for key, text in self.texts["es"].items():
			find = lambda pattern, where: sorted(re.findall(pattern, where))
			self.assertEqual(find(r"\$\d", text), find(r"\$\d", self.texts["en"][key]), key)
			self.assertEqual(find(r"</?\w+", text), find(r"</?\w+", self.texts["en"][key]), key)

	def test_every_text_in_the_code_exists_and_none_is_left_over(self):
		written = set(re.findall(r'"([a-z][a-z0-9_]+)"', self.code))
		# Los que se componen: button_{action}_yes, ssh_fail_{code}…
		pieces = [re.split(r"\{[^}]*\}", name) for name in re.findall(r'f"([a-z{][a-z0-9_{}\[\]\'.]*)"', self.code) if "{" in name]
		composed = [".+".join(map(re.escape, piece)) for piece in pieces if len("".join(piece)) >= 4]
		for key in re.findall(r'(?:get_text|_notice)\("(\w+)"', self.code):
			self.assertIn(key, self.texts["es"])
		for key in self.texts["es"]:
			self.assertTrue(key in written or any(re.fullmatch(pattern, key) for pattern in composed), f"{key} no se usa")

	def test_a_name_with_a_placeholder_stays_as_it_is(self):
		self.assertIn("<b>$2</b>", i18n.get_text("woken", "$2", "3 s"))

	def test_each_command_of_the_menu_works_and_says_what_it_does(self):
		for command in handlers.MENU:
			self.assertIn(command, handlers.COMMANDS)
			self.assertIn(f"menu_{command}", self.texts["es"])


class ConfigTest(support.TestCase):
	def test_the_filler_of_the_first_images_is_not_a_value(self):
		with mock.patch.dict(os.environ, {"X": "abc", "Y": " ", "Z": "-100"}):
			self.assertEqual([config._env(name, "nada") for name in ("X", "Y", "Z", "W")], ["nada", "nada", "-100", "nada"])


class ProjectTest(support.TestCase):
	def test_the_dockerfile_downloads_this_version(self):
		self.assertIn(f"ARG VERSION={config.VERSION}\n", read("Dockerfile"))

	def test_the_entrypoint_is_the_one_of_always(self):
		"""Al actualizar sin el compose se conserva la orden del contenedor antiguo"""
		for path in (("Dockerfile",), ("dev", "Dockerfile_local")):
			self.assertIn('ENTRYPOINT ["python3", "wakebot.py"]', read(*path))
			self.assertIn("WORKDIR /app\n", read(*path))
		self.assertTrue(os.path.exists(os.path.join(SOURCES, "wakebot.py")))
		self.assertEqual(os.path.basename(config.DEVICES_PATH), "devices")


if __name__ == "__main__":
	unittest.main()
