from pathlib import Path
src=Path('echo_ui/light_app.py').read_text(encoding='utf-8')
assert '_message_outside_press_global' in src
assert 'A true background click clears every message type' in src
assert 'drag only' in src
assert 'header_color = self.UBAR_SECONDARY_COLOR' in src
assert 'message_font.setPixelSize(9)' in src
assert 'painter.setFont(message_font); painter.setPen(self.UBAR_PRIMARY_COLOR)' in src
assert 'self._point_in_function_bar(pos)' in src
assert 'Expanded-only zoning' in src
print('Echo Light Update 6 validation: PASS')
