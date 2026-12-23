from types import SimpleNamespace
from unittest.mock import Mock

import app.chat as chat


def provider_settings(provider: str) -> SimpleNamespace:
    return SimpleNamespace(
        chat_provider=provider,
        chat_deployment="test-azure-chat",
        gemini_model="gemini-test-model",
        gemini_api_key="test-gemini-key",
        google_cloud_project="test-google-project",
        google_cloud_location="global",
    )


def test_generate_text_with_azure_openai(monkeypatch) -> None:
    create = Mock(
        return_value=SimpleNamespace(output_text="Azure answer")
    )
    fake_client = SimpleNamespace(
        responses=SimpleNamespace(create=create)
    )

    monkeypatch.setattr(
        chat,
        "settings",
        provider_settings("azure_openai"),
    )
    monkeypatch.setattr(chat, "azure_client", fake_client)

    result = chat.generate_text("Hello", max_output_tokens=100)

    assert result == "Azure answer"
    create.assert_called_once_with(
        model="test-azure-chat",
        input="Hello",
        reasoning={"effort": "low"},
        max_output_tokens=100,
    )


def test_generate_text_with_gemini_api(monkeypatch) -> None:
    generate_content = Mock(
        return_value=SimpleNamespace(text="Gemini answer")
    )
    fake_client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content)
    )
    client_constructor = Mock(return_value=fake_client)

    monkeypatch.setattr(
        chat,
        "settings",
        provider_settings("gemini_api"),
    )
    monkeypatch.setattr(chat.genai, "Client", client_constructor)
    chat._gemini_client.cache_clear()

    try:
        result = chat.generate_text("Hello", max_output_tokens=120)
    finally:
        chat._gemini_client.cache_clear()

    assert result == "Gemini answer"
    client_constructor.assert_called_once_with(
        api_key="test-gemini-key"
    )

    call = generate_content.call_args
    assert call.kwargs["model"] == "gemini-test-model"
    assert call.kwargs["contents"] == "Hello"
    assert call.kwargs["config"].max_output_tokens == 120


def test_generate_text_with_vertex_ai(monkeypatch) -> None:
    generate_content = Mock(
        return_value=SimpleNamespace(text="Vertex answer")
    )
    fake_client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content)
    )
    client_constructor = Mock(return_value=fake_client)

    monkeypatch.setattr(
        chat,
        "settings",
        provider_settings("vertex_ai"),
    )
    monkeypatch.setattr(chat.genai, "Client", client_constructor)
    chat._gemini_client.cache_clear()

    try:
        result = chat.generate_text("Hello", max_output_tokens=140)
    finally:
        chat._gemini_client.cache_clear()

    assert result == "Vertex answer"

    client_kwargs = client_constructor.call_args.kwargs
    assert client_kwargs["vertexai"] is True
    assert client_kwargs["project"] == "test-google-project"
    assert client_kwargs["location"] == "global"
    assert client_kwargs["http_options"].api_version == "v1"

    call = generate_content.call_args
    assert call.kwargs["model"] == "gemini-test-model"
    assert call.kwargs["contents"] == "Hello"
    assert call.kwargs["config"].max_output_tokens == 140


def test_generate_text_with_local_model(monkeypatch) -> None:
    create = Mock(return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=" Local answer "))]))
    constructor = Mock(return_value=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    monkeypatch.setattr(chat, "settings", SimpleNamespace(chat_provider="local", local_model="test-model", local_model_base_url="http://localhost:11434/v1", local_reasoning_effort=""))
    monkeypatch.setattr(chat, "OpenAI", constructor)

    assert chat.generate_text("Hello", max_output_tokens=100) == "Local answer"
    constructor.assert_called_once_with(base_url="http://localhost:11434/v1", api_key="local")
    create.assert_called_once_with(model="test-model", messages=[{"role": "user", "content": "Hello"}], max_tokens=100)


def test_local_model_sends_reasoning_effort_when_set(monkeypatch) -> None:
    for effort, expected in (("none", {"reasoning_effort": "none"}), ("", {})):
        create = Mock(return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))]))
        monkeypatch.setattr(chat, "settings", SimpleNamespace(chat_provider="local", local_model="m", local_model_base_url="http://x/v1", local_reasoning_effort=effort))
        monkeypatch.setattr(chat, "OpenAI", Mock(return_value=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))))
        chat.generate_text("Hi", max_output_tokens=None)
        assert create.call_args.kwargs == {"model": "m", "messages": [{"role": "user", "content": "Hi"}], **expected}


def test_local_model_requires_name(monkeypatch) -> None:
    import pytest
    monkeypatch.setattr(chat, "settings", SimpleNamespace(chat_provider="local", local_model=""))
    with pytest.raises(RuntimeError, match="LOCAL_MODEL"):
        chat.active_chat_model()


def test_generate_text_sends_no_cap_when_zero_or_none(monkeypatch) -> None:
    import pytest

    for cap in (0, -1, None):
        local_create = Mock(return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Local"))]))
        monkeypatch.setattr(chat, "settings", SimpleNamespace(chat_provider="local", local_model="m", local_model_base_url="http://x/v1", local_reasoning_effort=""))
        monkeypatch.setattr(chat, "OpenAI", Mock(return_value=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=local_create)))))
        assert chat.generate_text("Hi", max_output_tokens=cap) == "Local"
        assert "max_tokens" not in local_create.call_args.kwargs

        azure_create = Mock(return_value=SimpleNamespace(output_text="Azure"))
        monkeypatch.setattr(chat, "settings", provider_settings("azure_openai"))
        monkeypatch.setattr(chat, "azure_client", SimpleNamespace(responses=SimpleNamespace(create=azure_create)))
        assert chat.generate_text("Hi", max_output_tokens=cap) == "Azure"
        assert "max_output_tokens" not in azure_create.call_args.kwargs

        generate_content = Mock(return_value=SimpleNamespace(text="Gemini"))
        monkeypatch.setattr(chat, "settings", provider_settings("gemini_api"))
        monkeypatch.setattr(chat.genai, "Client", Mock(return_value=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))))
        chat._gemini_client.cache_clear()
        try:
            assert chat.generate_text("Hi", max_output_tokens=cap) == "Gemini"
        finally:
            chat._gemini_client.cache_clear()
        assert generate_content.call_args.kwargs["config"].max_output_tokens is None
