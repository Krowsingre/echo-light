"""The media file types Echo Light accepts. Defined once; the window, the file browser and the tests use it."""
from __future__ import annotations

_ORDERED = (
    ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma",
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".mpeg", ".mpg", ".ts",
)
MEDIA_EXTENSIONS = frozenset(_ORDERED)

# The text shown in the file browser's type box, in a fixed order.
MEDIA_FILTER_LABEL = "Media files (" + " ".join(f"*{ext}" for ext in _ORDERED) + ")"
