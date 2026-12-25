"""Permissive PyQt6 stand-in used only when PyQt6 is not installed, so the Echo Light
state-logic tests can still run. Nothing is painted; only pure-Python logic is exercised."""
import sys
import types


class _AnyMeta(type):
    def __getattr__(cls, name):
        return _Any

    def __or__(cls, other):
        return _Any

    __ror__ = __or__


class _Any(metaclass=_AnyMeta):
    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return _Any()

    def __getattr__(self, name):
        return _Any()

    def __or__(self, other):
        return _Any()

    __ror__ = __or__

    def __bool__(self):
        return False


def install():
    pkg = types.ModuleType("PyQt6")
    pkg.__path__ = []
    sys.modules["PyQt6"] = pkg
    for sub in ("QtCore", "QtGui", "QtWidgets"):
        mod = types.ModuleType(f"PyQt6.{sub}")
        mod.__getattr__ = lambda name: _Any
        sys.modules[f"PyQt6.{sub}"] = mod
        setattr(pkg, sub, mod)
