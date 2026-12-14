import httpx
import pytest

from app.config import Settings
from app.services.context_manager import wait_for_model


def _settings() -> Settings:
    return Settings(llm_base_url="http://127.0.0.1:8080/v1", llm_model="dummy")


@pytest.mark.asyncio
async def test_wait_for_model_returns_when_ready(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, timeout=None):
            calls.append(url)
            status = 503 if len(calls) < 3 else 200
            return httpx.Response(status, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.services.context_manager.httpx.AsyncClient", FakeClient)
    assert await wait_for_model(_settings(), timeout_seconds=10, poll_seconds=0.01)
    assert calls == ["http://127.0.0.1:8080/tokenize"] * 3


@pytest.mark.asyncio
async def test_wait_for_model_gives_up_after_timeout(monkeypatch):
    class FakeClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, timeout=None):
            raise httpx.ConnectError("down", request=httpx.Request("GET", url))

    monkeypatch.setattr("app.services.context_manager.httpx.AsyncClient", FakeClient)
    assert not await wait_for_model(_settings(), timeout_seconds=0.05, poll_seconds=0.01)
