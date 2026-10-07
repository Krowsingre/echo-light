from pathlib import Path
root=Path(__file__).resolve().parents[1]
text=(root/'echo_ui'/'light_app.py').read_text(encoding='utf-8')
required=[
    'icon_src_w = 31.0',
    'self._esc_count += 1',
    'if self._esc_count >= 3:',
    'self._hard_exit_light()',
    'if self._esc_count == 2:',
    'self._request_termination_confirmation(closing=True)',
    'if self._transcribe_worker and self._transcribe_worker.isRunning():',
    'self._request_termination_confirmation(closing=False)',
    'CONFIRM CLOSE',
    'QDesktopServices.openUrl(QUrl.fromLocalFile(path))',
    'def _history_row_rects',
    'if not self._session_has_output(self._light_output_dir):',
    'self._activity_expanded = True',
    'MediaValidationWorker(QThread)',
]
for token in required:
    assert token in text, token
assert 'icon_src = QRectF(0, 0, 43' not in text
print('Echo Light Fast hardening validation: PASS')
