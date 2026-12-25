# PyInstaller recipe for the installed app. Run through packaging/build.ps1.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

ROOT = Path(SPECPATH).parent

datas = [
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "LOCKED_VISUAL_ASSETS.sha256"), "."),
    *collect_data_files("faster_whisper"),
]
# Library versions are written into each job's report.
for package in ("faster-whisper", "ctranslate2", "av", "numpy", "PyQt6", "psutil"):
    datas += copy_metadata(package)

analysis = Analysis(
    [str(ROOT / "main_light.py")],
    pathex=[str(ROOT)],
    datas=datas,
    # Imported only on demand, by the worker process and the self-test.
    hiddenimports=["echo_ui.transcribe_worker", "echo_ui.light_selftest", "faster_whisper", "ctranslate2", "av", "numpy"],
    excludes=["tkinter", "pytest", "PIL"],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="Echo Light",
    icon=str(ROOT / "packaging" / "out" / "echo_light.ico"),
    console=False,
    upx=False,
)
COLLECT(exe, analysis.binaries, analysis.datas, name="Echo Light", upx=False)
