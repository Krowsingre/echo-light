"""The one Whisper model Echo Light uses: find it on disk, or fetch it at install time.

Echo Light never lets faster-whisper resolve a model *name*. A name such as "small"
makes faster-whisper contact the Hugging Face Hub on every load, and a transcription
just sits at "Loading Whisper model" while a ~480 MB download runs silently (or fails
offline). Instead the installer downloads the model once, and the app passes the
resulting local folder to the engine, so a transcription never touches the network.

Install-time use (run by install_windows.bat):
    python -m echo_ui.light_model
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

LOG = logging.getLogger("echo.model")

MODEL_REPO = "Systran/faster-whisper-small"

# Same file filter faster-whisper applies, so both fill the same cache entry.
_DOWNLOAD_PATTERNS = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]
# tokenizer.json is required: without it faster-whisper fetches a tokenizer from the Hub.
_REQUIRED_FILES = ("model.bin", "config.json", "tokenizer.json")


def _is_complete(folder: Path) -> bool:
    return all((folder / name).is_file() for name in _REQUIRED_FILES)


def find_local_model(repo_id: str = MODEL_REPO, *, cache_dir: str | Path | None = None) -> Path | None:
    """Return the installed model folder, or None when it is missing or incomplete.

    Never uses the network. `cache_dir` is for tests; normally the standard Hugging
    Face cache is used, honoring HF_HOME / HF_HUB_CACHE exactly as the download does.
    The same file filter as the download is required: huggingface_hub judges a cached
    model complete only against the files that filter selects, so without it a fully
    installed model looks incomplete (README.md and other files are never downloaded).
    """
    try:
        from huggingface_hub import snapshot_download
        folder = Path(snapshot_download(
            repo_id,
            cache_dir=str(cache_dir) if cache_dir else None,
            local_files_only=True,
            allow_patterns=_DOWNLOAD_PATTERNS,
        ))
    except Exception as exc:  # not cached, unreadable cache, or huggingface_hub missing
        LOG.info("LIGHT_MODEL_NOT_FOUND repo=%s reason=%s", repo_id, exc)
        return None
    if not _is_complete(folder):
        LOG.warning("LIGHT_MODEL_INCOMPLETE repo=%s folder=%s", repo_id, folder)
        return None
    LOG.info("LIGHT_MODEL_FOUND repo=%s folder=%s", repo_id, folder)
    return folder.resolve()


def download_model(repo_id: str = MODEL_REPO, *, cache_dir: str | Path | None = None) -> Path:
    """Download the model into the Hugging Face cache and return its folder."""
    from huggingface_hub import snapshot_download
    LOG.info("LIGHT_MODEL_DOWNLOAD_START repo=%s", repo_id)
    folder = Path(snapshot_download(
        repo_id,
        cache_dir=str(cache_dir) if cache_dir else None,
        allow_patterns=_DOWNLOAD_PATTERNS,
    ))
    if not _is_complete(folder):
        raise RuntimeError(f"The download of {repo_id} finished but its files are incomplete in {folder}")
    LOG.info("LIGHT_MODEL_DOWNLOAD_DONE repo=%s folder=%s", repo_id, folder)
    return folder.resolve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m echo_ui.light_model", description="Install the Echo Light speech model.")
    parser.add_argument("--repo", default=MODEL_REPO, help="Hugging Face model repository (default: %(default)s)")
    parser.add_argument("--cache-dir", default=None, help="Cache folder to use instead of the standard one (for testing)")
    args = parser.parse_args(argv)

    existing = find_local_model(args.repo, cache_dir=args.cache_dir)
    if existing is not None:
        print(f"[Echo Light] Speech model already installed: {existing}")
        return 0
    print(f"[Echo Light] Downloading speech model {args.repo} ...")
    try:
        folder = download_model(args.repo, cache_dir=args.cache_dir)
    except Exception as exc:
        LOG.exception("LIGHT_MODEL_DOWNLOAD_FAILED repo=%s", args.repo)
        print(f"[Echo Light] Speech model download failed: {exc}")
        return 1
    print(f"[Echo Light] Speech model installed: {folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
