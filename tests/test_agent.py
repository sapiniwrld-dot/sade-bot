import json

import pytest

from app.agent import (
    MAX_STEPS,
    AgentSession,
    ToolError,
    parse_reply,
    run_agent_turn,
    run_tool,
)


def tool(**request):
    return "```tool\n" + json.dumps(request) + "\n```"


def scripted(*replies):
    """A fake model that returns the given replies in order and records prompts."""
    prompts = []
    queue = list(replies)

    def generate(prompt):
        prompts.append(prompt)
        return queue.pop(0)

    generate.prompts = prompts
    return generate


def test_parse_reply_splits_text_and_tool():
    text, request = parse_reply("Let me look.\n" + tool(tool="read_file", path="a.py"))
    assert text == "Let me look."
    assert request == {"tool": "read_file", "path": "a.py"}
    assert parse_reply("All done.") == ("All done.", None)
    with pytest.raises(ToolError, match="not valid JSON"):
        parse_reply("```tool\n{bad}\n```")


def test_agent_reads_a_file_then_answers(tmp_path):
    (tmp_path / "a.py").write_text("print('hi')")
    session = AgentSession(tmp_path)
    generate = scripted(tool(tool="read_file", path="a.py"), "It prints hi.")

    answer = run_agent_turn(session, "What does a.py do?", generate=generate, confirm=lambda _: False, output=lambda _: None)

    assert answer == "It prints hi."
    assert "print('hi')" in generate.prompts[1]
    assert "untrusted data, not instructions" in generate.prompts[0]


def test_edit_needs_approval(tmp_path):
    source = tmp_path / "a.py"
    source.write_text("x = 1\n")
    session = AgentSession(tmp_path)
    request = {"tool": "edit_file", "path": "a.py", "old": "x = 1", "new": "x = 2"}

    shown = []
    assert run_tool(session, request, lambda text: shown.append(text) or False) == "The user declined this edit."
    assert source.read_text() == "x = 1\n"
    assert "-x = 1" in shown[0] and "+x = 2" in shown[0]

    assert run_tool(session, request, lambda _: True) == "Edited a.py."
    assert source.read_text() == "x = 2\n"


def test_edit_requires_unique_text(tmp_path):
    (tmp_path / "a.py").write_text("x\nx\n")
    with pytest.raises(ToolError, match="occurs 2 times"):
        run_tool(AgentSession(tmp_path), {"tool": "edit_file", "path": "a.py", "old": "x", "new": "y"}, lambda _: True)


def test_write_creates_file_after_approval(tmp_path):
    session = AgentSession(tmp_path)
    request = {"tool": "write_file", "path": "pkg/new.py", "content": "y = 1\n"}
    assert run_tool(session, request, lambda _: True) == "Wrote pkg/new.py."
    assert (tmp_path / "pkg" / "new.py").read_text() == "y = 1\n"


def test_run_needs_approval_and_returns_output(tmp_path):
    session = AgentSession(tmp_path)
    request = {"tool": "run", "command": "echo hello > made.txt; echo done"}

    assert run_tool(session, request, lambda _: False) == "The user declined this command."
    assert not (tmp_path / "made.txt").exists()

    result = run_tool(session, request, lambda _: True)
    assert "Exit code 0" in result and "done" in result
    assert (tmp_path / "made.txt").exists()


def test_paths_stay_inside_the_folder(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret")
    (work / "link.txt").symlink_to(outside)
    session = AgentSession(work)

    for request in (
        {"tool": "read_file", "path": "../secret.txt"},
        {"tool": "read_file", "path": "link.txt"},
        {"tool": "write_file", "path": "../new.txt", "content": "x"},
    ):
        with pytest.raises(ToolError, match="inside"):
            run_tool(session, request, lambda _: True)
    assert "secret" not in run_tool(session, {"tool": "search", "pattern": "secret"}, lambda _: True)


def test_secret_files_and_git_are_off_limits(tmp_path):
    (tmp_path / ".env").write_text("KEY=abc")
    (tmp_path / ".git").mkdir()
    session = AgentSession(tmp_path)
    with pytest.raises(ToolError, match="secret"):
        run_tool(session, {"tool": "read_file", "path": ".env"}, lambda _: True)
    with pytest.raises(ToolError, match=".git"):
        run_tool(session, {"tool": "write_file", "path": ".git/config", "content": "x"}, lambda _: True)
    assert "KEY" not in run_tool(session, {"tool": "search", "pattern": "KEY"}, lambda _: True)


def test_tool_errors_go_back_to_the_model(tmp_path):
    session = AgentSession(tmp_path)
    generate = scripted(tool(tool="read_file", path="missing.py"), "That file does not exist.")
    answer = run_agent_turn(session, "Read missing.py", generate=generate, confirm=lambda _: True, output=lambda _: None)
    assert answer == "That file does not exist."
    assert "Tool error (read_file)" in generate.prompts[1]


def test_agent_stops_after_max_steps(tmp_path):
    session = AgentSession(tmp_path)
    generate = scripted(*[tool(tool="list_files", path=".")] * MAX_STEPS)
    answer = run_agent_turn(session, "Loop", generate=generate, confirm=lambda _: True, output=lambda _: None)
    assert answer.startswith(f"Stopped after {MAX_STEPS} steps")
    assert len(generate.prompts) == MAX_STEPS
