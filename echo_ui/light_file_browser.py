from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import QDir, QModelIndex, QPointF, QSortFilterProxyModel, QStandardPaths, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFileSystemModel, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QTreeView, QVBoxLayout,
    QWidget, QMenu,
)

MEDIA_EXTENSIONS = {
    ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma",
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".mpeg", ".mpg", ".ts",
}


def documents_dir() -> Path:
    """The Documents folder Explorer shows. Follows OneDrive and other redirection."""
    found = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(found) if found else Path.home() / "Documents"


class MediaProxy(QSortFilterProxyModel):
    """Show every folder, but only Echo-supported media files."""
    def filterAcceptsRow(self, row: int, parent: QModelIndex) -> bool:
        src = self.sourceModel()
        idx = src.index(row, 0, parent)
        if not idx.isValid():
            return False
        if src.isDir(idx):
            return True
        return Path(src.filePath(idx)).suffix.lower() in MEDIA_EXTENSIONS


class EchoNavButton(QPushButton):
    """Thin-line navigation glyphs derived from Echo's OS-bar X language."""
    def __init__(self, direction: str, parent=None):
        super().__init__(parent)
        self.direction = direction
        self.setObjectName("navButton")
        self.setFixedSize(28, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        alpha = 210 if self.isEnabled() else 62
        pen = QPen(QColor(201, 205, 202, alpha), 1.25)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        cx, cy = self.width()/2.0, self.height()/2.0
        if self.direction == "left":
            p.drawLine(QPointF(cx+2.5, cy-5), QPointF(cx-2.5, cy))
            p.drawLine(QPointF(cx-2.5, cy), QPointF(cx+2.5, cy+5))
        elif self.direction == "right":
            p.drawLine(QPointF(cx-2.5, cy-5), QPointF(cx+2.5, cy))
            p.drawLine(QPointF(cx+2.5, cy), QPointF(cx-2.5, cy+5))
        elif self.direction == "up":
            p.drawLine(QPointF(cx-5, cy+1), QPointF(cx, cy-4))
            p.drawLine(QPointF(cx, cy-4), QPointF(cx+5, cy+1))
            p.drawLine(QPointF(cx, cy-4), QPointF(cx, cy+6))
        elif self.direction == "down":
            p.drawLine(QPointF(cx-5, cy-2), QPointF(cx, cy+3))
            p.drawLine(QPointF(cx, cy+3), QPointF(cx+5, cy-2))
        p.end()


class EchoLightFileBrowser(QFrame):
    fileChosen = pyqtSignal(str)
    cancelRequested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("echoBrowser")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._history: list[str] = []
        self._history_pos = -1
        self._navigating_history = False

        self.model = QFileSystemModel(self)
        self.model.setFilter(QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot | QDir.Filter.Drives)
        self.model.setRootPath("")
        self.proxy = MediaProxy(self)
        self.proxy.setSourceModel(self.model)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        nav = QHBoxLayout(); nav.setSpacing(5)
        self.back = EchoNavButton("left"); self.forward = EchoNavButton("right"); self.up = EchoNavButton("up")
        self.path = QLineEdit(); self.path.setObjectName("pathBar"); self.path.setPlaceholderText("This PC")
        self.path_history = EchoNavButton("down"); self.path_history.setToolTip("Recent locations")
        self.search = QLineEdit(); self.search.setObjectName("searchBox"); self.search.setPlaceholderText("Search")
        self.search.setFixedWidth(190)
        nav.addWidget(self.back); nav.addWidget(self.forward); nav.addWidget(self.up); nav.addWidget(self.path, 1); nav.addWidget(self.path_history); nav.addWidget(self.search)
        root.addLayout(nav)

        tools = QHBoxLayout(); tools.setSpacing(12)
        org = QLabel("ORGANIZE"); org.setObjectName("toolLabel")
        nf = QLabel("NEW FOLDER"); nf.setObjectName("toolLabel")
        tools.addWidget(org); tools.addWidget(nf); tools.addStretch(1)
        root.addLayout(tools)

        body = QHBoxLayout(); body.setSpacing(8)
        self.sidebar = QListWidget(); self.sidebar.setObjectName("sidebar"); self.sidebar.setFixedWidth(154)
        body.addWidget(self.sidebar)
        self.view = QTreeView(); self.view.setObjectName("fileView"); self.view.setModel(self.proxy)
        self.view.setRootIsDecorated(False); self.view.setItemsExpandable(False); self.view.setSortingEnabled(True)
        self.view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setAlternatingRowColors(False); self.view.setUniformRowHeights(True)
        self.view.setColumnWidth(0, 330); self.view.setColumnWidth(1, 95); self.view.setColumnWidth(2, 145); self.view.setColumnWidth(3, 145)
        body.addWidget(self.view, 1); root.addLayout(body, 1)

        bottom = QHBoxLayout(); bottom.setSpacing(8)
        labels = QVBoxLayout(); labels.setSpacing(7)
        labels.addWidget(QLabel("File name:")); labels.addWidget(QLabel("Files of type:"))
        fields = QVBoxLayout(); fields.setSpacing(7)
        self.filename = QLineEdit(); self.filename.setObjectName("filename")
        self.filetype = QComboBox(); self.filetype.addItem("Media files (*.mp3 *.wav *.m4a *.aac *.flac *.ogg *.opus *.wma *.mp4 *.m4v *.mov *.avi *.mkv *.webm *.wmv *.mpeg *.mpg *.ts)")
        fields.addWidget(self.filename); fields.addWidget(self.filetype)
        actions = QVBoxLayout(); actions.setSpacing(7)
        self.open_btn = QPushButton("OPEN"); self.cancel_btn = QPushButton("CANCEL")
        self.open_btn.setObjectName("openButton"); self.cancel_btn.setObjectName("cancelButton")
        self.open_btn.setFixedWidth(96); self.cancel_btn.setFixedWidth(96)
        actions.addWidget(self.open_btn); actions.addWidget(self.cancel_btn)
        bottom.addLayout(labels); bottom.addLayout(fields, 1); bottom.addLayout(actions); root.addLayout(bottom)

        self._populate_sidebar()
        self.back.clicked.connect(self._go_back); self.forward.clicked.connect(self._go_forward); self.up.clicked.connect(self._go_up); self.path_history.clicked.connect(self._show_location_history)
        self.path.returnPressed.connect(lambda: self.navigate(self.path.text()))
        self.sidebar.itemActivated.connect(self._sidebar_activated)
        self.sidebar.itemClicked.connect(self._sidebar_activated)
        self.view.doubleClicked.connect(self._activate_index)
        self.view.selectionModel().selectionChanged.connect(self._selection_changed)
        self.open_btn.clicked.connect(self._open_selected)
        self.cancel_btn.clicked.connect(self.cancelRequested)
        self.search.textChanged.connect(self._search_changed)
        self._apply_style()
        self.navigate(str(Path.home()), record=True)

    def _populate_sidebar(self) -> None:
        home = Path.home()
        entries = [("HOME", home), ("DESKTOP", home / "Desktop"), ("DOCUMENTS", documents_dir()),
                   ("DOWNLOADS", home / "Downloads"), ("MUSIC", home / "Music"), ("PICTURES", home / "Pictures"),
                   ("VIDEOS", home / "Videos")]
        for label, p in entries:
            if p.exists():
                item = QListWidgetItem(self.model.fileIcon(self.model.index(str(p))), label)
                item.setData(Qt.ItemDataRole.UserRole, str(p)); self.sidebar.addItem(item)
        self.sidebar.addItem(QListWidgetItem("THIS PC"))
        self.sidebar.item(self.sidebar.count()-1).setData(Qt.ItemDataRole.UserRole, "")

    def navigate(self, path: str, record: bool = True) -> None:
        path = os.path.abspath(os.path.expanduser(path)) if path else ""
        src = self.model.index(path)
        if not src.isValid() and path:
            return
        self.view.setRootIndex(self.proxy.mapFromSource(src))
        self.path.setText(path or "This PC")
        self.filename.clear()
        if record and not self._navigating_history:
            if self._history_pos < len(self._history)-1:
                self._history = self._history[:self._history_pos+1]
            if not self._history or self._history[-1] != path:
                self._history.append(path); self._history_pos = len(self._history)-1
        self._update_nav()

    def _update_nav(self):
        self.back.setEnabled(self._history_pos > 0); self.forward.setEnabled(0 <= self._history_pos < len(self._history)-1)
        p = self.path.text(); self.up.setEnabled(bool(p and p != "This PC" and Path(p).parent != Path(p)))

    def _show_location_history(self):
        menu = QMenu(self)
        menu.setObjectName("locationMenu")
        seen = set()
        for p in reversed(self._history):
            label = p or "This PC"
            if label in seen:
                continue
            seen.add(label)
            action = menu.addAction(label)
            action.setData(p)
        if not menu.actions():
            return
        chosen = menu.exec(self.path_history.mapToGlobal(self.path_history.rect().bottomLeft()))
        if chosen is not None:
            self.navigate(chosen.data() or "")

    def _go_back(self):
        if self._history_pos > 0:
            self._history_pos -= 1; self._navigating_history = True; self.navigate(self._history[self._history_pos], False); self._navigating_history = False
    def _go_forward(self):
        if self._history_pos < len(self._history)-1:
            self._history_pos += 1; self._navigating_history = True; self.navigate(self._history[self._history_pos], False); self._navigating_history = False
    def _go_up(self):
        p = self.path.text()
        if p and p != "This PC": self.navigate(str(Path(p).parent))
    def _sidebar_activated(self, item): self.navigate(item.data(Qt.ItemDataRole.UserRole) or "")

    def _source_index(self, proxy_idx): return self.proxy.mapToSource(proxy_idx)
    def _activate_index(self, idx):
        src = self._source_index(idx); p = self.model.filePath(src)
        if self.model.isDir(src): self.navigate(p)
        elif Path(p).suffix.lower() in MEDIA_EXTENSIONS: self.fileChosen.emit(p)
    def _selection_changed(self, *_):
        rows = self.view.selectionModel().selectedRows()
        if not rows: self.filename.clear(); return
        src = self._source_index(rows[0]); self.filename.setText("" if self.model.isDir(src) else self.model.fileName(src))
    def _open_selected(self):
        rows = self.view.selectionModel().selectedRows()
        if not rows: return
        self._activate_index(rows[0])
    def _search_changed(self, text: str):
        # QFileSystemModel stays live; lightweight row hiding keeps search local and responsive.
        needle = text.strip().lower()
        root = self.view.rootIndex()
        for r in range(self.proxy.rowCount(root)):
            idx = self.proxy.index(r, 0, root)
            self.view.setRowHidden(r, root, bool(needle and needle not in str(idx.data()).lower()))

    def _apply_style(self):
        # Reuse Echo Light's established neutral glass palette. The browser is
        # transparent over the Landing workspace; child regions are only half-raised.
        self.setStyleSheet(r"""
        QFrame#echoBrowser { background:transparent; border:0; color:rgba(240,242,240,238); }
        QLabel { color:rgba(245,245,245,150); font: 9px "Segoe UI"; background:transparent; }
        QLabel#toolLabel { color:rgba(177,182,179,175); font: 8px "Segoe UI"; letter-spacing:1px; }
        QPushButton#navButton { background:rgba(255,255,255,3); border:1px solid rgba(168,176,174,18); border-radius:5px; }
        QPushButton#navButton:hover { background:rgba(255,255,255,12); border-color:rgba(184,158,103,92); }
        QLineEdit, QComboBox { background:rgba(12,16,16,112); color:rgba(240,242,240,225); border:1px solid rgba(168,176,174,38); border-top-color:rgba(220,224,221,32); border-radius:5px; padding:4px 8px; selection-background-color:rgba(184,158,103,150); selection-color:white; }
        QLineEdit#pathBar, QLineEdit#searchBox { min-height:20px; }
        QListWidget#sidebar, QTreeView#fileView { background:rgba(9,13,13,104); color:rgba(220,220,214,220); border:1px solid rgba(168,176,174,32); border-top-color:rgba(220,224,221,36); border-radius:7px; outline:0; }
        QListWidget#sidebar::item { height:27px; padding-left:6px; border-radius:4px; }
        QListWidget#sidebar::item:selected { background:rgba(184,158,103,64); color:white; border-left:2px solid rgba(184,158,103,210); }
        QListWidget#sidebar::item:hover { background:rgba(255,255,255,10); }
        QTreeView#fileView::item { height:25px; border-bottom:1px solid rgba(168,176,174,18); }
        QTreeView#fileView::item:selected { background:rgba(184,158,103,58); color:white; border:1px solid rgba(184,158,103,135); }
        QHeaderView::section { background:rgba(14,18,18,150); color:rgba(177,182,179,190); border:0; border-right:1px solid rgba(168,176,174,22); border-bottom:1px solid rgba(168,176,174,30); padding:6px; font: 9px "Segoe UI"; }
        QPushButton#openButton, QPushButton#cancelButton { min-height:25px; border-radius:5px; border:1px solid rgba(168,176,174,44); color:rgba(240,242,240,225); background:rgba(255,255,255,8); }
        QPushButton#openButton { border-color:rgba(184,158,103,125); background:rgba(184,158,103,30); }
        QPushButton#openButton:hover, QPushButton#cancelButton:hover { background:rgba(255,255,255,15); }
        QScrollBar:vertical { background:rgba(0,0,0,20); width:9px; margin:0; }
        QScrollBar::handle:vertical { background:rgba(177,182,179,72); min-height:28px; border-radius:4px; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
        QMenu#locationMenu { background:rgb(24,28,29); color:rgb(220,220,214); border:1px solid rgba(168,176,174,50); }
        QMenu#locationMenu::item:selected { background:rgba(184,158,103,58); color:white; }
        """)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        # Preserve the concept proportions while allowing the useful file area to grow.
        w = self.width()
        self.sidebar.setFixedWidth(max(150, min(220, round(w * 0.155))))
        self.search.setFixedWidth(max(150, min(260, round(w * 0.19))))
        usable = max(420, w - self.sidebar.width() - 80)
        self.view.setColumnWidth(0, max(260, round(usable * 0.43)))
        self.view.setColumnWidth(1, max(80, round(usable * 0.12)))
        self.view.setColumnWidth(2, max(120, round(usable * 0.20)))
        self.view.setColumnWidth(3, max(130, round(usable * 0.22)))
