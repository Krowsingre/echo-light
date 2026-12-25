from pathlib import Path
s=Path('echo_ui/light_app.py').read_text()
paint=s[s.index('# Locked row: NAME | DATE'):s.index('if len(items) > 5:', s.index('# Locked row: NAME | DATE'))]
assert 'items.append((source, shown, fmt, kind, raw))' in s
assert 'strftime("%Y-%m-%d")' in s
assert 'media_rect' not in paint and 'media_type' not in paint
assert paint.index('source_rect =') < paint.index('date_rect =') < paint.index('format_rect =') < paint.index('mode_rect =') < paint.index('open_rect =')
for token in ['gap = 10.0 * scale_w','source_w = 70.0 * scale_w','date_w = 72.0 * scale_w','format_w = 74.0 * scale_w','mode_w = 36.0 * scale_w','open_w = 48.0 * scale_w']:
    assert token in s, token
assert sum([70,72,74,36,48]) + 6*10 == 360
assert 'metrics.elidedText(source, Qt.TextElideMode.ElideRight' in s
assert 'widths = [70.0, 72.0, 74.0, 36.0]' in s
assert 'open_rect = QRectF(x, row.top()+5, 48.0*scale_w, 22.0)' in s
assert 'w = min(self.SESSION_BAR_W * scale' in s
assert 'count = min(5, max(1, len(self._recent_sessions)))' in s
assert 'self._history_scroll_index:self._history_scroll_index + 5' in s
# Exit confirmation regression
assert 'fill = QColor(255,255,255,24 if self._terminate_button_pressed else 12)' in s
assert 'event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)' in s
press=s[s.index('def mousePressEvent'):s.index('def mouseReleaseEvent')]
release=s[s.index('def mouseReleaseEvent'):s.index('def run()')]
assert 'self._terminate_button_pressed = True' in press
assert 'self._confirm_termination(); event.accept(); return' not in press
assert 'if should_confirm:' in release and 'self._confirm_termination()' in release
assert 'if self._esc_count >= 3:' in s and 'if self._esc_count == 2:' in s
print('Echo Light Update 25 requirement audit: PASS')
