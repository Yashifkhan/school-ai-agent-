import base64
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.services.voice_service import generate_speech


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
            patch("app.services.voice_service.genai.Client", return_value=client),
        ):
            audio = generate_speech("Test response")

        self.assertEqual(audio, b"wav bytes")
        self.assertEqual(
            client.interactions.create.call_args.kwargs["model"],
            "gemini-3.8-flash-tts",
        )
