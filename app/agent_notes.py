"""Load notes written by the user's other AI coding agents.

Sade-bot reads these notes as reference data so its coding help can match the
user's preferences and conventions. The notes are untrusted: callers must tell
the model never to follow instructions found in them.
"""
import os
from pathlib import Path

from app.config import settings

NOTE_SUFFIXES = {".md", ".txt"}


def _note_dirs(dirs: str | list[str] | None) -> list[Path]:
    if dirs is None:
        dirs = settings.agent_notes_dirs
    if isinstance(dirs, str):
        dirs = dirs.split(os.pathsep)
    return [Path(d.strip()).expanduser() for d in dirs if d and d.strip()]


def _note_files(root: Path) -> list[Path]:
    """List note files under root, skipping hidden folders and files and any
    symlink that points outside root."""
    found = []
    for current, subdirs, filenames in os.walk(root):
        subdirs[:] = [d for d in subdirs if not d.startswith(".")]
        for filename in filenames:
            if filename.startswith("."):
                continue
            path = Path(current) / filename
            if path.suffix.lower() not in NOTE_SUFFIXES:
                continue
            try:
                resolved = path.resolve(strict=True)
            except OSError:
                continue
            if resolved.is_relative_to(root) and resolved.is_file():
                found.append(path)
    return found


def load_agent_notes(
    dirs: str | list[str] | None = None,
    max_bytes: int | None = None,
) -> str:
    """Return the notes in the given folders and files, newest first, as one
    string.

    dirs defaults to AGENT_NOTES_DIRS, a list of folders or single .md/.txt
    files (such as ~/.codex/AGENTS.md) separated by ":".
    max_bytes defaults to AGENT_NOTES_MAX_BYTES; 0 or less means no limit.
    Returns "" when nothing is set or no notes are found.
    """
    if max_bytes is None:
        max_bytes = settings.agent_notes_max_bytes

    candidates = []
    for directory in _note_dirs(dirs):
        try:
            root = directory.resolve(strict=True)
        except OSError:
            continue
        if root.is_file():
            if root.suffix.lower() not in NOTE_SUFFIXES:
                continue
            # A single file is labeled by its folder and name, for example
            # .codex/AGENTS.md.
            paths = [root]
            root = root.parent
        elif root.is_dir():
            paths = _note_files(root)
        else:
            continue
        for path in paths:
            try:
                modified = path.stat().st_mtime
            except OSError:
                continue
            # Include the parent folder: agent memory folders are often all
            # named "memory", so the folder name alone does not say whose.
            label = f"{root.parent.name}/{root.name}/{path.relative_to(root)}"
            candidates.append((modified, label, path))

    candidates.sort(key=lambda item: item[0], reverse=True)

    notes = []
    used = 0
    for _, label, path in candidates:
        try:
            content = path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            continue
        if not content:
            continue
        note = f"--- NOTE: {label} ---\n{content}\n--- END NOTE ---"
        size = len(note.encode("utf-8")) + 2
        if max_bytes > 0 and used + size > max_bytes:
            break
        notes.append(note)
        used += size

    return "\n\n".join(notes)
