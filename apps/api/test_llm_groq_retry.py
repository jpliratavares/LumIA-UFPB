import asyncio
from types import SimpleNamespace

from app.services import llm_service


class FakeRateLimitError(Exception):
    status_code = 429

    def __init__(self, retry_after: str = "0.25"):
        super().__init__("429 Too Many Requests")
        self.response = SimpleNamespace(headers={"retry-after": retry_after})


class FakeCompletions:
    def __init__(self):
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        if self.calls == 1:
            raise FakeRateLimitError("0.25")
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="resposta apos retry")
                )
            ]
        )


def test_call_groq_retries_429_using_retry_after(monkeypatch):
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    completions = FakeCompletions()
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=completions)
    )

    monkeypatch.setattr(llm_service.asyncio, "sleep", fake_sleep)

    result = asyncio.run(llm_service._call_groq(client, [{"role": "user", "content": "oi"}]))

    assert result == "resposta apos retry"
    assert completions.calls == 2
    assert sleeps == [0.25]
