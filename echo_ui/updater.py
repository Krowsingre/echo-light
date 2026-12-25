"""Finding, downloading and starting Echo Light updates. No window code here.

Updates come from the project's GitHub Releases. Each release carries one installer,
INSTALLER_NAME. A newer release that was found but not installed is remembered in
settings.json, so the window can still offer it after a restart.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import psutil

LOG = logging.getLogger("echo.update")

LATEST_RELEASE_URL = "https://api.github.com/repos/Krowsingre/echo-light/releases/latest"
DOWNLOAD_PREFIX = "https://github.com/Krowsingre/echo-light/releases/download/"
INSTALLER_NAME = "Echo-Light-Setup.exe"
INSTALLER_CARD_TITLE = "Updating Echo Light"  # as in packaging/installer.iss
NETWORK_TIMEOUT_SECONDS = 20


class UpdateError(RuntimeError):
    """A problem worth showing to the user, in plain words."""


@dataclass(frozen=True)
class Release:
    version: str  # "0.0.8"
    url: str
    sha256: str


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = re.match(r"v?(\d+)\.(\d+)\.(\d+)(?!\d)", str(text).strip())
    return tuple(int(part) for part in match.groups()) if match else None


def is_newer(candidate: str, current: str) -> bool:
    new, old = parse_version(candidate), parse_version(current)
    return bool(new and old and new > old)


# ---------------------------------------------------------------- saved settings
class UpdateSettings:
    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / "settings.json"
        self._data: dict = {}
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self._data = loaded
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            LOG.exception("UPDATE_SETTINGS_UNREADABLE path=%s", self.path)

    def _set(self, key: str, value) -> None:
        self._data[key] = value
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
            os.replace(temp, self.path)
        except OSError:
            LOG.exception("UPDATE_SETTINGS_NOT_SAVED path=%s", self.path)

    @property
    def update_on_launch(self) -> bool:
        return self._data.get("update_on_launch") is not False

    @update_on_launch.setter
    def update_on_launch(self, enabled: bool) -> None:
        self._set("update_on_launch", bool(enabled))

    @property
    def available(self) -> Release | None:
        try:
            release = Release(**self._data["available"])
        except (KeyError, TypeError):
            return None
        return release if parse_version(release.version) else None

    @available.setter
    def available(self, release: Release | None) -> None:
        self._set("available", asdict(release) if release else None)

    @property
    def auto_attempted(self) -> str:
        """The version update on launch last tried. It tries each version once, so an
        update that does not take can never restart the app in a loop."""
        return str(self._data.get("auto_attempted") or "")

    @auto_attempted.setter
    def auto_attempted(self, version: str) -> None:
        self._set("auto_attempted", version)

    @property
    def installing(self) -> str:
        """The version whose installer was started, until Echo Light next opens."""
        return str(self._data.get("installing") or "")

    @installing.setter
    def installing(self, version: str) -> None:
        self._set("installing", version)


# ---------------------------------------------------------------- GitHub
def _open(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "Echo-Light"})
    return urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT_SECONDS)


def find_update(current_version: str) -> Release | None:
    """The latest release if it is newer than this version, else None."""
    try:
        with _open(LATEST_RELEASE_URL) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:  # nothing has been released yet
            return None
        raise UpdateError("GitHub could not be checked for updates. Try again later.") from exc
    except (OSError, ValueError) as exc:
        raise UpdateError("Could not reach GitHub. Check your internet connection.") from exc

    version = parse_version(data.get("tag_name", ""))
    if version is None or not is_newer(data["tag_name"], current_version):
        return None
    for item in data.get("assets", []):
        digest = str(item.get("digest") or "")
        url = str(item.get("browser_download_url") or "")
        if item.get("name") == INSTALLER_NAME and url.startswith(DOWNLOAD_PREFIX) and digest.startswith("sha256:"):
            return Release(".".join(map(str, version)), url, digest[len("sha256:"):].lower())
    LOG.warning("UPDATE_RELEASE_HAS_NO_INSTALLER tag=%s", data["tag_name"])
    return None


def _file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def download(release: Release, folder: Path, progress: Callable[[int], None]) -> Path:
    """Download the installer and check it against the SHA-256 GitHub published."""
    target = folder / f"Echo-Light-Setup-{release.version}.exe"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if target.is_file() and _file_sha256(target) == release.sha256:
            return target
        remove_downloads(folder)
        partial = target.with_suffix(".part")
        digest = hashlib.sha256()
        with _open(release.url) as response, partial.open("wb") as handle:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            shown = -1
            while block := response.read(256 * 1024):
                handle.write(block)
                digest.update(block)
                done += len(block)
                percent = min(100, done * 100 // total) if total else 0
                if percent != shown:
                    shown = percent
                    progress(percent)
        if digest.hexdigest() != release.sha256:
            partial.unlink(missing_ok=True)
            raise UpdateError("The update did not download correctly. Try again.")
        os.replace(partial, target)
        return target
    except OSError as exc:
        raise UpdateError("The update could not be downloaded. Try again.") from exc


def remove_downloads(folder: Path) -> bool:
    """Delete downloaded installers. False if one is still in use."""
    removed = True
    for path in [*folder.glob("Echo-Light-Setup-*"), *folder.glob("card.bmp")]:
        try:
            path.unlink()
        except OSError:
            LOG.info("UPDATE_DOWNLOAD_IN_USE path=%s", path)
            removed = False
    return removed


# ---------------------------------------------------------------- installing
def other_instances() -> int:
    """How many other copies of the installed Echo Light are open."""
    if not getattr(sys, "frozen", False):
        return 0
    me = psutil.Process()
    family = {me.pid, *(p.pid for p in me.parents()), *(p.pid for p in me.children(recursive=True))}
    count = 0
    for process in psutil.process_iter(["pid", "exe"]):
        exe = process.info["exe"]
        if exe and process.info["pid"] not in family and os.path.normcase(exe) == os.path.normcase(sys.executable):
            count += 1
    return count


def start_installer(path: Path, picture: Path, place: tuple[int, int, int]) -> subprocess.Popen:
    """Start the installer out of sight. It shows only the picture of the card, waits
    for Echo Light to close, and opens it again when it is done."""
    # The new version must not inherit this version's PyInstaller variables.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("_PYI")}
    x, y, radius = place
    try:
        return subprocess.Popen([str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH=1", f"/CARD={picture}",
                                 f"/CARDX={x}", f"/CARDY={y}", f"/CARDR={radius}"], env=env, close_fds=True)
    except OSError as exc:
        raise UpdateError("The update could not be started. Try again.") from exc


def installer_card_shown() -> bool:
    return bool(ctypes.windll.user32.FindWindowW(None, INSTALLER_CARD_TITLE))
