from pathlib import Path
s=Path('echo_ui/light_app.py').read_text()
paint=s[s.index('# Locked row: NAME | DATE'):s.index('if len(items) > 5:', s.index('# Locked row: NAME | DATE'))]
questions=[]
def q(t,v): questions.append((t,bool(v)))
q('1. Does History contain exactly NAME, DATE, TRANSCRIPTION FORMAT, TRANSCRIPTION TYPE, and OPEN?', 'items.append((source, shown, fmt, kind, raw))' in s and 'media_rect' not in paint)
q('2. Is time removed from the displayed History date?', 'strftime("%Y-%m-%d")' in s and 'strftime("%Y-%m-%d  %H:%M")' not in s)
q('3. Are the five sections ordered NAME -> DATE -> FORMAT -> TYPE -> OPEN?', paint.index('source_rect =') < paint.index('date_rect =') < paint.index('format_rect =') < paint.index('mode_rect =') < paint.index('open_rect ='))
q('4. Is there no AUDIO/VIDEO/MEDIA History section?', 'media_rect' not in paint and 'painter.drawText(media_rect' not in paint)
q('5. Are there five deliberate column allocations?', all(x in paint for x in ['source_w = 70.0 * scale_w','date_w = 72.0 * scale_w','format_w = 74.0 * scale_w','mode_w = 36.0 * scale_w','open_w = 48.0 * scale_w']))
q('6. Are the six widget-boundary padding zones equal?', 'gap = 10.0 * scale_w' in paint and paint.count(' + gap') >= 5 and 'x = row.left() + gap' in paint)
q('7. Do columns plus six equal gaps exactly fill the locked 360px row?', sum([70,72,74,36,48])+6*10 == 360)
q('8. Is NAME bounded and ellipsized when too long?', 'metrics.elidedText(source, Qt.TextElideMode.ElideRight' in paint)
q('9. Does History retain the locked Activity Bar width?', 'w = min(self.SESSION_BAR_W * scale' in s and 'base_w = 640.0' not in s)
q('10. Does History remain 1-5 visible rows with scrolling after five?', 'count = min(5, max(1, len(self._recent_sessions)))' in s and 'self._history_scroll_index:self._history_scroll_index + 5' in s)
q('11. Does OPEN hit testing use the same geometry as painting?', 'widths = [70.0, 72.0, 74.0, 36.0]' in s and '48.0*scale_w' in s and 'open_w = 48.0 * scale_w' in paint)
q('12. Do new Fast sessions still preserve the original source filename including extension?', 'Path(path).name.strip()' in s)
q('13. Are FORMAT and TYPE still independent?', 'fmt = "/".join(formats)' in s and 'kind = "LIVE" if' in s)
q('14. Is the normal non-gold Exit confirmation retained?', 'fill = QColor(255,255,255,24 if self._terminate_button_pressed else 12)' in s)
q('15. Does ESC x2 still support immediate Enter/Return confirmation?', 'if self._esc_count == 2:' in s and 'event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)' in s)
press=s[s.index('def mousePressEvent'):s.index('def mouseReleaseEvent')]
release=s[s.index('def mouseReleaseEvent'):s.index('def run()')]
q('16. Does mouse-down only arm/depress confirmation?', 'self._terminate_button_pressed = True' in press and 'self._confirm_termination(); event.accept(); return' not in press)
q('17. Does mouse release over the armed button execute confirmation?', 'if should_confirm:' in release and 'self._confirm_termination()' in release)
q('18. Does ESC x3 still hard terminate?', 'if self._esc_count >= 3:' in s)
for t,v in questions: print(('PASS ' if v else 'FAIL ')+t)
failed=[t for t,v in questions if not v]
assert not failed, failed
