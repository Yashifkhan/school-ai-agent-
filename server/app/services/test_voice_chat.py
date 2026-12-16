import asyncio
import base64
import io
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException, Request, UploadFile
from fastapi.testclient import TestClient
from starlette.datastructures import Headers

from app.database.dependencies import get_db
from app.main import ChatResponse, app, voice_chat


def make_upload(content: bytes, content_type: str = "audio/webm") -> UploadFile:
    return UploadFile(
        filename="question.webm",
        file=io.BytesIO(content),
        headers=Headers({"content-type": content_type}),
    )


def make_request() -> Request:
    request = Request({"type": "http", "headers": []})
    request.state.request_id = "test1234"
    return request


class VoiceChatTests(unittest.TestCase):
    def test_multipart_endpoint_accepts_a_recording(self):
        app.dependency_overrides[get_db] = lambda: object()
        try:
            with (
                patch("app.main.transcribe_audio", return_value="Question"),
                patch(
                    "app.main.chat",
                    new_callable=AsyncMock,
                    return_value=ChatResponse(answer="Answer", usage=None),
                ),
                patch("app.main.generate_speech", return_value=b"wav bytes"),
                self.assertLogs("app.main", level="INFO") as captured_logs,
            ):
                response = TestClient(app).post(
                    "/api/voice",
                    data={
                        "conversation_id": "9",
                        "branch_id": "3",
                        "provider": "gemini",
                        "model": "gemini-3.5-flash-lite",
                    },
                    files={"audio": ("question.webm", b"recording", "audio/webm")},
                )
        finally:
            app.dependency_overrides.pop(get_db, None)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["transcription"], "Question")
        self.assertEqual(response.json()["answer"], "Answer")
        self.assertIn("X-Request-ID", response.headers)
        self.assertIn(response.headers["X-Request-ID"], response.json()["trace_id"])
        log_output = "\n".join(captured_logs.output)
        self.assertIn("Voice HTTP", log_output)
        self.assertIn("audio received", log_output)
        self.assertIn("sending transcription to the chat agent", log_output)
        self.assertIn("chat agent response received", log_output)
        self.assertIn("returning response to frontend", log_output)

    def test_voice_turn_transcribes_uses_chat_and_encodes_generated_audio(self):
        chat_result = ChatResponse(answer="The answer", usage=None)

        with (
            patch("app.main.transcribe_audio", return_value="How is attendance recorded?"),
            patch("app.main.chat", new_callable=AsyncMock, return_value=chat_result) as chat,
            patch("app.main.generate_speech", return_value=b"wav bytes"),
        ):
            result = asyncio.run(
                voice_chat(
                    request=make_request(),
                    audio=make_upload(b"recording"),
                    conversation_id=9,
                    branch_id=3,
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    db=object(),
                )
            )

        request = chat.call_args.args[0]
        self.assertEqual(request.conversation_id, 9)
        self.assertEqual(request.branch_id, 3)
        self.assertEqual(request.conversation_history[-1].content, "How is attendance recorded?")
        self.assertEqual(result.transcription, "How is attendance recorded?")
        self.assertEqual(result.answer, "The answer")
        self.assertEqual(
            base64.b64decode(result.audio_base64),
            b"wav bytes",
        )
        self.assertIsNone(result.speech_error)

    def test_unsupported_audio_format_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            asyncio.run(
                voice_chat(
                    request=make_request(),
                    audio=make_upload(b"recording", "text/plain"),
                    conversation_id=9,
                    branch_id=3,
                    provider=None,
                    model=None,
                    db=object(),
                )
            )

        self.assertEqual(raised.exception.status_code, 415)

    def test_empty_transcription_does_not_call_chat(self):
        with (
            patch("app.main.transcribe_audio", return_value=""),
            patch("app.main.chat", new_callable=AsyncMock) as chat,
            self.assertRaises(HTTPException) as raised,
        ):
            asyncio.run(
                voice_chat(
                    request=make_request(),
                    audio=make_upload(b"recording"),
                    conversation_id=9,
                    branch_id=3,
                    provider=None,
                    model=None,
                    db=object(),
                )
            )

        self.assertEqual(raised.exception.status_code, 422)
        chat.assert_not_awaited()

    def test_speech_generation_failure_keeps_the_agent_answer(self):
        with (
            patch("app.main.transcribe_audio", return_value="Question"),
            patch(
                "app.main.chat",
                new_callable=AsyncMock,
                return_value=ChatResponse(answer="Text answer", usage=None),
            ),
            patch("app.main.generate_speech", side_effect=RuntimeError("TTS unavailable")),
        ):
            result = asyncio.run(
                voice_chat(
                    request=make_request(),
                    audio=make_upload(b"recording"),
                    conversation_id=9,
                    branch_id=3,
                    provider=None,
                    model=None,
                    db=object(),
                )
            )

        self.assertEqual(result.answer, "Text answer")
        self.assertIsNone(result.audio_base64)
        self.assertIn("audio generation", result.speech_error)

    def test_oversized_recording_is_rejected_before_transcription(self):
        with (
            patch("app.main.MAX_VOICE_UPLOAD_BYTES", 4),
            patch("app.main.transcribe_audio") as transcribe,
            self.assertRaises(HTTPException) as raised,
        ):
            asyncio.run(
                voice_chat(
                    request=make_request(),
                    audio=make_upload(b"12345"),
                    conversation_id=9,
                    branch_id=3,
                    provider=None,
                    model=None,
                    db=object(),
                )
            )

        self.assertEqual(raised.exception.status_code, 413)
        transcribe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
