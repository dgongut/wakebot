"""Los textos del bot, en src/locale."""

import json
import os
import re

import config
import settings
from logger import warning

LANGUAGES = {"es": "Español", "en": "English"}
_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locale")
_ARGUMENT = re.compile(r"\$(\d+)")


def _load(language):
	with open(os.path.join(_FOLDER, f"{language}.json"), encoding="utf-8") as handle:
		return json.load(handle)


_TEXTS = {language: _load(language) for language in LANGUAGES}


def language():
	for candidate in (settings.get("language"), config.LANGUAGE):
		if candidate in LANGUAGES:
			return candidate
	return "es"


def get_text(key, *arguments):
	"""El texto con $1, $2… cambiados por los argumentos, todos a la vez: un
	nombre que lleve un $2 se queda como está"""
	text = _TEXTS[language()].get(key)
	if text is None:
		warning(f"Falta el texto «{key}» en {language()}.json")
		return key
	return _ARGUMENT.sub(lambda match: str(arguments[int(match.group(1)) - 1]) if int(match.group(1)) <= len(arguments) else match.group(0), text)
