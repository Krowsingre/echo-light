"""The update controls in the window's bottom-right corner: a button and a switch."""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QWidget

from . import updater
from .updater import Release, UpdateError, UpdateSettings

LOG = logging.getLogger("echo.update")

GOLD = (184, 158, 103)
TEXT = QColor(240, 242, 240, 238)
TEXT_DIM = QColor(245, 245, 245, 150)


def _font() -> QFont:
    font = QFont("Segoe UI")
    font.setPixelSize(9)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
    return font


class _Control(QAbstractButton):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)


class UpdateButton(_Control):
    WIDTH, HEIGHT = 168, 24

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        lit = self.isEnabled() and self.underMouse()
        painter.setPen(QPen(QColor(*GOLD, 255 if lit else 135), 1.0))
        painter.setBrush(QColor(*GOLD, 255) if lit else QColor(255, 255, 255, 12))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        painter.setFont(_font())
        painter.setPen(TEXT if self.isEnabled() else TEXT_DIM)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


class LaunchSwitch(_Control):
    WIDTH, HEIGHT = 168, 20

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setText("UPDATE ON LAUNCH")

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        on = self.isChecked()
        track = QRectF(self.width() - 29.5, (self.height() - 14) / 2.0, 28, 14)
        painter.setPen(QPen(QColor(*GOLD, 255 if self.underMouse() else 135), 1.0))
        painter.setBrush(QColor(*GOLD, 210) if on else QColor(255, 255, 255, 12))
        painter.drawRoundedRect(track, 7, 7)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(TEXT if on else TEXT_DIM)
        x = track.right() - 7 if on else track.left() + 7
        painter.drawEllipse(QPointF(x, track.center().y()), 4.2, 4.2)
        painter.setFont(_font())
        painter.setPen(TEXT if on else TEXT_DIM)
        painter.drawText(QRectF(0, 0, track.left() - 8, self.height()),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.text())


class UpdateControls(QObject):
    """Owns the two controls and what they do.

    window must offer update_message(text), update_blocked() (a job is running),
    update_unattended() (nothing on screen would be interrupted) and close_for_update().
    """

    _checked = pyqtSignal(object)  # Release or None
    _progress = pyqtSignal(int)
    _ready = pyqtSignal(object, object)  # Release, installer Path
    _failed = pyqtSignal(str)

    def __init__(self, window: QWidget, data_dir: Path, version: str) -> None:
        super().__init__(window)
        self._window = window
        self._version = version
        self._folder = Path(data_dir) / "updates"
        self.settings = UpdateSettings(data_dir)
        self._busy = False
        self._launch = False  # the running check was started by update on launch

        self.button = UpdateButton(window)
        self.switch = LaunchSwitch(window)
        self.switch.setChecked(self.settings.update_on_launch)
        self.button.clicked.connect(self._clicked)
        self.switch.toggled.connect(self._toggled)
        self._checked.connect(self._on_checked)
        self._progress.connect(lambda percent: self._show(f"DOWNLOADING {percent}%"))
        self._ready.connect(self._on_ready)
        self._failed.connect(self._on_failed)

        saved = self.settings.available
        if saved and not updater.is_newer(saved.version, version):
            self.settings.available = None  # it has been installed since
            updater.remove_downloads(self._folder)
        self._rest()

    # ---------- appearance ----------
    def place(self, width: int, height: int) -> None:
        right = width - 30
        self.button.setGeometry(right - UpdateButton.WIDTH, height - 50, UpdateButton.WIDTH, UpdateButton.HEIGHT)
        self.switch.setGeometry(right - LaunchSwitch.WIDTH, height - 78, LaunchSwitch.WIDTH, LaunchSwitch.HEIGHT)

    def set_visible(self, visible: bool) -> None:
        self.button.setVisible(visible)
        self.switch.setVisible(visible)

    def _show(self, label: str) -> None:
        self.button.setText(label)
        self.button.update()

    def _rest(self) -> None:
        """Back to waiting for a click, offering the update if one is known."""
        self._busy = False
        self.button.setEnabled(True)
        self._show("UPDATE NOW" if self.settings.available else "CHECK FOR UPDATES")

    # ---------- actions ----------
    def _toggled(self, enabled: bool) -> None:
        self.settings.update_on_launch = enabled
        LOG.info("UPDATE_ON_LAUNCH enabled=%s", enabled)

    def _clicked(self) -> None:
        if self._busy:
            return
        if not self.settings.available:
            self._start(install=False, launch=False)
        elif self._can_install():
            self._start(install=True, launch=False)

    def check_on_launch(self) -> None:
        if self.settings.update_on_launch and not self._busy:
            self._start(install=True, launch=True)

    def _can_install(self) -> bool:
        if self._window.update_blocked():
            self._window.update_message("Finish or stop the current transcription, then update.")
            return False
        if updater.other_instances():
            self._window.update_message("Close the other Echo Light window, then update.")
            return False
        return True

    def _start(self, *, install: bool, launch: bool) -> None:
        self._busy = True
        self._launch = launch
        self.button.setEnabled(False)
        self._show("CHECKING…")
        # A daemon thread, so closing Echo Light never waits for the network.
        threading.Thread(target=self._work, args=(install, launch, self.settings.auto_attempted),
                         name="echo-update", daemon=True).start()

    def _work(self, install: bool, launch: bool, attempted: str) -> None:
        try:
            try:
                release = updater.find_update(self._version)
                self._checked.emit(release)
                if release and install and not (launch and release.version == attempted):
                    path = updater.download(release, self._folder, self._progress.emit)
                    self._ready.emit(release, path)
                else:
                    self._ready.emit(release, None)
            except UpdateError as exc:
                LOG.warning("UPDATE_FAILED %s", exc, exc_info=True)
                self._failed.emit(str(exc))
            except Exception:
                LOG.exception("UPDATE_FAILED")
                self._failed.emit("The update failed. See echo.log for details.")
        except RuntimeError:
            pass  # the window closed while this was running

    # ---------- results (GUI thread) ----------
    def _on_checked(self, release: Release | None) -> None:
        LOG.info("UPDATE_CHECKED current=%s found=%s", self._version, release.version if release else None)
        self.settings.available = release

    def _on_ready(self, release: Release | None, path: Path | None) -> None:
        self._rest()
        if path is None:
            if not self._launch:
                self._window.update_message(
                    f"Echo Light v{release.version} is available." if release
                    else f"Echo Light is up to date. You have {self._version}.")
            return
        if self._launch:
            # Never interrupt: if the user has started something, or switched this
            # off meanwhile, the button offers the update instead.
            if not (self.switch.isChecked() and self._window.update_unattended()) or updater.other_instances():
                LOG.info("UPDATE_ON_LAUNCH_DEFERRED version=%s", release.version)
                return
            self.settings.auto_attempted = release.version
        elif not self._can_install():
            return
        try:
            updater.start_installer(path)
        except UpdateError as exc:
            self._on_failed(str(exc))
            return
        LOG.info("UPDATE_INSTALLING version=%s", release.version)
        self._busy = True
        self.button.setEnabled(False)
        self._show("UPDATING…")
        self._window.close_for_update()

    def _on_failed(self, message: str) -> None:
        self._rest()
        if not self._launch:
            self._window.update_message(message)
