from pathlib import Path
s=Path("echo_ui/light_app.py").read_text(encoding="utf-8")
required=[
 'self._activity_message = ""',
 'def _cancel_confirmation',
 'if self._terminate_confirmation_pending:',
 'if rect.contains(pos):',
 'self._message_outside_press_global = event.globalPosition()',
 'views = ["history"]',
 'views.append("status")',
 'self._activity_view = "message"',
 'self._dismiss_activity_message()',
 'self._activity_message = message',
 'Expanded-only zoning. The approved collapsed Activity Bar is unchanged.',
 'expand_enabled = current_has_content and not self._terminate_confirmation_pending',
 'rect.top()+6, 18, 11',
 'rect.top()+16, 18, 11',
]
for forbidden in ['self._activity_messages: list[str]', 'views.append("messages")', '"\n\n".join(self._activity_messages)']:
 assert forbidden not in s, forbidden
missing=[x for x in required if x not in s]
assert not missing, missing
print("PASS echo_light_update4_validation")
