from pathlib import Path
s=Path("echo_ui/light_app.py").read_text(encoding="utf-8")
required=[
    'UBAR_SECONDARY_TEXT = "OR CLICK HERE TO BROWSE"',
    'self._activity_view = "history"',
    'def _available_activity_views',
    'views = ["history"]',
    'views.append("status")',
    'def _cycle_activity_view',
    'def _advance_activity_animation',
    'def _paint_chevron',
    '"LIVE" if name.lower().endswith("(live)") else "FAST"',
    'CONFIRM TERMINATION',
    'self._request_termination_confirmation(closing=False)',
]
missing=[x for x in required if x not in s]
assert not missing, missing
print("PASS echo_light_update2_validation (evolved Activity Bar architecture)")
