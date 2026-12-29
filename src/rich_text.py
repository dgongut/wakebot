"""El texto de los mensajes, aparte del bot para poder probarlo solo.

Cada texto se escribe una vez, con las etiquetas que Telegram solo tiene en los
mensajes ricos: <h3> el título de una pantalla, <ul> y <ol> listas, <table>,
<details> lo que se despliega y <footer> la letra pequeña. A su alrededor, un
salto de línea es un salto de línea, y una línea en blanco empieza un párrafo.

- to_rich da el HTML de un mensaje rico, donde un salto de línea no es nada
- to_plain da el mismo texto para uno normal, que no tiene ninguna de esas
  etiquetas: los títulos van en negrita y cada fila de una tabla es una línea

Lo que va dentro de las etiquetas ya es HTML: quien llama escapa los nombres.
Es el mismo sistema que usan docker-controller-bot, torrent-controller-bot y dropbot.
"""

import html
import re

TABLE_STYLE = "striped compact"

_BLOCK = re.compile(r"<(h[1-6]|ul|ol|table|details|pre|footer)\b[^>]*>(.*?)</\1>", re.DOTALL)
_DETAILS = re.compile(r"<details( open)?>\s*<summary>(.*?)</summary>(.*)</details>", re.DOTALL)
_ITEM = re.compile(r"<li>(.*?)</li>", re.DOTALL)
_ROW = re.compile(r"<tr>(.*?)</tr>", re.DOTALL)
_CELL = re.compile(r"<td\b[^>]*>(.*?)</td>", re.DOTALL)
_LAYOUT_BREAK = re.compile(r"\s*\n\s*(?=</?(?:ul|ol|li|table|tr|td)\b)|(?<=<ul>)\n|(?<=<ol>)\n|(?<=<table>)\n|(?<=<tr>)\n")


# ---------------------------------------------------------------------------
# ESCRIBIR
# ---------------------------------------------------------------------------

def bullets(items):
	return _list("ul", items)


def numbered(items):
	return _list("ol", items)


def _list(tag, items):
	lines = [f"<li>{item}</li>" for item in items]
	return "\n".join([f"<{tag}>", *lines, f"</{tag}>"]) if lines else ""


def table(rows):
	"""Una tabla: la primera celda dice qué es la fila"""
	lines = ["<table>"]
	for row in rows:
		lines.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>")
	return "\n".join(lines + ["</table>"]) if rows else ""


def folded(summary, body):
	return f"<details><summary>{summary}</summary>\n{body}\n</details>"


# ---------------------------------------------------------------------------
# LEER
# ---------------------------------------------------------------------------

def has_blocks(text):
	return bool(_BLOCK.search(text))


def without_tags(text):
	return html.unescape(re.sub(r"<[^>]*>", "", text))


def _split(text):
	"""El texto en orden, como (lo que hay antes de un bloque, el bloque o None)"""
	position = 0
	for match in _BLOCK.finditer(text):
		yield text[position:match.start()], match
		position = match.end()
	yield text[position:], None


def to_rich(text):
	parts = []
	for between, block in _split(text):
		parts += ["<p>" + paragraph.strip("\n").replace("\n", "<br>") + "</p>" for paragraph in re.split(r"\n{2,}", between) if paragraph.strip()]
		if block:
			parts.append(_rich_block(block))
	return "".join(parts)


def _rich_block(match):
	block, tag = match.group(0), match.group(1)
	if tag == "pre":
		return block
	if tag == "details":
		is_open, summary, body = _DETAILS.fullmatch(block).groups()
		return f"<details{is_open or ''}><summary>{summary}</summary>{to_rich(body)}</details>"
	if tag in ("ul", "ol", "table"):
		block = _LAYOUT_BREAK.sub("", block).replace("<table>", f"<table {TABLE_STYLE}>", 1)
	return block.replace("\n", "<br>")


def to_plain(text):
	plain = ""
	for between, block in _split(text):
		if plain and between and not plain.endswith("\n") and not between.startswith("\n"):
			plain += "\n"
		plain += between
		if block:
			plain += ("" if not plain or plain.endswith("\n") else "\n") + _plain_block(block)
	return re.sub(r"\n{3,}", "\n\n", plain).strip("\n")


def _plain_block(match):
	block, tag, inner = match.group(0), match.group(1), match.group(2)
	if tag == "pre":
		return block
	if tag == "footer":
		return inner
	if tag == "details":
		_is_open, summary, body = _DETAILS.fullmatch(block).groups()
		return f"{_bold(summary)}\n{to_plain(body)}"
	if tag in ("ul", "ol"):
		return "\n".join(f"{f'{number}.' if tag == 'ol' else '•'} {item}" for number, item in enumerate(_ITEM.findall(inner), 1))
	if tag == "table":
		rows = [_CELL.findall(row) for row in _ROW.findall(inner)]
		return "\n".join(f"{cells[0]}: {' · '.join(filter(None, cells[1:]))}" if any(cells[1:]) else cells[0] for cells in rows)
	return _bold(inner)


def _bold(text):
	return "<b>" + re.sub(r"</?b>", "", text) + "</b>"
