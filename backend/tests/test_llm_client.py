"""An empty API key still builds a client.

The setting stays empty so llm_api_key_configured stays false. The
OpenAI SDK receives a placeholder only for that call.
"""

import pytest

from app.config import Settings
from app.llm.client import create_llm_client
from app.main import create_app


@pytest.mark.asyncio
async def test_create_llm_client_accepts_an_empty_api_key(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    settings = Settings()
    client = create_llm_client(settings)
    try:
        assert settings.llm_api_key == ""
        assert client.api_key
        assert bool(settings.llm_api_key.strip()) is False
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_create_llm_client_uses_a_configured_api_key(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "server-key")
    settings = Settings()
    client = create_llm_client(settings)
    try:
        assert settings.llm_api_key == "server-key"
        assert client.api_key == "server-key"
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_app_starts_with_an_empty_api_key(tmp_path):
    database_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    app = create_app(Settings(database_url=database_url, llm_api_key=""))
    async with app.router.lifespan_context(app):
        assert app.state.settings.llm_api_key == ""
        assert app.state.llm_client is not None
        assert bool(app.state.settings.llm_api_key.strip()) is False
