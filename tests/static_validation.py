from pathlib import Path
import ast
import hashlib
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "echo_ui" / "app.py"
ASSETS = ROOT / "assets"
text = APP.read_text(encoding="utf-8")
ast.parse(text)

# CText 3 still excludes unrequested application controls and fake content.
for token in ["FunctionPanel", "SessionPanel", "START LISTENING"]:
    assert token not in text, token

# No hard clipping mask. Landing 1 adds the microphone as the fourth click action.
assert "setMask(" not in text
assert "QRegion" not in text
assert text.count(".clicked.connect(") == 4
assert "self._mic_button.clicked.connect(self._open_live_transcription_landing)" in text
assert "def _open_transcription_landing" in text
assert "self._open_transcription_landing()" in text

# Interaction contract.
for name in [
    "window_minimize_hover.png",
    "window_maximize_hover.png",
    "window_close_hover.png",
    "window_restore.png",
    "window_restore_hover.png",
]:
    assert name in text
assert "0.055" in text
assert "1.25" in text
assert "setDuration(105)" in text

# Default geometry and aspect-locked resizing.
assert "INITIAL_W = 1093" in text
assert "INITIAL_H = 622" in text
assert "ASPECT = BASE_W / BASE_H" in text
assert "_aspect_resize_geometry" in text
assert "startSystemResize" not in text
assert "self.setGeometry(self._aspect_resize_geometry(delta))" in text
assert "Alt+Backspace" in text
assert "_reset_default_geometry" in text

# OS glyphs remain fixed-size while spacing responds safely.
assert "QSize(22, 12)" in text
assert text.count("QSize(22, 22)") >= 2
assert "DEFAULT_GAP_MIN_TO_MAX = 28.5" in text
assert "DEFAULT_GAP_MAX_TO_CLOSE = 28.0" in text
assert "_spacing_factor" in text
assert "max(0.90, min(1.20" in text
assert "CONTROL_CENTER_Y = 24.5" in text

# Maximized/full-screen corners must be truly square.
assert "background_square.png" in text
assert "_DWMWA_WINDOW_CORNER_PREFERENCE = 33" in text
assert "_DWMWCP_DONOTROUND = 1" in text
assert "DwmSetWindowAttribute" in text
assert "self._background_square" in text
assert "self.isMaximized() or self.isFullScreen()" in text


# Native Windows frame/shadow must be explicitly suppressed.
assert "_DWMWA_NCRENDERING_POLICY = 2" in text
assert "_DWMNCRP_DISABLED = 1" in text
assert "_DWMWA_BORDER_COLOR = 34" in text
assert "_DWMWA_COLOR_NONE = 0xFFFFFFFE" in text
assert "NoDropShadowWindowHint" in text
assert "DWMNCRP_DISABLED" in text or "_DWMNCRP_DISABLED" in text

# Every OS state uses a separate transparent image asset.
required = [
    "window_minimize.png",
    "window_minimize_hover.png",
    "window_maximize.png",
    "window_maximize_hover.png",
    "window_restore.png",
    "window_restore_hover.png",
    "window_close.png",
    "window_close_hover.png",
]
for name in required:
    p = ASSETS / name
    assert p.exists(), name
    im = Image.open(p).convert("RGBA")
    assert im.getextrema()[3][0] == 0, f"{name} lacks transparency"

# Approved restored-mode background remains byte-for-byte unchanged.
expected = (ROOT / "APPROVED_BACKGROUND.sha256").read_text(encoding="utf-8").strip().split()[0]
actual = hashlib.sha256((ASSETS / "background.png").read_bytes()).hexdigest()
assert actual == expected, (expected, actual)

# Square maximize asset must be fully opaque and same dimensions as approved background.
base = Image.open(ASSETS / "background.png").convert("RGBA")
square = Image.open(ASSETS / "background_square.png").convert("RGBA")
assert square.size == base.size
assert square.getextrema()[3] == (255, 255)


# OSBar 10 rendering is retained and the approved position is a shared group translation.
assert "QSize(22, 12)" in text
assert "OS_GROUP_OFFSET_X = -6" in text
assert "OS_GROUP_OFFSET_Y = 6" in text
assert "min_center_x - hit_w / 2 + dx" in text
assert "max_center_x - hit_w / 2 + dx" in text
assert "close_center_x - hit_w / 2 + dx" in text
assert "set_device_y_snap(True)" in text

# Shortcut backend is internal only; no shortcut-management GUI is introduced.
assert "build_default_registry" in text
assert "eventFilter" in text
assert "ESC_DOUBLE_TAP_SECONDS = 0.35" in text
assert "app.installEventFilter(window)" in text


# Top-left brand uses the pre-rendered asset from the approved v16 preview path.
brand = Image.open(ASSETS / "brand_top_left.png").convert("RGBA")
assert brand.size == (180, 31), brand.size
assert brand.getextrema()[3][0] == 0
assert "BRAND_LEFT_INSET = 20" in text
assert "BRAND_TOP_INSET = 18" in text
assert "BRAND_DISPLAY_W = 180" in text
assert "BRAND_DISPLAY_H = 31" in text
assert "BRAND_BASELINE_WINDOW_W = 690" in text
assert "BRAND_MAX_SCALE = 1.18" in text
assert "def _brand_scale_factor" in text
assert "def _brand_target_rect" in text
assert "self.width() <= self.BRAND_BASELINE_WINDOW_W" in text
assert "self.BRAND_LEFT_INSET" in text
assert "self.BRAND_TOP_INSET" in text
assert "self._brand_top_left" in text

print("static validation: PASS")


# OSBar 23 native physical-pixel brand path.
brand_master = Image.open(ASSETS / "brand_top_left_master.png").convert("RGBA")
assert brand_master.size == (1917, 326), brand_master.size
assert ImageChops.difference(
    brand_master.resize((180, 31), Image.Resampling.LANCZOS),
    Image.open(ASSETS / "brand_top_left.png").convert("RGBA"),
).getbbox() is None
assert "def _brand_native_pixmap" in text
assert "brand_variants/" in text
assert "pixmap.setDevicePixelRatio(dpr)" in text


# OSBar 24: every responsive brand size, including 180x31, uses native-DPI rendering.
assert "brand render_mode=native_physical_all_sizes" in text
assert "Preserve the user's approved smaller-window rendering byte-for-byte" not in text
assert "if (logical_w, logical_h) == (self.BRAND_DISPLAY_W, self.BRAND_DISPLAY_H):" not in text
assert "pixmap = self._brand_native_pixmap(logical_w, logical_h, dpr)" in text

# FBar 2: approved-concept structural surface only.
assert "FUNCTION_BAR_W = 360" in text
assert "FUNCTION_BAR_H = 240" in text
assert "FUNCTION_BAR_TOP = 156" in text
assert "FUNCTION_BAR_RADIUS = 13.0" in text
assert "def _function_bar_rect" in text
assert "def _paint_function_bar" in text
assert text.count("self._paint_function_bar(painter)") == 2
assert "QLinearGradient" in text
assert "class GlassPanelSurface" in text
assert "QPen(self._gradient(rect, self._edge_stops), 1.0)" in text

# CText 3 preserves the requested identity/session heading and adds only the approved divider/spacing refinement.
for token in ["START LISTENING", "DROP AUDIO"]:
    assert token not in text, token
for token in ["RECENT SESSIONS", "CAPTURE EVERY WORD", 'echo = "ECHO"', 'transcriber = "TRANSCRIBER"']:
    assert token in text, token
assert "def _paint_center_identity" in text
assert "def _paint_session_header" in text
assert text.count("self._paint_center_identity(painter)") == 2
assert text.count("self._paint_session_header(painter)") == 2
assert "CENTER_TITLE_BASELINE_Y = 92.0" in text
assert "CENTER_SUBTITLE_BASELINE_Y = 115.0" in text
assert "CENTER_DIVIDER_Y = 135.0" in text
assert "CENTER_DIVIDER_W = 27.0" in text
assert "QColor(184, 158, 103, 225)" in text
assert "Qt.PenCapStyle.FlatCap" in text

# FBar 3: blank session bar uses the same reusable surface type.
assert "SESSION_BAR_W = 360" in text
assert "SESSION_BAR_ZERO_H = 142" in text
assert "SESSION_BAR_THREE_ROW_H = 142" in text
assert "SESSION_BAR_TOP = 407" in text
assert "SESSION_BAR_RADIUS = 13.0" in text
assert "def _session_bar_rect" in text
assert "def _paint_session_bar" in text
assert text.count("self._paint_session_bar(painter)") == 2
assert "self._function_surface = GlassPanelSurface(" in text
assert "self._session_surface = GlassPanelSurface(" in text
assert "self.SESSION_BAR_TOP" in text
assert "panel_h = self.SESSION_BAR_ZERO_H if height is None else float(height)" in text

# FBar 4 historical session opacity lock remains valid; function material was
# intentionally superseded by FBF 7's intrinsic gradient.
assert "(1.00, (18, 22, 23, 238))" in text

# FBar 5 baseline: session bar remains permanently top-anchored.
assert "SESSION_BAR_TOP = 407" in text
assert "SESSION_BAR_BOTTOM" not in text
assert "self.SESSION_BAR_TOP," in text
assert "only the bottom edge extends or" in text

# CText 3: center TRANSCRIBER tone matches the muted OSBar TRANSCRIBER/icon language.
assert "title_font, QColor(245, 245, 245, 120), tracking," in text
# View All is present from zero sessions, disabled while empty, and shares divider gold when enabled.
assert 'view_text = "View All  →"' in text
assert "if len(self._recent_sessions) > 3:" in text
assert "SESSION_VIEW_ALL_DISABLED" not in text
assert "SESSION_VIEW_ALL_ENABLED = QColor(184, 158, 103, 225)" in text
assert "divider_pen = QPen(QColor(184, 158, 103, 225))" in text

# Mic 12: button-only refinement; Mic 3 ring geometry remains locked for this pass.
assert "class MicButton(QAbstractButton)" in text
assert "MIC_BUTTON_SIZE = 104" in text
assert "MIC_CENTER_OFFSET_Y = 84.0" in text
assert "MIC_RING_DIAMETERS = (124.0, 158.0, 198.0, 242.0)" in text
assert "MIC_RING_ALPHAS = (45, 29, 17, 8)" in text
assert "def _paint_mic_waves" in text
assert "def _position_mic_button" in text
assert "self._mic_button = MicButton(self)" in text
assert text.count("self._paint_mic_waves(painter)") == 2

# Sbar 2: upload bar remains temporarily hidden while Recent Sessions is developed.
assert text.count("self._paint_upload_bar(painter)") == 0
assert "SESSION_SLOT_LEFT_RIGHT_INSET = 16.0" in text
assert "SESSION_SLOT_TOP = 31.0" in text
assert "SESSION_SLOT_BOTTOM = 8.0" in text
assert "SESSION_ROW_DIVIDER_COLOR" in text
assert "def _paint_empty_session_slots" in text
assert "circular pause placeholders" in text
assert 'painter.drawText(QPointF(left + 23.0, baseline), "...")' in text
assert text.count("self._paint_empty_session_slots(painter)") == 2

# FBF 8: function RGB gradient runs top-to-bottom; top half stays opaque and only
# the lower half gains a subtle transparency ramp. Background dragging remains global.
assert "(0.00, (82, 91, 90, 255))" in text
assert "(0.50, (27, 35, 34, 255))" in text
assert "(0.55, (25, 30, 31, 252))" in text
assert "(1.00, (29, 33, 33, 225))" in text
assert "if event.position().y() <= self.TITLE_ZONE_H" not in text
assert "every non-interactive part of the Echo surface is a window-drag" in text

# Ubar 4: text-only function-surface import cue.
assert 'UBAR_PRIMARY_TEXT = "DRAG & DROP MEDIA HERE"' in text
assert 'UBAR_SECONDARY_TEXT = "OR CLICK FOR MORE OPTIONS"' in text
assert 'UBAR_PRIMARY_COLOR = QColor(240, 242, 240, 238)' in text
assert 'UBAR_SECONDARY_COLOR = QColor(245, 245, 245, 120)' in text
assert 'primary_font.setWeight(QFont.Weight.Normal)' in text
assert 'secondary_font.setPixelSize(9)' in text
assert 'painter.drawArc(cue' not in text
assert text.count('self._paint_ubar_prompt(painter)') == 2

# Landing 7 rebuilt reference-driven checks.
assert 'LANDING_REFERENCE_W = 1672.0' in text
assert 'LANDING_REFERENCE_H = 941.0' in text
assert 'LANDING_SHELL_MARGIN_RATIO = 36.0 / 1672.0' in text
assert 'LANDING_RADIUS_RATIO = 45.0 / 1672.0' in text
assert 'top = float(self.FUNCTION_BAR_TOP)' in text
assert 'self._landing_workspace_reference = QPixmap(asset("landing_workspace_reference.png"))' in text
assert 'painter.drawPixmap(rect, self._landing_workspace_reference, source)' in text
assert 'Landing 7 rebuilt: open approved blank workspace' in text
assert 'Landing 7 rebuilt: retract workspace to function bar' in text
assert 'QRadialGradient(center' not in text[text.find('def _paint_function_bar'):text.find('def _paint_mic_rings')]
print("Static validation passed.")

# Tpage 4: expanded landing workspace must never initiate window dragging.
assert "the expanded landing workspace is an interactive application" in text
assert "self._landing_rect().contains(event.position())" in text
# Tabs 3: approved geometry remains locked; each tab uses its exact local Echo background.
assert 'def _outline_section_rects(self)' in text
assert 'tabs_h = 42.0' in text
assert 'info_h = 48.0' in text
assert '"source": source' in text
assert '"output": output' in text
assert '"transcript": transcript' in text
assert '"options": options' in text
assert 'self._paint_outline_sections(painter)' in text
assert 'Tabs 3: line-under tabs occupy the locked Outline 5 rectangles.' in text
assert 'Route Tabs 4 navigation while preserving the landing drag guard.' in text
assert '("tab_1", "TRANSCRIPTION", "transcription")' in text
assert '("tab_2", "LIVE TRANSCRIPTION", "live")' in text
assert '("tab_3", "HISTORY", "history")' in text
assert '("tab_4", "EXIT", None)' in text
assert 'active_gold = QColor(194, 169, 105, 220)' in text
assert 'line_y = rect.bottom() - 4.0' in text
assert 'tabs_band_bottom = rects["tabs"].bottom() + 8.0' not in text
assert 'painter.drawPixmap(band, self._background_square, source)' not in text
assert 'painter.drawPixmap(rect, self._background_square, source)' in text
assert 'rect.top() * bg_h / win_h' in text
assert 'Raised treatment without tinting/replacing the tab background.' in text
assert 'self._landing_rect().contains(point)' in text

assert 'edge_pad = 12.0' in text
assert 'def _transcript_section_path(self)' in text
assert 'def _options_section_path(self)' in text
assert 'self._landing_radius() - inset' in text
assert 'self._paint_transcript_section(painter)' in text
assert 'self._paint_options_section(painter)' in text
assert 'for key, title in (("source", "SOURCE"), ("output", "SAVE TO")):' in text
assert 'self._paint_transcription_function_layer(painter, rect)' in text

# Tabs 3 preserves approved tab proportions and corner treatment.
assert 'tab_content_w = tabs.width() - (3.0 * tab_gap)' in text
assert 'tab_unit = tab_content_w / (3.0 + (1.0 / 3.0))' in text
assert 'tab_gap = gap' in text
assert '"tab_1": tab_1' in text
assert '"tab_4": tab_4' in text
assert 'def _tab_section_path(self, key: str)' in text
assert 'def _paint_tab_sections(self, painter: QPainter)' in text
assert 'for key in ("tab_1", "tab_2", "tab_3", "tab_4"):' in text
assert 'self._paint_tab_sections(painter)' in text
assert 'if self._landing_page == "transcription":' in text

# Tabs 4 tactile click feedback. Geometry remains locked; only press state paints.
assert "self._tab_pressed_key: str | None = None" in text
assert "self._tab_press_origin_key: str | None = None" in text
assert "if self._tab_pressed_key == key:" in text
assert "if self._tab_press_armed:" in text
assert "pressed_key == origin_key" in text
