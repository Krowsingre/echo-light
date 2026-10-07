from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from .logging_setup import log_dir

LOG = logging.getLogger("echo.models")


@dataclass(frozen=True)
class InstalledWhisperModel:
    key: str
    label: str
    model_id: str
    local_path: str
    multilingual: bool

    @property
    def engine_value(self) -> str:
        # Supplying the resolved snapshot directory makes faster-whisper use the
        # already-installed model and prevents a selector choice from silently
        # turning into a network download.
        return self.local_path


def _hub_roots() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("HUGGINGFACE_HUB_CACHE")
    if explicit:
        roots.append(Path(explicit).expanduser())
    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        roots.append(Path(hf_home).expanduser() / "hub")
    roots.append(Path.home() / ".cache" / "huggingface" / "hub")
    # Keep order stable while removing duplicates.
    result: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        marker = os.path.normcase(os.path.abspath(str(root)))
        if marker not in seen:
            seen.add(marker)
            result.append(root)
    return result


def _snapshot_is_usable(path: Path) -> bool:
    # CTranslate2 faster-whisper snapshots always need model.bin. config.json is
    # also required by CTranslate2. Tokenizer/vocabulary files differ by model.
    return (path / "model.bin").is_file() and (path / "config.json").is_file()


def _active_snapshot(model_dir: Path) -> Path | None:
    ref = model_dir / "refs" / "main"
    if ref.is_file():
        try:
            commit = ref.read_text(encoding="utf-8").strip()
            candidate = model_dir / "snapshots" / commit
            if commit and _snapshot_is_usable(candidate):
                return candidate.resolve()
        except OSError:
            pass
    snapshots = model_dir / "snapshots"
    if not snapshots.is_dir():
        return None
    candidates = [p for p in snapshots.iterdir() if p.is_dir() and _snapshot_is_usable(p)]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime).resolve()


def _repo_id_from_cache_name(name: str) -> str | None:
    if not name.startswith("models--"):
        return None
    parts = name[len("models--"):].split("--")
    if len(parts) < 2:
        return None
    return "/".join(parts)


def _is_faster_whisper_repo(repo_id: str) -> bool:
    low = repo_id.casefold()
    return "faster-whisper" in low or "whisper" in low and ("systran" in low or "guillaumekln" in low)


def _friendly_label(repo_id: str) -> str:
    name = repo_id.rsplit("/", 1)[-1]
    for prefix in ("faster-whisper-", "whisper-"):
        if name.casefold().startswith(prefix):
            name = name[len(prefix):]
            break
    pieces = []
    for part in name.replace("_", "-").split("-"):
        if not part:
            continue
        low = part.casefold()
        if low == "v3":
            pieces.append("v3")
        elif low == "en":
            pieces.append("EN")
        else:
            pieces.append(part.capitalize())
    return " ".join(pieces) or repo_id


def _is_multilingual(repo_id: str, snapshot: Path) -> bool:
    # Official Whisper English-only variants are named *.en. Prefer explicit
    # metadata if a compatible model supplies it, otherwise use that convention.
    for filename in ("config.json", "tokenizer_config.json"):
        path = snapshot / filename
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                value = data.get("multilingual")
                if isinstance(value, bool):
                    return value
            except (OSError, ValueError, TypeError):
                pass
    leaf = repo_id.rsplit("/", 1)[-1].casefold()
    return not (leaf.endswith(".en") or leaf.endswith("-en"))


def _snapshot_artifacts(path: Path) -> dict[str, object]:
    names = ("model.bin", "config.json", "tokenizer.json", "vocabulary.json",
             "preprocessor_config.json")
    result: dict[str, object] = {}
    for name in names:
        item = path / name
        try:
            result[name] = {"exists": item.is_file(), "bytes": item.stat().st_size if item.is_file() else 0}
        except OSError as exc:
            result[name] = {"exists": False, "bytes": 0, "error": str(exc)}
    return result


def _write_discovery_report(records: list[dict[str, object]], found: list[InstalledWhisperModel]) -> None:
    """Write one human-readable local-cache report for Windows Pass 2 verification."""
    try:
        target = log_dir() / "model_discovery.log"
        payload = {
            "purpose": "Echo Pass 2 installed-model discovery verification",
            "network_downloads_allowed_by_discovery": False,
            "cache_roots": [str(p) for p in _hub_roots()],
            "candidates": records,
            "advertised_models": [
                {"label": m.label, "model_id": m.model_id, "local_path": m.local_path,
                 "multilingual": m.multilingual}
                for m in found
            ],
        }
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        LOG.info("MODEL_DISCOVERY_REPORT path=%s advertised=%s", target, [m.model_id for m in found])
    except Exception:
        LOG.exception("MODEL_DISCOVERY_REPORT_FAILED")


def discover_installed_whisper_models() -> list[InstalledWhisperModel]:
    found: dict[str, InstalledWhisperModel] = {}
    records: list[dict[str, object]] = []
    for root in _hub_roots():
        root_recorded = False
        if not root.is_dir():
            records.append({"cache_root": str(root), "status": "cache root missing"})
            continue
        try:
            entries = list(root.iterdir())
        except OSError as exc:
            records.append({"cache_root": str(root), "status": "cache root unreadable", "error": str(exc)})
            continue
        for model_dir in entries:
            if not model_dir.is_dir():
                continue
            repo_id = _repo_id_from_cache_name(model_dir.name)
            if not repo_id or not _is_faster_whisper_repo(repo_id):
                continue
            root_recorded = True
            record: dict[str, object] = {"cache_root": str(root), "cache_dir": str(model_dir), "repo_id": repo_id}
            ref = model_dir / "refs" / "main"
            try:
                record["refs_main"] = ref.read_text(encoding="utf-8").strip() if ref.is_file() else None
            except OSError as exc:
                record["refs_main_error"] = str(exc)
            snapshot = _active_snapshot(model_dir)
            if snapshot is None:
                record["advertised"] = False
                record["reason"] = "no snapshot containing both model.bin and config.json"
                records.append(record)
                continue
            record["snapshot"] = str(snapshot)
            record["artifacts"] = _snapshot_artifacts(snapshot)
            record["advertised"] = True
            record["reason"] = "current Pass 2 criteria: model.bin + config.json present"
            local = str(snapshot)
            key = os.path.normcase(os.path.abspath(local))
            found[key] = InstalledWhisperModel(
                key=key,
                label=_friendly_label(repo_id),
                model_id=repo_id,
                local_path=local,
                multilingual=_is_multilingual(repo_id, snapshot),
            )
            record["multilingual"] = found[key].multilingual
            records.append(record)
        if not root_recorded:
            records.append({"cache_root": str(root), "status": "no Whisper cache directories found"})
    result = sorted(found.values(), key=lambda item: item.label.casefold())
    _write_discovery_report(records, result)
    return result
