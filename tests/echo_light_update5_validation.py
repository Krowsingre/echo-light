from pathlib import Path
s=Path("echo_ui/light_app.py").read_text(encoding="utf-8")
required=[
 'def _message_activity_height',
 'header_font.setPixelSize(11)',
 'header_font.setWeight(QFont.Weight.Normal)',
 'header_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,1.45)',
 'content_font.setPixelSize(9)',
 'content_font.setWeight(QFont.Weight.Normal)',
 'content_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,1.2)',
 'painter.setPen(self.UBAR_SECONDARY_COLOR)',
 'self._point_in_function_bar(pos)',
 'self._cancel_confirmation()',
 'self._message_outside_press_global = event.globalPosition()',
 'def mouseReleaseEvent(self, event)',
 'abs(delta.x()) <= 4.0 and abs(delta.y()) <= 4.0',
 'self._validation_cancel_requested = True',
 'LIGHT_MEDIA_VERIFIED_IGNORED_AFTER_CANCEL',
 'or (self._validation_worker and self._validation_worker.isRunning())',
]
missing=[x for x in required if x not in s]
assert not missing, missing
# The approved collapsed height/surface remains unchanged.
assert 'ACTIVITY_COLLAPSED_H = 34.0' in s
assert 'self._session_surface.paint(painter, rect, self.SESSION_BAR_RADIUS)' in s
print('PASS echo_light_update5_validation')
