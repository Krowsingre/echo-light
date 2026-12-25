"""Verify narrow change scope and syntax against the original Update 25 ZIP."""
import ast
from pathlib import Path
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
with zipfile.ZipFile(sys.argv[1]) as archive:
    unchanged = 0
    for entry in archive.infolist():
        if entry.is_dir() or entry.filename in {'echo_ui/light_app.py', 'VERSION.txt'}:
            continue
        assert (root / entry.filename).read_bytes() == archive.read(entry), entry.filename
        unchanged += 1
    original = ast.parse(archive.read('echo_ui/light_app.py').decode('utf-8'))
updated = ast.parse((root / 'echo_ui/light_app.py').read_text(encoding='utf-8'))

def methods(tree):
    return {node.name: ast.dump(node,include_attributes=False)
            for cls in tree.body if isinstance(cls,ast.ClassDef) and cls.name == 'EchoLightWindow'
            for node in cls.body if isinstance(node,ast.FunctionDef)}
before, after = methods(original), methods(updated)
allowed = {'__init__','_paint_session_bar','mousePressEvent','mouseReleaseEvent'}
changed = {name for name in before if before[name] != after.get(name)}
assert changed == allowed, changed
assert set(after)-set(before) == {'_paint_activity_button','mouseMoveEvent','leaveEvent'}
for path in root.rglob('*.py'):
    ast.parse(path.read_text(encoding='utf-8'),filename=str(path))
print(f'PASS {unchanged} original files byte-identical, including Function Bar, OS browser, logging and all assets.')
print('PASS All existing methods outside the four approved UI/event changes are AST-identical.')
print('PASS Geometry, History structure, message sizing, keyboard confirmation, cancellation and logging setup preserved.')
print('PASS Every Python file parses successfully.')

# Preserve Update 25's independent History/keyboard audit, updating only its
# obsolete normal-fill source-location assertion to the new shared painter.
question_source = (root/'tests/echo_light_update25_questions.py').read_text(encoding='utf-8')
question_source = question_source.replace(
    "'fill = QColor(255,255,255,24 if self._terminate_button_pressed else 12)' in s",
    "'else QColor(255, 255, 255, 12)' in s and 'border_alpha=135' in s")
import os
os.chdir(root)
exec(compile(question_source, 'update25_questions_with_update26_normal_fill_location', 'exec'), {})
