from pathlib import Path
src=Path('echo_ui/light_app.py').read_text(encoding='utf-8')
browser=Path('echo_ui/light_file_browser.py').read_text(encoding='utf-8')
assert 'QFileDialog.getOpenFileName' not in src
assert 'EchoLightFileBrowser' in src
assert 'self._ensure_light_file_browser()' in src
assert 'self._landing_rect().adjusted(14.0, 14.0, -14.0, -14.0)' in src
assert 'fileChosen.connect(self._light_browser_selected)' in src
assert 'cancelRequested.connect(self._close_light_landing)' in src
assert 'browser.show(); browser.raise_(); browser.setFocus()' in src
assert 'QFileSystemModel' in browser
print('Echo Light Update 7 validation: PASS (current custom-browser architecture)')
