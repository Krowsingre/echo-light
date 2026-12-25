"""The update controls in the window's bottom-right corner, and updating inside the card."""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QWidget

from . import updater
from .light_splash import SplashCard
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

    Installing always happens inside the card: the one Echo Light opens with, or,
    after UPDATE NOW, one that takes the window's place. The installer itself shows
    nothing but a copy of that card, until the new version's own card is up.

    window must offer update_message(text), update_blocked() (a job is running)
    and close_for_update().
    """

    LOOK_WAIT_MS = 3000  # how long opening waits to hear whether there is an update

    _checked = pyqtSignal(object)  # Release or None
    _progress = pyqtSignal(int)
    _downloaded = pyqtSignal(object, object)  # Release, installer Path
    _failed = pyqtSignal(str)

    def __init__(self, window: QWidget, data_dir: Path, version: str) -> None:
        super().__init__(window)
        self._window = window
        self._version = version
        self._folder = Path(data_dir) / "updates"
        self.settings = UpdateSettings(data_dir)
        self._busy = False
        self._card: SplashCard | None = None  # set while an update may be installed
        self._opened: Callable[[], None] | None = None  # set while Echo Light is opening
        self._version_coming = ""
        self._slow = False  # opening stopped waiting for this check

        self.button = UpdateButton(window)
        self.switch = LaunchSwitch(window)
        self.switch.setChecked(self.settings.update_on_launch)
        self.button.clicked.connect(self._clicked)
        self.switch.toggled.connect(self._toggled)
        self._checked.connect(self._on_checked)
        self._progress.connect(self._on_progress)
        self._downloaded.connect(self._on_downloaded)
        self._failed.connect(self._on_failed)

        self._look_timer = QTimer(self)
        self._look_timer.setSingleShot(True)
        self._look_timer.timeout.connect(self._stop_waiting)

        # What came of the update started last time, if there was one.
        installing = self.settings.installing
        self.just_updated = bool(installing) and not updater.is_newer(installing, version)
        self.update_did_not_take = bool(installing) and not self.just_updated
        if installing:
            self.settings.installing = ""
        saved = self.settings.available
        if saved and not updater.is_newer(saved.version, version):
            self.settings.available = None
        if not self.settings.available and not updater.remove_downloads(self._folder):
            # The installer that opened this version is still finishing.
            QTimer.singleShot(10_000, self._clean_up)
        self._rest()

    def _clean_up(self) -> None:
        if not self._busy and not self.settings.available:
            updater.remove_downloads(self._folder)

    # ---------- appearance ----------
    def place(self, width: int, height: int) -> None:
        right = width - 30
        self.button.setGeometry(right - UpdateButton.WIDTH, height - 50, UpdateButton.WIDTH, UpdateButton.HEIGHT)
        self.switch.setGeometry(right - LaunchSwitch.WIDTH, height - 78, LaunchSwitch.WIDTH, LaunchSwitch.HEIGHT)

    def set_visible(self, visible: bool) -> None:
        self.button.setVisible(visible)
        self.switch.setVisible(visible)

    def _show(self, label: str, enabled: bool) -> None:
        self.button.setText(label)
        self.button.setEnabled(enabled)
        self.button.update()

    def _rest(self) -> None:
        """Back to waiting for a click, offering the update if one is known."""
        self._busy = False
        self._show("UPDATE NOW" if self.settings.available else "CHECK FOR UPDATES", True)

    # ---------- actions ----------
    def _toggled(self, enabled: bool) -> None:
        self.settings.update_on_launch = enabled
        LOG.info("UPDATE_ON_LAUNCH enabled=%s", enabled)

    def _clicked(self) -> None:
        if self._busy:
            return
        if self.settings.available:
            if self._window.update_blocked():
                self._window.update_message("Finish or stop the current transcription, then update.")
                return
            if updater.other_instances():
                self._window.update_message("Close the other Echo Light window, then update.")
                return
            self._card = SplashCard(self._version, self._window.geometry())
            self._card.say("Looking for updates…", 0.04)
            self._card.show()
            self._window.hide()
        self._check()

    def look_while_opening(self, card: SplashCard, opened: Callable[[], None]) -> None:
        """Install a newer version while the opening card is up, or call opened()."""
        if not self.settings.update_on_launch or self.update_did_not_take or updater.other_instances():
            opened()
            return
        self._card = card
        self._opened = opened
        card.say("Looking for updates…", 0.3)
        self._look_timer.start(self.LOOK_WAIT_MS)
        self._check()

    def _stop_waiting(self) -> None:
        """GitHub is slow to answer: open now, and offer the update once it does."""
        LOG.info("UPDATE_CHECK_SLOW")
        self._slow = True
        self._give_up_card("")

    def _give_up_card(self, message: str) -> None:
        """No update is being installed after all: on to the window."""
        self._look_timer.stop()
        card, self._card = self._card, None
        opened, self._opened = self._opened, None
        if opened:
            card.say("Loading…", 0.6)
            opened()
        elif card:
            self._window.show()
            self._window.activateWindow()
            card.close()
            card.deleteLater()
        if message:
            self._window.update_message(message)

    def _run(self, work: Callable[[], None]) -> None:
        def guarded() -> None:
            try:
                try:
                    work()
                except UpdateError as exc:
                    LOG.warning("UPDATE_FAILED %s", exc, exc_info=True)
                    self._failed.emit(str(exc))
                except Exception:
                    LOG.exception("UPDATE_FAILED")
                    self._failed.emit("The update failed. See echo.log for details.")
            except RuntimeError:
                pass  # Echo Light closed while this was running
        # A daemon thread, so closing Echo Light never waits for the network.
        threading.Thread(target=guarded, name="echo-update", daemon=True).start()

    def _check(self) -> None:
        self._busy = True
        self._version_coming = ""
        self._slow = False
        self._show("CHECKING…", False)
        self._run(lambda: self._checked.emit(updater.find_update(self._version)))

    # ---------- results (GUI thread) ----------
    def _on_checked(self, release: Release | None) -> None:
        LOG.info("UPDATE_CHECKED current=%s found=%s", self._version, release.version if release else None)
        self._look_timer.stop()
        self.settings.available = release
        opening = self._opened is not None
        if self._card and release and not (opening and release.version == self.settings.auto_attempted):
            if opening:
                self.settings.auto_attempted = release.version
            self._version_coming = release.version
            self._on_progress(0)
            self._run(lambda: self._downloaded.emit(
                release, updater.download(release, self._folder, self._progress.emit)))
            return
        self._rest()
        message = (f"Echo Light v{release.version} is available." if release
                   else f"Echo Light is up to date. You have {self._version}.")
        self._give_up_card("" if opening or (self._slow and not release) else message)

    def _on_progress(self, percent: int) -> None:
        if self._card:
            self._card.say(f"Updating to {self._version_coming}… {percent}%", 0.9 * percent / 100.0)

    def _on_downloaded(self, release: Release, path: Path) -> None:
        self._card.say("Installing…", 0.95)
        try:
            picture = self._folder / "card.bmp"
            started = updater.start_installer(path, picture, self._card.save_picture(picture))
        except (UpdateError, OSError) as exc:
            LOG.exception("UPDATE_NOT_STARTED")
            self._on_failed(str(exc) if isinstance(exc, UpdateError) else "The update could not be started. Try again.")
            return
        LOG.info("UPDATE_INSTALLING version=%s", release.version)
        self.settings.installing = release.version
        self._hand_over(started, 300)

    def _hand_over(self, installer, tries: int) -> None:
        """Leave once the installer's copy of the card is up, so it never blinks away."""
        if updater.installer_card_shown():
            QTimer.singleShot(200, self._window.close_for_update)
        elif installer.poll() is not None or tries <= 0:
            self.settings.installing = ""
            self._on_failed("The update could not be installed. Try again.")
        else:
            QTimer.singleShot(100, lambda: self._hand_over(installer, tries - 1))

    def _on_failed(self, message: str) -> None:
        # When opening, not reaching GitHub just means no update this time.
        quiet = self._slow or (self._opened is not None and not self._version_coming)
        self._rest()
        self._give_up_card("" if quiet else message)
