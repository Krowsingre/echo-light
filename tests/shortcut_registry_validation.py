from echo_ui.shortcuts import FunctionIds, ShortcutIds, build_default_registry

registry = build_default_registry()

# Locked built-ins are present and active. Echo Light handles ESC itself, so the
# registry has no ESC shortcuts.
for shortcut_id in (
    ShortcutIds.ALT_MODE,
    ShortcutIds.ALT_BACKSPACE,
    ShortcutIds.ALT_LEFT,
    ShortcutIds.ALT_RIGHT,
    ShortcutIds.ALT_ENTER,
):
    spec = registry.shortcuts[shortcut_id]
    assert spec.locked
    assert spec.active

# Every Alt+number designation exists but is inactive by default.
for shortcut_id in ShortcutIds.USER_NUMBER_IDS:
    spec = registry.shortcuts[shortcut_id]
    assert not spec.locked
    assert not spec.active

# None deactivates an editable shortcut and moving a function enforces uniqueness.
registry.register_function("FUNC_TEST", "Test function")
registry.assign(ShortcutIds.ALT_1, "FUNC_TEST")
assert registry.shortcuts[ShortcutIds.ALT_1].active
registry.assign(ShortcutIds.ALT_2, "FUNC_TEST")
assert registry.shortcuts[ShortcutIds.ALT_1].function_designation is None
assert registry.shortcuts[ShortcutIds.ALT_2].function_designation == "FUNC_TEST"
registry.assign(ShortcutIds.ALT_2, None)
assert not registry.shortcuts[ShortcutIds.ALT_2].active

# Locked shortcut and locked function mappings cannot be repurposed.
try:
    registry.assign(ShortcutIds.ALT_BACKSPACE, None)
    raise AssertionError("locked shortcut was editable")
except PermissionError:
    pass
try:
    registry.assign(ShortcutIds.ALT_3, FunctionIds.HOME)
    raise AssertionError("locked function was reassignable")
except PermissionError:
    pass

print("shortcut registry validation: PASS")
