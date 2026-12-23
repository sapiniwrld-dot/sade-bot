from functools import lru_cache

from openai import OpenAI

from google import genai
from google.genai import types

from app.ai import client as azure_client
from app.config import settings


SUPPORTED_CHAT_PROVIDERS = {
    "azure_openai",
    "local",
    "gemini_api",
    "vertex_ai",
}


def _chat_provider() -> str:
    provider = settings.chat_provider.strip().lower()

    if provider not in SUPPORTED_CHAT_PROVIDERS:
        raise ValueError(
            "CHAT_PROVIDER must be azure_openai, local, gemini_api, or vertex_ai"
        )

    return provider


def active_chat_model() -> str:
    provider = _chat_provider()

    if provider == "azure_openai":
        if not settings.chat_deployment:
            raise RuntimeError(
                "AZURE_OPENAI_CHAT_DEPLOYMENT is required for Azure OpenAI"
            )
        return settings.chat_deployment

    if provider == "local":
        if not settings.local_model:
            raise RuntimeError("LOCAL_MODEL is required for local inference")
        return settings.local_model

    if not settings.gemini_model:
        raise RuntimeError("GEMINI_MODEL is required for Gemini")

    return settings.gemini_model


@lru_cache(maxsize=2)
def _gemini_client(provider_override: str | None = None) -> genai.Client:
    provider = provider_override or _chat_provider()

    if provider == "gemini_api":
        if not settings.gemini_api_key:
            raise RuntimeError(
                "GEMINI_API_KEY or GOOGLE_API_KEY is required for Gemini API"
            )
        return genai.Client(api_key=settings.gemini_api_key)

    if provider == "vertex_ai":
        if not settings.google_cloud_project:
            raise RuntimeError(
                "GOOGLE_CLOUD_PROJECT is required for Vertex AI"
            )
        return genai.Client(
            vertexai=True,
            project=settings.google_cloud_project,
            location=settings.google_cloud_location,
            http_options=types.HttpOptions(api_version="v1"),
        )

    raise RuntimeError(
        "A Gemini client was requested for a non-Gemini provider"
    )


def _token_cap(max_output_tokens: int | None) -> int | None:
    """Return None, meaning no cap, when the limit is unset or <= 0."""
    if max_output_tokens is None or max_output_tokens <= 0:
        return None
    return max_output_tokens


def generate_text(prompt: str, *, max_output_tokens: int | None) -> str:
    provider = _chat_provider()
    model = active_chat_model()
    cap = _token_cap(max_output_tokens)

    if provider == "local":
        local_client = OpenAI(base_url=settings.local_model_base_url, api_key="local")
        local_kwargs = {} if cap is None else {"max_tokens": cap}
        if settings.local_reasoning_effort:
            local_kwargs["reasoning_effort"] = settings.local_reasoning_effort
        response = local_client.chat.completions.create(
            model=model, messages=[{"role": "user", "content": prompt}],
            **local_kwargs,
        )
        text = response.choices[0].message.content
    elif provider == "azure_openai":
        try:
            azure_kwargs = {} if cap is None else {"max_output_tokens": cap}
            response = azure_client.responses.create(
                model=model,
                input=prompt,
                reasoning={"effort": "low"},
                **azure_kwargs,
            )
            text = response.output_text
            if not text or not text.strip():
                raise RuntimeError("Azure OpenAI returned an empty response")
        except Exception:
            if not settings.gemini_api_key or not settings.gemini_model:
                raise
            response = _gemini_client("gemini_api").models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    max_output_tokens=cap,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        disable=True
                    ),
                ),
            )
            text = response.text
    else:
        response = _gemini_client().models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=cap,
                automatic_function_calling=(
                    types.AutomaticFunctionCallingConfig(
                        disable=True,
                    )
                ),
            ),
        )
        text = response.text

    if not text or not text.strip():
        raise RuntimeError(f"{provider} returned an empty response")

    return text.strip()
