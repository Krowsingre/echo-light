"""VERSION.txt, the package constant and the changelog must agree."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _package_version() -> str:
    text = (ROOT / "echo_ui" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^APP_VERSION = "([^"]+)"$', text, re.M)
    assert match, "APP_VERSION missing from echo_ui/__init__.py"
    return match.group(1)


def test_version_is_consistent():
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"v\d+\.\d+\.\d+ Alpha", version), version
    assert _package_version() == version, (_package_version(), version)
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {version}" in changelog, "CHANGELOG.md has no entry for the current version"


if __name__ == "__main__":
    test_version_is_consistent()
    print("version consistency: PASS")
    sys.exit(0)
