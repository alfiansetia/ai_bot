import httpx

from app.application.ports import PromptRepository
from app.config import settings
from app.domain.models import AICompletion


class OpenAICompatibleResponder:
    def __init__(self, prompts: PromptRepository) -> None:
        base_url = settings.ai_base_url or "https://api.openai.com/v1"
        self.client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=settings.request_timeout_seconds,
            headers={"Authorization": f"Bearer {settings.ai_api_key}"},
        )
        self.system_prompt = prompts.load_system_prompt()

    async def close(self) -> None:
        await self.client.aclose()

    async def complete(
        self,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]],
    ) -> AICompletion:
        request_messages = [
            {"role": "system", "content": self.system_prompt},
            *messages,
        ]
        payload: dict[str, object] = {
            "model": settings.ai_model,
            "messages": request_messages,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        response = await self.client.post(
            "/chat/completions",
            json=payload,
        )
        response.raise_for_status()
        message = response.json()["choices"][0]["message"]
        answer = message.get("content")
        if isinstance(answer, list):
            answer = "".join(
                item.get("text", "") for item in answer if isinstance(item, dict)
            )
        calls = message.get("tool_calls") or []
        return AICompletion(
            text=answer.strip() if isinstance(answer, str) and answer.strip() else None,
            tool_calls=calls if isinstance(calls, list) else [],
        )
