import os
from dataclasses import replace

import app.agent_notes as agent_notes
from app.agent_notes import load_agent_notes


def write(path, text, mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def test_empty_config_returns_empty_string(monkeypatch):
    monkeypatch.setattr(agent_notes, "settings", replace(agent_notes.settings, agent_notes_dirs=""))
    assert load_agent_notes() == ""
    assert load_agent_notes(dirs="") == ""


def test_reads_notes_newest_first_from_several_dirs(tmp_path):
    claude = tmp_path / "claude"
    openclaw = tmp_path / "openclaw"
    write(claude / "old.md", "old note", mtime=1_000)
    write(openclaw / "sub" / "new.txt", "new note", mtime=3_000)
    write(claude / "middle.md", "middle note", mtime=2_000)
    write(claude / "ignored.json", "not a note", mtime=4_000)

    result = load_agent_notes(dirs=f"{claude}{os.pathsep}{openclaw}", max_bytes=0)

    assert result.index("new note") < result.index("middle note") < result.index("old note")
    assert f"--- NOTE: {tmp_path.name}/openclaw/sub/new.txt ---" in result
    assert "--- END NOTE ---" in result
    assert "not a note" not in result


def test_skips_hidden_undecodable_and_escaping_symlinks(tmp_path):
    notes = tmp_path / "notes"
    write(notes / "keep.md", "kept")
    write(notes / ".git" / "hidden.md", "hidden dir")
    write(notes / ".secret.md", "hidden file")
    (notes / "binary.md").write_bytes(b"\xff\xfe\x00bad")
    outside = tmp_path / "outside.md"
    write(outside, "outside")
    (notes / "link.md").symlink_to(outside)
    write(notes / "inner.md", "inner")
    (notes / "inner-link.md").symlink_to(notes / "inner.md")

    result = load_agent_notes(dirs=[str(notes)], max_bytes=0)

    assert "kept" in result
    assert "inner" in result
    for text in ("hidden dir", "hidden file", "bad", "outside"):
        assert text not in result


def test_stops_at_max_bytes(tmp_path):
    notes = tmp_path / "notes"
    write(notes / "new.md", "a" * 50, mtime=2_000)
    write(notes / "old.md", "b" * 50, mtime=1_000)

    result = load_agent_notes(dirs=str(notes), max_bytes=200)

    assert "a" * 50 in result
    assert "b" * 50 not in result
    assert len(result.encode("utf-8")) <= 200


def test_missing_dir_is_ignored(tmp_path):
    assert load_agent_notes(dirs=str(tmp_path / "missing")) == ""


def test_defaults_come_from_settings(tmp_path, monkeypatch):
    write(tmp_path / "n.md", "from settings")
    monkeypatch.setattr(
        agent_notes,
        "settings",
        replace(agent_notes.settings, agent_notes_dirs=str(tmp_path), agent_notes_max_bytes=0),
    )
    assert "from settings" in load_agent_notes()


def test_accepts_single_files_alongside_folders(tmp_path):
    codex = tmp_path / ".codex"
    write(codex / "AGENTS.md", "codex instructions", mtime=2_000)
    write(codex / "auth.json", "secret token", mtime=3_000)
    write(codex / "other.md", "not listed", mtime=3_000)
    folder = tmp_path / "memory"
    write(folder / "note.md", "folder note", mtime=1_000)

    entries = f"{codex / 'AGENTS.md'}{os.pathsep}{codex / 'auth.json'}{os.pathsep}{folder}"
    result = load_agent_notes(dirs=entries, max_bytes=0)

    assert "--- NOTE: " + f"{tmp_path.name}/.codex/AGENTS.md ---" in result
    assert result.index("codex instructions") < result.index("folder note")
    assert "secret token" not in result
    assert "not listed" not in result
