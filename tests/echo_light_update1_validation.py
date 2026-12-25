from pathlib import Path
root=Path(__file__).resolve().parents[1]
text=(root/'echo_ui'/'light_app.py').read_text(encoding='utf-8')
required=['echo, light = "ECHO", "LIGHT"','def _paint_brand_top_left(self, painter: QPainter)','def _paint_session_bar(self, painter: QPainter)','def _paint_empty_session_slots(self, painter: QPainter)','def _paint_session_header(self, painter: QPainter)']
for token in required: assert token in text, token
assert text.count('def _paint_session_bar(self, painter: QPainter)') == 1
assert '"TRANSCRIBER"' not in text
print('Echo Light Update 1 visual baseline validation: PASS')
