import unittest

import support
import chat
import rich_text


class RichTextTest(support.TestCase):
	def test_a_table_and_its_plain_form(self):
		text = "<h3>Hola</h3>\n" + rich_text.table([["IP", "<code>10.0.0.1</code>"], ["a & b", "x"]]).replace("a & b", "a &amp; b") + "\n<footer>fin</footer>"
		self.assertEqual(rich_text.to_plain(text), "<b>Hola</b>\nIP: <code>10.0.0.1</code>\na &amp; b: x\nfin")
		rich = rich_text.to_rich(text)
		self.assertIn("<table striped compact><tr><td>IP</td>", rich)
		self.assertNotIn("\n", rich)

	def test_line_breaks_and_paragraphs(self):
		self.assertEqual(rich_text.to_rich("a\nb\n\nc"), "<p>a<br>b</p><p>c</p>")

	def test_a_folded_list(self):
		text = rich_text.folded("Qué", rich_text.bullets(["uno", "dos"]))
		self.assertEqual(rich_text.to_rich(text), "<details><summary>Qué</summary><ul><li>uno</li><li>dos</li></ul></details>")
		self.assertEqual(rich_text.to_plain(text), "<b>Qué</b>\n• uno\n• dos")

	def test_pre_keeps_its_lines(self):
		self.assertEqual(rich_text.to_rich("<pre>a\n\nb</pre>"), "<pre>a\n\nb</pre>")

	def test_the_buttons_go_under_the_text(self):
		markup = chat.keyboard([chat.button("<PC>", "dev|1"), None], [chat.copy_button("IP", "10.0.0.1"), chat.button("Cerrar", "close", chat.RED)], None)
		self.assertEqual(chat.rich_html("hola", markup), '<p>hola</p><tg-button-row><tg-button type="callback_data" data="dev|1">&lt;PC&gt;</tg-button></tg-button-row>'
						'<tg-button-row><tg-button type="copy_text" text="10.0.0.1">IP</tg-button><tg-button type="callback_data" style="danger" data="close">Cerrar</tg-button></tg-button-row>')


if __name__ == "__main__":
	unittest.main()
