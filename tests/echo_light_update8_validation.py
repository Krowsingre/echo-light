from pathlib import Path
src=Path('echo_ui/light_app.py').read_text(encoding='utf-8')
assert 'if self._landing_open or self._landing_progress > 0.001:' in src
assert 'self._landing_outside_press_global' in src
assert 'not self._landing_rect().contains(event.position())' in src
assert 'abs(delta.x()) <= 4.0 and abs(delta.y()) <= 4.0' in src
assert 'self._close_light_landing()' in src
assert 'if self._light_file_browser is not None and self._landing_progress < 0.999:' in src
assert 'self._light_file_browser.hide()' in src
print('Echo Light Update 8 validation: PASS (current Landing/browser interaction)')
