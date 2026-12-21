"""Sean-bot in the terminal: run `sean-bot` in any folder to chat, get coding
help on selected files, or let the agent work in that folder with approval."""
import argparse
import os
import sys
from collections import deque
from collections.abc import Callable
from pathlib import Path

from app.agent import AgentSession, run_agent_turn
from app.agent_notes import load_agent_notes
from app.chat import active_chat_model, generate_text
from app.coding import build_prompt
from app.config import settings
from app.rag import (
    answer_general_question,
    answer_support_question,
    is_dangerous_request,
    is_support_question,
)

CODING_MODES = ("propose", "explain", "tutor", "learn")
MODES = ("chat", "agent", *CODING_MODES)
CHAT_HISTORY_TURNS = 6

HELP = """Commands:
  /chat                 chat, plan your day, ask the knowledge base (default)
  /agent                let Sean-bot read, edit, and run commands here, with approval
  /mode <name>          chat, agent, propose, explain, tutor, or learn
  /file <path> [...]    add files for propose, explain, tutor, and learn
  /drop <path>|all      remove files
  /files                list added files
  /clear                forget the conversation
  /help                 show this help
  /exit                 quit (or press Ctrl-D)"""


def _history_block(history: deque) -> str:
    if not history:
        return ""
    turns = "\n\n".join(f"User: {user}\nSean-bot: {reply}" for user, reply in history)
    return f"Earlier conversation (for context only):\n{turns}\n\n"


def _format_citations(citations: list) -> str:
    return "\n".join(
        f"  [{c['number']}] {c['title']} ({c['source']})" for c in citations
    )


class Repl:
    def __init__(
        self,
        workspace: Path,
        *,
        mode: str = "chat",
        files: list[str] | None = None,
        notes: str = "",
        generate: Callable[[str], str] | None = None,
        input_fn: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
    ) -> None:
        self.workspace = workspace.resolve()
        self.mode = mode
        self.files: list[str] = list(files or [])
        self.notes = notes
        self.history: deque[tuple[str, str]] = deque(maxlen=CHAT_HISTORY_TURNS)
        self.agent = AgentSession(self.workspace, notes=notes)
        self.generate = generate or (
            lambda prompt: generate_text(prompt, max_output_tokens=settings.coding_max_output_tokens)
        )
        self.input_fn = input_fn
        self.output = output

    # --- commands -------------------------------------------------------
    def command(self, line: str) -> bool:
        """Handle a /command. Returns False when the session should end."""
        name, _, rest = line[1:].partition(" ")
        args = rest.split()
        name = name.lower()
        if name in ("exit", "quit", "q"):
            return False
        if name == "help":
            self.output(HELP)
        elif name in ("chat", "agent"):
            self.set_mode(name)
        elif name == "mode":
            self.set_mode(args[0].lower() if args else "")
        elif name == "file":
            for item in args:
                path = (self.workspace / item).resolve()
                if not path.is_file() or not path.is_relative_to(self.workspace):
                    self.output(f"Not a file in {self.workspace}: {item}")
                elif item not in self.files:
                    self.files.append(item)
            self.output(f"Files: {', '.join(self.files) or '(none)'}")
        elif name == "drop":
            self.files = [] if args == ["all"] else [f for f in self.files if f not in args]
            self.output(f"Files: {', '.join(self.files) or '(none)'}")
        elif name == "files":
            self.output(f"Files: {', '.join(self.files) or '(none)'}")
        elif name == "clear":
            self.history.clear()
            self.agent.clear()
            self.output("Conversation cleared.")
        else:
            self.output(f"Unknown command /{name}. Type /help.")
        return True

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            self.output(f"Mode must be one of: {', '.join(MODES)}")
            return
        self.mode = mode
        notice = {
            "agent": "Agent mode: Sean-bot can read files here, and asks before each edit or command.",
            "chat": "Chat mode.",
        }.get(mode, f"{mode.capitalize()} mode on: {', '.join(self.files) or 'no files yet; add some with /file'}.")
        self.output(notice)

    # --- messages -------------------------------------------------------
    def confirm(self, request: str) -> bool:
        self.output(request)
        try:
            answer = self.input_fn("Allow? [y/N] ").strip().lower()
        except EOFError:
            return False
        return answer in ("y", "yes")

    def ask(self, message: str) -> str:
        """Answer one message in the current mode and return the answer."""
        if self.mode == "agent":
            return run_agent_turn(
                self.agent, message, generate=self.generate,
                confirm=self.confirm, output=self.output,
            )
        if self.mode in CODING_MODES:
            if not self.files:
                return "Add files first with /file <path>."
            prompt = build_prompt(self.workspace, self.files, message, mode=self.mode, notes=self.notes)
            answer = self.generate(_history_block(self.history) + prompt)
        else:
            answer = self.chat(message)
        self.history.append((message, answer))
        return answer

    def chat(self, message: str) -> str:
        if is_dangerous_request(message):
            return ("I can't help create weapons, explosives, or plans "
                    "to harm people. I can help with safe topics instead.")
        if is_support_question(message):
            result = answer_support_question(message)
        else:
            result = answer_general_question(_history_block(self.history) + message)
        if result["citations"]:
            return f"{result['answer']}\n\nSources:\n{_format_citations(result['citations'])}"
        return result["answer"]

    def handle(self, line: str) -> bool:
        line = line.strip()
        if not line:
            return True
        if line.startswith("/"):
            return self.command(line)
        try:
            self.output(self.ask(line))
        except KeyboardInterrupt:
            self.output("(stopped)")
        except Exception as exc:  # keep the session alive on provider errors
            self.output(f"Sean-bot: {type(exc).__name__}: {exc}")
        return True

    def run(self) -> None:
        try:
            model = f"{settings.chat_provider}/{active_chat_model()}"
        except Exception as exc:
            model = f"{settings.chat_provider} (not configured: {exc})"
        self.output(f"Sean-bot · {model} · {self.workspace}")
        self.output(f"Mode: {self.mode}. Type /help for commands, /exit to quit.")
        while True:
            try:
                line = self.input_fn(f"{self.mode}> ")
            except EOFError:
                self.output("")
                return
            except KeyboardInterrupt:
                self.output("")
                continue
            if not self.handle(line):
                return


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="sean-bot",
        description="Chat with Sean-bot, get coding help, or let it work in this folder.",
    )
    parser.add_argument("--mode", choices=MODES, default="chat")
    parser.add_argument("--file", action="append", default=[], help="File for the coding modes; repeat to add more")
    parser.add_argument("--no-notes", action="store_true", help="Do not include notes from AGENT_NOTES_DIRS")
    parser.add_argument("message", nargs="*", help="Answer this one message and exit")
    args = parser.parse_args(argv)

    try:
        import readline  # noqa: F401  (arrow keys and line history in input())
    except ImportError:
        pass

    notes = "" if args.no_notes else load_agent_notes()
    repl = Repl(Path(os.getcwd()), mode=args.mode, files=args.file, notes=notes)
    if args.message:
        try:
            print(repl.ask(" ".join(args.message)))
        except Exception as exc:
            sys.exit(f"Sean-bot: {type(exc).__name__}: {exc}")
        return
    repl.run()


if __name__ == "__main__":
    main()
