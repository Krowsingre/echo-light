from __future__ import annotations
import json
import os
import tempfile
from pathlib import Path

from echo_ui.model_catalog import discover_installed_whisper_models

with tempfile.TemporaryDirectory() as td:
    root = Path(td) / "hub"
    os.environ["HUGGINGFACE_HUB_CACHE"] = str(root)

    def install(cache_name: str, commit: str, multilingual=None):
        snap = root / cache_name / "snapshots" / commit
        snap.mkdir(parents=True)
        (snap / "model.bin").write_bytes(b"model")
        config = {} if multilingual is None else {"multilingual": multilingual}
        (snap / "config.json").write_text(json.dumps(config), encoding="utf-8")
        refs = root / cache_name / "refs"
        refs.mkdir(parents=True)
        (refs / "main").write_text(commit, encoding="utf-8")
        return snap

    small = install("models--Systran--faster-whisper-small", "abc", True)
    english = install("models--Systran--faster-whisper-base.en", "def", False)
    # Incomplete cache entries must not be advertised as installed/usable.
    broken = root / "models--Systran--faster-whisper-large-v3" / "snapshots" / "ghi"
    broken.mkdir(parents=True)
    (broken / "config.json").write_text("{}", encoding="utf-8")

    models = discover_installed_whisper_models()
    assert [m.label for m in models] == ["Base.en", "Small"], [m.label for m in models]
    by_label = {m.label: m for m in models}
    assert by_label["Small"].multilingual is True
    assert by_label["Base.en"].multilingual is False
    assert Path(by_label["Small"].engine_value) == small.resolve()

    # Uninstall must disappear on the very next discovery, with no registry/cache.
    import shutil
    shutil.rmtree(root / "models--Systran--faster-whisper-base.en")
    models = discover_installed_whisper_models()
    assert [m.label for m in models] == ["Small"]

print("PASS: installed-model discovery/add/remove/capability validation")
