"""Test TranscribeVoiceMessage dengan transcriber palsu (tanpa layanan AI)."""

import unittest

from app.application.use_cases.transcribe_voice_message import TranscribeVoiceMessage
from tests.fakes import FakeAudioTranscriber


class TestTranscribeVoiceMessage(unittest.IsolatedAsyncioTestCase):
    async def test_transcript_is_stripped_and_returned(self) -> None:
        transcriber = FakeAudioTranscriber("  halo dunia  ")
        use_case = TranscribeVoiceMessage(transcriber)

        transcript = await use_case.execute(b"fake-ogg-bytes")

        self.assertEqual(transcript, "halo dunia")
        self.assertEqual(
            transcriber.calls,
            [
                {
                    "audio_data": b"fake-ogg-bytes",
                    "filename": "telegram-voice.ogg",
                    "content_type": "audio/ogg",
                }
            ],
        )

    async def test_empty_audio_is_rejected_without_calling_transcriber(self) -> None:
        transcriber = FakeAudioTranscriber()
        use_case = TranscribeVoiceMessage(transcriber)
        with self.assertRaisesRegex(ValueError, "File voice kosong"):
            await use_case.execute(b"")
        self.assertEqual(transcriber.calls, [])

    async def test_blank_transcript_is_rejected(self) -> None:
        transcriber = FakeAudioTranscriber("   \n ")
        use_case = TranscribeVoiceMessage(transcriber)
        with self.assertRaisesRegex(ValueError, "Transkrip voice kosong"):
            await use_case.execute(b"fake-ogg-bytes")
        self.assertEqual(len(transcriber.calls), 1)


if __name__ == "__main__":
    unittest.main()
