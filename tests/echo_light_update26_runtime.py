"""Offscreen Qt interaction/render verification against the supplied Update 25 ZIP.

Usage: python tests/echo_light_update26_runtime.py BASELINE_ZIP OUTPUT_DIRECTORY
Requires the app's existing PyQt6 dependency. No real folder opens or termination.
"""
import importlib.util
import os
from pathlib import Path
import sys
from unittest.mock import patch
import zipfile

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QImage, QMouseEvent, QPainter
from PyQt6.QtWidgets import QApplication
from echo_ui.light_app import EchoLightWindow

baseline_zip = Path(sys.argv[1])
output = Path(sys.argv[2]).resolve()
output.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(baseline_zip) as archive:
    baseline_source = archive.read('echo_ui/light_app.py')
baseline_file = output / 'baseline_light.py'
baseline_file.write_bytes(baseline_source)
spec = importlib.util.spec_from_file_location('echo_ui.baseline_light', baseline_file)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
app = QApplication([])
# Windows offscreen Qt does not discover system fonts automatically.
font_file = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / 'segoeui.ttf'
assert QFontDatabase.addApplicationFont(str(font_file)) >= 0, 'Segoe UI must be available for meaningful visual verification'
with patch.object(Path, 'home', return_value=output / 'isolated_home'):
    updated = EchoLightWindow()
    baseline = module.EchoLightWindow()
windows = (updated, baseline)
items = [('RECORDING.WAV', '2026-10-01', 'TXT/SRT', 'FAST', f'fake/{i}') for i in range(7)]
for window in windows:
    window.resize(window.INITIAL_W, window.INITIAL_H)
    window._recent_sessions = [item[4] for item in items]
    window._refresh_light_history = lambda: None
    window._history_items = lambda: items
    window._activity_view = 'history'
    window._activity_expanded = True

checks = []
def check(question, value):
    checks.append((question, bool(value)))
    print(('PASS ' if value else 'FAIL ') + question)
    assert value, question

def event(kind, pos, button=Qt.MouseButton.NoButton, buttons=Qt.MouseButton.NoButton):
    return QMouseEvent(kind, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier)

def move(pos, held=False):
    updated.mouseMoveEvent(event(QEvent.Type.MouseMove, pos, buttons=Qt.MouseButton.LeftButton if held else Qt.MouseButton.NoButton))

def press(pos):
    updated.mousePressEvent(event(QEvent.Type.MouseButtonPress, pos, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton))

def release(pos):
    updated.mouseReleaseEvent(event(QEvent.Type.MouseButtonRelease, pos, Qt.MouseButton.LeftButton))

def render(window):
    image = QImage(window.size(), QImage.Format.Format_ARGB32)
    image.fill(QColor(25, 35, 32))
    painter = QPainter(image)
    window._paint_session_bar(painter)
    painter.end()
    return image

def crop(image, rect):
    return image.copy(rect.toAlignedRect())

opened = []
updated._open_history_location = opened.append
bar = updated._session_bar_rect()
button, path = updated._history_row_rects(bar)[0]
other, _ = updated._history_row_rects(bar)[1]
normal = render(updated)
check('Are History Open normal-state pixels identical to Update 25?', crop(normal, button) == crop(render(baseline), button))
check('Are Activity Bar and History button dimensions unchanged?', bar == baseline._session_bar_rect() and updated._history_row_rects(bar) == baseline._history_row_rects(bar))
move(button.center())
hover = render(updated)
check('Does History hover fill the button with opaque established gold?', hover.pixelColor(int(button.left()+3), int(button.center().y())) == QColor(184,158,103,255))
press(button.center())
pressed = render(updated)
check('Does History press arm without opening and add text relief?', updated._history_button_pressed_path == path and not opened and crop(pressed,button) != crop(hover,button))
release(button.center())
check('Does release open exactly once and return to hover pixels?', opened == [path] and updated._history_button_pressed_path is None and crop(render(updated),button) == crop(hover,button))
move(other.center())
check('Does moving to another row restore the first button to normal?', crop(render(updated),button) == crop(normal,button))
press(button.center())
move(QPointF(0,0), held=True)
check('Does dragging off restore normal while still held?', crop(render(updated),button) == crop(normal,button))
move(button.center(), held=True)
check('Does dragging back restore pressed relief?', crop(render(updated),button) == crop(pressed,button))
release(other.center())
check('Does release over a different row cancel the original click?', opened == [path])
move(button.center())
updated.leaveEvent(QEvent(QEvent.Type.Leave))
check('Does leaving the window clear the hover state?', updated._activity_pointer_pos is None and crop(render(updated),button) == crop(normal,button))

confirmation_images = None
for kind in ('app', 'transcription'):
    for window in windows:
        window._activity_view = 'message'
        window._activity_message = 'Please confirm this action.'
        window._terminate_confirmation_pending = True
        window._termination_confirmation_kind = kind
        window._completion_ready = False
    updated._activity_pointer_pos = None
    rect = updated._terminate_button_rect(updated._session_bar_rect())
    rest = render(updated)
    check(f'Are {kind} confirmation normal pixels identical to Update 25?', crop(rest,rect) == crop(render(baseline),rect))
    confirmations = []
    updated._confirm_termination = lambda: confirmations.append(kind)
    move(rect.center())
    hot = render(updated)
    check(f'Does {kind} confirmation hover fill gold?', hot.pixelColor(int(rect.left()+3),int(rect.center().y())) == QColor(184,158,103,255))
    press(rect.center())
    down = render(updated)
    check(f'Does {kind} confirmation press add relief without execution?', not confirmations and crop(down,rect) != crop(hot,rect))
    move(QPointF(0,0), held=True)
    check(f'Does dragging off {kind} confirmation restore normal?', crop(render(updated),rect) == crop(rest,rect))
    release(QPointF(0,0))
    check(f'Does releasing outside {kind} confirmation cancel execution?', not confirmations)
    move(rect.center()); press(rect.center()); release(rect.center())
    check(f'Does releasing over {kind} confirmation execute once and remove relief?', confirmations == [kind] and not updated._terminate_button_pressed and crop(render(updated),rect) == crop(hot,rect))
    move(QPointF(0,0))
    check(f'Does mouse-out restore {kind} confirmation normal pixels?', crop(render(updated),rect) == crop(rest,rect))
    confirmation_images = (rest,hot,down,rect)

class Recorder:
    def __init__(self, painter):
        self.painter = painter
        self.text = []
    def __getattr__(self, name):
        return getattr(self.painter, name)
    def drawText(self, *args):
        self.text.append((args, QFont(self.painter.font()), QColor(self.painter.pen().color())))
        self.painter.drawText(*args)

image = QImage(updated.size(), QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
painter = QPainter(image)
record = Recorder(painter)
updated._activity_pointer_pos = None
updated._paint_session_bar(record)
message = next(x for x in record.text if x[0][-1] == updated._activity_message)
updated._paint_ubar_prompt(record)
browse = next(x for x in record.text if x[0][-1] == updated.UBAR_SECONDARY_TEXT)
check('Does Messages use exactly the browse font including spacing and kerning?', message[1] == browse[1])
check('Is Messages text centered with word wrapping?', message[0][1] & Qt.AlignmentFlag.AlignHCenter and message[0][1] & Qt.TextFlag.TextWordWrap)
for view in ('history','status','message'):
    updated._light_state = 'verifying' if view == 'status' else 'idle'
    updated._activity_view = view
    updated._activity_previous_view = None
    record.text.clear()
    updated._paint_session_bar(record)
    header = next(x for x in record.text if x[0][-1] == view.upper())
    check(f'Is the {view} header centered in its original header zone?', header[0][1] & Qt.AlignmentFlag.AlignHCenter)
updated._activity_previous_view = 'history'
updated._light_state = 'verifying'
updated._activity_view = 'status'
updated._activity_anim_offset = 10
updated._activity_anim_direction = 1
updated._activity_anim_timer.start()
record.text.clear()
updated._paint_session_bar(record)
check('Are both outgoing and incoming animated headers centered?', all(x[0][1] & Qt.AlignmentFlag.AlignHCenter for x in record.text if x[0][-1] in ('HISTORY','STATUS')))
updated._activity_anim_timer.stop()
record.text.clear()
updated._activity_pointer_pos = button.center()
updated._paint_activity_button(record,button,'OPEN',radius=4,border_alpha=150,pressed=True)
layers = record.text
check('Does pressed text use the exact circular-control shadow/highlight offsets?', layers[0][0][0] == button.translated(1.10,1.10) and layers[1][0][0] == button.translated(-0.95,-0.95) and layers[2][0][0] == button)
check('Does pressed text keep the live glyphs white?', layers[2][2] == QColor(255,255,255,255))
check('Do relief colors/alpha match the existing first Function Bar circle?', layers[0][2] == QColor(0,0,0,max(12,int(updated.MIC_RING_ALPHAS[0]*.85))) and layers[1][2] == QColor(224,229,226,max(10,int(updated.MIC_RING_ALPHAS[0]*.72))))
painter.end()

# Deliver a compact visual contact sheet of actual Qt-rendered states.
sheet = QImage(520,220,QImage.Format.Format_ARGB32)
sheet.fill(QColor(25,35,32))
p = QPainter(sheet)
p.setPen(Qt.GlobalColor.white)
font = QFont('Segoe UI'); font.setPixelSize(12); p.setFont(font)
for index,label in enumerate(('Normal','Hover','Pressed')):
    x=10+index*170
    p.drawText(QPointF(x,22),label)
    p.drawImage(QPointF(x,40),crop((normal,hover,pressed)[index],button))
    p.drawImage(QPointF(x,100),crop(confirmation_images[index],confirmation_images[3]))
p.drawText(QPointF(10,170),'Actual Qt renders; original normal appearance retained.')
p.end()
sheet.save(str(output/'button_states.png'))
(output/'runtime_results.txt').write_text('\n'.join('PASS '+q for q,v in checks),encoding='utf-8')
print(f'{len(checks)} runtime/render checks passed')
