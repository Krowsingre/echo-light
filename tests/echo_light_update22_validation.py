from pathlib import Path
src=Path('echo_ui/light_app.py').read_text(encoding='utf-8')
checks={
 'history_locked_width': 'w = min(self.SESSION_BAR_W * scale' in src and 'base_w = 640.0' not in src,
 'equal_padding': 'gap = 10.0 * scale_w' in src and sum([70,72,74,36,48])+6*10==360,
 'source_elision': 'metrics.elidedText(source' in src,
 'history_fields': all(x in src for x in ['source_rect','date_rect','format_rect','mode_rect','"OPEN"']),
 'press_arms_only': 'self._terminate_button_pressed = True' in src,
 'release_confirms': 'if should_confirm:' in src and 'self._confirm_termination()' in src[src.find('def mouseReleaseEvent'):],
 'no_press_confirm': 'self._confirm_termination(); event.accept(); return' not in src[src.find('def mousePressEvent'):src.find('def mouseReleaseEvent')],
 'enter_confirms': 'event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)' in src,
 'normal_confirm_fill': 'fill = QColor(255,255,255,24 if self._terminate_button_pressed else 12)' in src,
 'dynamic_5_cap': 'count = min(5, max(1, len(self._recent_sessions)))' in src,
}
failed=[k for k,v in checks.items() if not v]
assert not failed, failed
print('UPDATE22_REGRESSION_VALIDATION_OK', checks)
