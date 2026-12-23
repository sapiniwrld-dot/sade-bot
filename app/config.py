import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


@dataclass(frozen=True)
class Settings:
    chat_provider: str = os.getenv("CHAT_PROVIDER", "azure_openai")
    local_model: str = os.getenv("LOCAL_MODEL", "")
    local_model_base_url: str = os.getenv("LOCAL_MODEL_BASE_URL", "http://127.0.0.1:11434/v1")
    # Sent as reasoning_effort to the local server. "none" turns off thinking,
    # which small local models need to answer in seconds. Empty sends nothing.
    local_reasoning_effort: str = os.getenv("LOCAL_REASONING_EFFORT", "none")
    gemini_model: str = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite",
    )
    gemini_api_key: str | None = (
        os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    )
    google_cloud_project: str | None = os.getenv("GOOGLE_CLOUD_PROJECT")
    google_cloud_location: str = os.getenv(
        "GOOGLE_CLOUD_LOCATION",
        "global",
    )
    retrieval_backend: str = os.getenv("RETRIEVAL_BACKEND", "azure_search")
    pgvector_dsn: str | None = os.getenv("PGVECTOR_DSN")
    openai_endpoint: str = os.getenv("AZURE_OPENAI_ENDPOINT", "")
    chat_deployment: str | None = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
    embedding_deployment: str = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "")
    search_endpoint: str = os.getenv("AZURE_SEARCH_ENDPOINT", "")
    search_index: str = os.getenv("AZURE_SEARCH_INDEX", "")
    storage_account: str = os.getenv("AZURE_STORAGE_ACCOUNT", "")
    storage_container: str = os.getenv("AZURE_STORAGE_CONTAINER", "")

    # Usage limits. For every limit below, 0 means unlimited.
    # RATE_LIMIT_REQUESTS caps POST /ask requests per client IP per window.
    rate_limit_requests: int = int(os.getenv("RATE_LIMIT_REQUESTS", "0"))
    rate_limit_window_seconds: int = int(
        os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    )
    # Output token caps. 0 sends no cap, so the provider default applies.
    ask_max_output_tokens: int = int(os.getenv("ASK_MAX_OUTPUT_TOKENS", "500"))
    coding_max_output_tokens: int = int(
        os.getenv("CODING_MAX_OUTPUT_TOKENS", "2000")
    )
    # Size caps for files the coding agent reads.
    coding_max_file_bytes: int = int(os.getenv("CODING_MAX_FILE_BYTES", "100000"))
    coding_max_total_bytes: int = int(
        os.getenv("CODING_MAX_TOTAL_BYTES", "300000")
    )
    # Azure OpenAI request timeout in seconds. 0 disables the timeout.
    ai_timeout_seconds: float = float(os.getenv("AI_TIMEOUT_SECONDS", "10"))

    # Notes from other coding agents (Claude Code, Codex, OpenClaw) that the
    # coding agent reads as context. Paths are separated by os.pathsep (":").
    # Empty means off. Note contents are sent to the configured model provider.
    agent_notes_dirs: str = os.getenv("AGENT_NOTES_DIRS", "")
    agent_notes_max_bytes: int = int(os.getenv("AGENT_NOTES_MAX_BYTES", "20000"))

settings = Settings()
