import httpx

from app.application.ports import AudioTranscriber
from app.config import settings


class OpenAIAudioTranscriber(AudioTranscriber):
    def __init__(self) -> None:
        base_url = settings.transcription_base_url or settings.ai_base_url or "https://api.openai.com/v1"
        self.client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=settings.request_timeout_seconds,
            headers={"Authorization": f"Bearer {settings.ai_api_key}"},
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def transcribe(
        self, audio_data: bytes, filename: str, content_type: str
    ) -> str:
        response = await self.client.post(
            "/audio/transcriptions",
            data={"model": settings.transcription_model},
            files={"file": (filename, audio_data, content_type)},
        )
        response.raise_for_status()
        transcript = response.json().get("text", "")
        if not isinstance(transcript, str):
            raise ValueError("Provider mengembalikan format transkrip yang tidak valid.")
        return transcript
