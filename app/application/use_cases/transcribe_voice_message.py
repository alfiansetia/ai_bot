from app.application.ports import AudioTranscriber


class TranscribeVoiceMessage:
    def __init__(self, transcriber: AudioTranscriber) -> None:
        self.transcriber = transcriber

    async def execute(self, audio_data: bytes) -> str:
        if not audio_data:
            raise ValueError("File voice kosong.")
        transcript = await self.transcriber.transcribe(
            audio_data=audio_data,
            filename="telegram-voice.ogg",
            content_type="audio/ogg",
        )
        if not transcript.strip():
            raise ValueError("Transkrip voice kosong.")
        return transcript.strip()
