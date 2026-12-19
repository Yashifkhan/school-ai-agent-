import base64
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.services.voice_service import (
    VOICE_API_RETRY_ATTEMPTS,
    VOICE_API_TIMEOUT_MS,
    generate_speech,
    transcribe_audio,
)


def assert_bounded_voice_client(test_case, client_constructor):
    http_options = client_constructor.call_args.kwargs["http_options"]
    test_case.assertEqual(http_options.timeout, VOICE_API_TIMEOUT_MS)
    test_case.assertEqual(
        http_options.retry_options.attempts,
        VOICE_API_RETRY_ATTEMPTS,
    )


class GenerateSpeechTests(unittest.TestCase):
    def test_uses_tts_model_by_default_and_decodes_audio(self):
        client = Mock()
        client.interactions.create.return_value = SimpleNamespace(
            output_audio=SimpleNamespace(
                data=base64.b64encode(b"wav bytes").decode("ascii")
            )
        )

        with (
            patch("app.services.voice_service.os.getenv", side_effect=lambda _name, default=None: default),
            patch("app.services.voice_service._gemini_api_key", return_value="test-key"),
            patch(
                "app.services.voice_service.genai.Client",
                return_value=client,
            ) as client_factory,
        ):
            audio = generate_speech("Test response")

        self.assertEqual(audio, b"wav bytes")
        self.assertEqual(
            client.interactions.create.call_args.kwargs["model"],
            "gemini-3.8-flash-tts",
        )
        assert_bounded_voice_client(self, client_factory)


class TranscribeAudioTests(unittest.TestCase):
    def test_uses_the_dedicated_unary_transcription_model(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(
            text="The question",
        )

        with (
            patch(
                "app.services.voice_service.os.getenv",
                side_effect=lambda _name, default=None: default,
            ),
            patch("app.services.voice_service._gemini_api_key", return_value="test-key"),
            patch(
                "app.services.voice_service.genai.Client",
                return_value=client,
            ) as client_factory,
        ):
            transcription = transcribe_audio(b"wav bytes", "audio/wav")

        self.assertEqual(transcription, "The question")
        self.assertEqual(
            client.models.generate_content.call_args.kwargs["model"],
            "gemini-3.5-transcribe",
        )
        assert_bounded_voice_client(self, client_factory)
