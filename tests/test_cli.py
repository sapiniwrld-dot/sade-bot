import app.cli as cli
from app.cli import Repl


def make_repl(tmp_path, inputs=(), replies=(), **kwargs):
    queue = list(replies)
    prompts, output = [], []
    lines = iter(inputs)

    def generate(prompt):
        prompts.append(prompt)
        return queue.pop(0)

    def input_fn(_prompt):
        try:
            return next(lines)
        except StopIteration:
            raise EOFError

    repl = Repl(tmp_path, generate=generate, input_fn=input_fn, output=output.append, **kwargs)
    return repl, prompts, output


def test_chat_keeps_history_and_routes_support_questions(tmp_path, monkeypatch):
    general = []
    monkeypatch.setattr(cli, "answer_general_question", lambda q: general.append(q) or {"answer": "Hi!", "citations": []})
    monkeypatch.setattr(cli, "answer_support_question", lambda q: {
        "answer": "Refunds take 5 days [1].",
        "citations": [{"number": 1, "title": "Refunds", "source": "handbook.txt", "score": 1.0}],
    })
    repl, _, _ = make_repl(tmp_path)

    assert repl.ask("Hello") == "Hi!"
    assert repl.ask("Plan my day") == "Hi!"
    assert "User: Hello" in general[1] and general[1].endswith("Plan my day")
    assert "[1] Refunds (handbook.txt)" in repl.ask("How long does a refund take?")


def test_coding_mode_uses_selected_files(tmp_path):
    (tmp_path / "a.py").write_text("x = 1")
    repl, prompts, output = make_repl(tmp_path, replies=["Use a constant."])

    repl.handle("/mode explain")
    assert repl.ask("Improve this") == "Add files first with /file <path>."
    repl.handle("/file a.py missing.py")
    assert any("Not a file" in line for line in output)
    assert repl.files == ["a.py"]
    assert repl.ask("Improve this") == "Use a constant."
    assert "x = 1" in prompts[0] and "Concepts to study" in prompts[0]


def test_agent_mode_asks_before_running(tmp_path):
    reply = '```tool\n{"tool": "run", "command": "touch made.txt"}\n```'
    repl, _, output = make_repl(tmp_path, inputs=["n"], replies=[reply, "OK, I won't."], mode="agent")

    assert repl.ask("Make a file") == "OK, I won't."
    assert not (tmp_path / "made.txt").exists()
    assert any("$ touch made.txt" in line for line in output)


def test_commands_and_exit(tmp_path):
    repl, _, output = make_repl(tmp_path, inputs=["/help", "/mode nope", "/agent", "/exit"])
    repl.run()
    assert any("/agent" in line for line in output)
    assert any("Mode must be one of" in line for line in output)
    assert repl.mode == "agent"


def test_provider_errors_do_not_end_the_session(tmp_path):
    repl, _, output = make_repl(tmp_path, mode="agent")
    repl.generate = lambda _prompt: (_ for _ in ()).throw(RuntimeError("provider down"))
    assert repl.handle("hi") is True
    assert "RuntimeError: provider down" in output[-1]
