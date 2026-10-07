from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

ShortcutHandler = Callable[[], None]


class ShortcutIds:
    ALT_MODE = "SHORTCUT_ALT_MODE"
    ESC = "SHORTCUT_ESC"
    ESC_DOUBLE = "SHORTCUT_ESC_DOUBLE"
    ALT_ESC = "SHORTCUT_ALT_ESC"
    ALT_BACKSPACE = "SHORTCUT_ALT_BACKSPACE"
    ALT_LEFT = "SHORTCUT_ALT_LEFT"
    ALT_RIGHT = "SHORTCUT_ALT_RIGHT"
    ALT_ENTER = "SHORTCUT_ALT_ENTER"
    ALT_0 = "SHORTCUT_ALT_0"
    ALT_1 = "SHORTCUT_ALT_1"
    ALT_2 = "SHORTCUT_ALT_2"
    ALT_3 = "SHORTCUT_ALT_3"
    ALT_4 = "SHORTCUT_ALT_4"
    ALT_5 = "SHORTCUT_ALT_5"
    ALT_6 = "SHORTCUT_ALT_6"
    ALT_7 = "SHORTCUT_ALT_7"
    ALT_8 = "SHORTCUT_ALT_8"
    ALT_9 = "SHORTCUT_ALT_9"

    USER_NUMBER_IDS = (
        ALT_0, ALT_1, ALT_2, ALT_3, ALT_4,
        ALT_5, ALT_6, ALT_7, ALT_8, ALT_9,
    )


class FunctionIds:
    OS_NAVIGATION_MODE = "FUNC_OS_NAVIGATION_MODE"
    HOME = "FUNC_HOME"
    FORCE_EXIT_APP = "FUNC_FORCE_EXIT_APP"
    CANCEL_CURRENT_PROCESS = "FUNC_CANCEL_CURRENT_PROCESS"
    RESET_WINDOW = "FUNC_RESET_WINDOW"
    OS_SELECT_PREVIOUS = "FUNC_OS_SELECT_PREVIOUS"
    OS_SELECT_NEXT = "FUNC_OS_SELECT_NEXT"
    OS_EXECUTE_SELECTED = "FUNC_OS_EXECUTE_SELECTED"


@dataclass
class FunctionSpec:
    designation: str
    display_name: str
    handler: ShortcutHandler | None = None
    locked: bool = False


@dataclass
class ShortcutSpec:
    designation: str
    display_name: str
    function_designation: str | None = None
    locked: bool = False

    @property
    def active(self) -> bool:
        return self.function_designation is not None


class ShortcutRegistry:
    """Code-side source of truth for Echo shortcut assignments.

    Every predefined shortcut designation exists even when unassigned. A
    shortcut is active only when it points at a registered function
    designation. Locked built-ins use the same mechanism as future editable
    shortcuts, but their bindings cannot be changed.
    """

    def __init__(self) -> None:
        self.functions: dict[str, FunctionSpec] = {}
        self.shortcuts: dict[str, ShortcutSpec] = {}

    def register_function(
        self,
        designation: str,
        display_name: str,
        *,
        handler: ShortcutHandler | None = None,
        locked: bool = False,
    ) -> None:
        if designation in self.functions:
            raise ValueError(f"Function already registered: {designation}")
        self.functions[designation] = FunctionSpec(
            designation=designation,
            display_name=display_name,
            handler=handler,
            locked=locked,
        )

    def set_function_handler(self, designation: str, handler: ShortcutHandler) -> None:
        self.functions[designation].handler = handler

    def register_shortcut(
        self,
        designation: str,
        display_name: str,
        *,
        function_designation: str | None = None,
        locked: bool = False,
    ) -> None:
        if designation in self.shortcuts:
            raise ValueError(f"Shortcut already registered: {designation}")
        if function_designation is not None and function_designation not in self.functions:
            raise KeyError(function_designation)
        self.shortcuts[designation] = ShortcutSpec(
            designation=designation,
            display_name=display_name,
            function_designation=function_designation,
            locked=locked,
        )

    def assign(self, shortcut_designation: str, function_designation: str | None) -> None:
        shortcut = self.shortcuts[shortcut_designation]
        if shortcut.locked:
            raise PermissionError(f"Locked shortcut cannot be changed: {shortcut_designation}")

        if function_designation is None:
            shortcut.function_designation = None
            return

        function = self.functions[function_designation]
        if function.locked:
            raise PermissionError(
                f"Locked built-in function cannot be reassigned: {function_designation}"
            )

        # A shortcut-eligible function may occupy at most one editable shortcut.
        for other in self.shortcuts.values():
            if (
                not other.locked
                and other.designation != shortcut_designation
                and other.function_designation == function_designation
            ):
                other.function_designation = None

        shortcut.function_designation = function_designation

    def invoke_shortcut(self, shortcut_designation: str) -> bool:
        shortcut = self.shortcuts[shortcut_designation]
        if not shortcut.active:
            return False
        function = self.functions[shortcut.function_designation]
        if function.handler is None:
            return False
        function.handler()
        return True

    def function_assignment(self, function_designation: str) -> str | None:
        for shortcut in self.shortcuts.values():
            if shortcut.function_designation == function_designation:
                return shortcut.designation
        return None


def build_default_registry() -> ShortcutRegistry:
    registry = ShortcutRegistry()

    locked_functions = (
        (FunctionIds.OS_NAVIGATION_MODE, "OS navigation mode"),
        (FunctionIds.HOME, "Return home"),
        (FunctionIds.FORCE_EXIT_APP, "Force quit Echo"),
        (FunctionIds.CANCEL_CURRENT_PROCESS, "Cancel current process and return home"),
        (FunctionIds.RESET_WINDOW, "Reset window geometry"),
        (FunctionIds.OS_SELECT_PREVIOUS, "Select previous OS control"),
        (FunctionIds.OS_SELECT_NEXT, "Select next OS control"),
        (FunctionIds.OS_EXECUTE_SELECTED, "Execute selected OS control"),
    )
    for designation, name in locked_functions:
        registry.register_function(designation, name, locked=True)

    locked_shortcuts = (
        (ShortcutIds.ALT_MODE, "Hold Alt", FunctionIds.OS_NAVIGATION_MODE),
        (ShortcutIds.ESC, "Esc", FunctionIds.HOME),
        (ShortcutIds.ESC_DOUBLE, "Esc, Esc", FunctionIds.FORCE_EXIT_APP),
        (ShortcutIds.ALT_ESC, "Alt+Esc", FunctionIds.CANCEL_CURRENT_PROCESS),
        (ShortcutIds.ALT_BACKSPACE, "Alt+Backspace", FunctionIds.RESET_WINDOW),
        (ShortcutIds.ALT_LEFT, "Alt+Left", FunctionIds.OS_SELECT_PREVIOUS),
        (ShortcutIds.ALT_RIGHT, "Alt+Right", FunctionIds.OS_SELECT_NEXT),
        (ShortcutIds.ALT_ENTER, "Alt+Enter", FunctionIds.OS_EXECUTE_SELECTED),
    )
    for designation, name, function_id in locked_shortcuts:
        registry.register_shortcut(
            designation,
            name,
            function_designation=function_id,
            locked=True,
        )

    for number, designation in enumerate(ShortcutIds.USER_NUMBER_IDS):
        registry.register_shortcut(designation, f"Alt+{number}", locked=False)

    return registry
