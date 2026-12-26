import asyncio
import base64
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException, Request, UploadFile
from fastapi.testclient import TestClient
from google.genai import types
from starlette.datastructures import Headers

from app.database.dependencies import get_db
from app.main import (
    LIVE_VOICE_CONFIG,
    LIVE_VOICE_OPEN_TIMEOUT_SECONDS,
    app,
    live_voice_chat,
    voice_chat,
)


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
    def test_live_voice_setup_is_supported_by_google_sdk(self):
        config = types.LiveConnectConfig(**LIVE_VOICE_CONFIG)

        self.assertEqual(config.response_modalities, [types.Modality.AUDIO])
        self.assertEqual(
            config.tools[0].function_declarations[0].name,
            "ask_school_agent",
        )

    def test_live_voice_turn_uses_the_school_agent_and_saves_the_exchange(self):
        async def run_test():
            tool_response_sent = asyncio.Event()
            turn_complete_sent = asyncio.Event()

            class FakeWebSocket:
                def __init__(self):
                    self.events = []

                async def accept(self):
                    pass

                async def send_json(self, event):
                    self.events.append(event)
                    if event["type"] == "turn_complete":
                        turn_complete_sent.set()

                async def close(self, code):
                    self.events.append({"type": "closed", "code": code})

                async def receive(self):
                    if not hasattr(self, "sent_turn_end"):
                        self.sent_turn_end = True
                        return {
                            "type": "websocket.receive",
                            "text": '{"type":"send_turn"}',
                        }
                    await turn_complete_sent.wait()
                    return {
                        "type": "websocket.receive",
                        "text": '{"type":"close"}',
                    }

            class FakeSession:
                async def send_realtime_input(self, **kwargs):
                    self.realtime_input = kwargs

                async def receive(self):
                    yield SimpleNamespace(
                        server_content=None,
                        tool_call=SimpleNamespace(
                            function_calls=[SimpleNamespace(
                                name="ask_school_agent",
                                args={"query": "How is attendance recorded?"},
                                id="call-1",
                            )],
                        ),
                    )
                    await tool_response_sent.wait()
                    yield SimpleNamespace(
                        server_content=SimpleNamespace(
                            input_transcription=None,
                            output_transcription=None,
                            model_turn=SimpleNamespace(parts=[
                                SimpleNamespace(
                                    inline_data=SimpleNamespace(
                                        data=b"\x00\x00\x10\x00",
                                        mime_type="audio/pcm;rate=24000",
                                    ),
                                ),
                            ]),
                            turn_complete=True,
                        ),
                        tool_call=None,
                    )

                async def send_tool_response(self, function_responses):
                    self.function_responses = function_responses
                    tool_response_sent.set()

            session = FakeSession()

            class FakeLiveSessionContext:
                async def __aenter__(self):
                    return session

                async def __aexit__(self, *_args):
                    return False

            client = SimpleNamespace(
                aio=SimpleNamespace(
                    live=SimpleNamespace(
                        connect=Mock(return_value=FakeLiveSessionContext()),
                    ),
                    aclose=AsyncMock(),
                ),
                close=Mock(),
            )
            websocket = FakeWebSocket()
            db = Mock()
            with (
                patch("app.main.genai.Client", return_value=client) as client_factory,
                patch("app.main._gemini_api_key", return_value="test-key"),
                patch(
                    "app.main.resolve_ai_selection",
                    return_value=("gemini", "gemini-3.5-flash-lite"),
                ),
                patch("app.main.get_chat_with_messages", return_value=(Mock(), [])),
                patch(
                    "app.main.run_agent",
                    new_callable=AsyncMock,
                    return_value=("Attendance answer", None),
                ) as run_agent,
                patch("app.main.save_user_message") as save_user,
                patch("app.main.save_assistant_message") as save_assistant,
            ):
                await live_voice_chat(
                    websocket=websocket,
                    conversation_id=9,
                    branch_id=3,
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    db=db,
                )

            client_factory.assert_called_once_with(
                api_key="test-key",
                http_options={
                    "api_version": "v1beta",
                    "async_client_args": {
                        "open_timeout": LIVE_VOICE_OPEN_TIMEOUT_SECONDS,
                    },
                },
            )
            run_agent.assert_awaited_once_with(
                "How is attendance recorded?",
                "9",
                "gemini",
                "gemini-3.5-flash-lite",
                [
                    {"role": "user", "content": "How is attendance recorded?"},
                    {"role": "assistant", "content": "Attendance answer"},
                ],
                3,
            )
            save_user.assert_called_once_with(
                db,
                9,
                "How is attendance recorded?",
            )
            save_assistant.assert_not_called()
            self.assertEqual(
                [event["type"] for event in websocket.events],
                ["ready", "agent_status", "exchange", "audio", "turn_complete"],
            )
            audio_event = next(
                event for event in websocket.events if event["type"] == "audio"
            )
            self.assertEqual(
                audio_event["data"],
                base64.b64encode(b"\x00\x00\x10\x00").decode("ascii"),
            )
            self.assertEqual(audio_event["mime_type"], "audio/pcm;rate=24000")
            self.assertEqual(
                session.function_responses[0].response,
                {"answer": "Attendance answer"},
            )
            self.assertEqual(
                session.realtime_input,
                {"audio_stream_end": True},
            )
            client.aio.aclose.assert_awaited_once()
            client.close.assert_called_once()

        asyncio.run(run_test())

    def test_live_voice_handshake_timeout_returns_a_retryable_error(self):
        async def run_test():
            class FakeWebSocket:
                def __init__(self):
                    self.events = []

                async def accept(self):
                    pass

                async def send_json(self, event):
                    self.events.append(event)

                async def close(self, code):
                    self.events.append({"type": "closed", "code": code})

            class FailingLiveSessionContext:
                async def __aenter__(self):
                    raise TimeoutError()

                async def __aexit__(self, *_args):
                    return False

            client = SimpleNamespace(
                aio=SimpleNamespace(
                    live=SimpleNamespace(
                        connect=Mock(return_value=FailingLiveSessionContext()),
                    ),
                    aclose=AsyncMock(),
                ),
                close=Mock(),
            )
            websocket = FakeWebSocket()
            with (
                patch("app.main.genai.Client", return_value=client),
                patch("app.main._gemini_api_key", return_value="test-key"),
                patch("app.main.resolve_ai_selection", return_value=(
                    "gemini",
                    "gemini-3.5-flash-lite",
                )),
                patch("app.main.get_chat_with_messages", return_value=(Mock(), [])),
            ):
                await live_voice_chat(
                    websocket=websocket,
                    conversation_id=9,
                    branch_id=3,
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    db=Mock(),
                )

            self.assertEqual(
                websocket.events,
                [
                    {
                        "type": "error",
                        "message": (
                            "Gemini Live took too long to connect. Check the "
                            "server's network connection and try again."
                        ),
                    },
                    {"type": "closed", "code": 1013},
                ],
            )
            client.aio.aclose.assert_awaited_once()
            client.close.assert_called_once()

        asyncio.run(run_test())

    def test_multipart_endpoint_accepts_a_recording(self):
        app.dependency_overrides[get_db] = lambda: object()
        try:
            with (
                patch("app.main.transcribe_audio", return_value="Question"),
                patch("app.main.get_chat_with_messages", return_value=(
                    SimpleNamespace(id=9),
                    [],
                )),
                patch(
                    "app.main.resolve_ai_selection",
                    return_value=("gemini", "gemini-3.5-flash-lite"),
                ),
                patch(
                    "app.main.run_agent",
                    new_callable=AsyncMock,
                    return_value=("Answer", None),
                ),
                patch("app.main.save_user_message"),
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
        self.assertEqual(response.json()["audio_mime_type"], "audio/wav")
        self.assertIn("X-Request-ID", response.headers)
        self.assertIn(response.headers["X-Request-ID"], response.json()["trace_id"])
        log_output = "\n".join(captured_logs.output)
        self.assertIn("Voice HTTP", log_output)
        self.assertIn("audio received", log_output)
        self.assertIn("audio read completed", log_output)
        self.assertRegex(
            log_output,
            r"speech-to-text completed; transcript_chars=8 elapsed=\d+\.\d{3}s",
        )
        self.assertIn("sending transcription to the chat agent", log_output)
        self.assertRegex(
            log_output,
            r"agent context loaded and question saved; elapsed=\d+\.\d{3}s",
        )
        self.assertRegex(
            log_output,
            r"chat agent response received; answer_chars=6 elapsed=\d+\.\d{3}s",
        )
        self.assertIn("speech audio encoded for response", log_output)
        self.assertRegex(
            log_output,
            r"text-to-speech completed; elapsed=\d+\.\d{3}s",
        )
        self.assertIn("returning response to frontend", log_output)

    def test_voice_turn_transcribes_uses_agent_and_encodes_generated_audio(self):
        db = Mock()
        history = [
            {"role": "user", "content": "How do I record attendance?"},
            {"role": "assistant", "content": "Open the attendance section."},
        ]
        with (
            patch("app.main.transcribe_audio", return_value="How is attendance recorded?"),
            patch("app.main.get_chat_with_messages", return_value=(
                SimpleNamespace(id=9),
                [],
            )),
            patch(
                "app.main.resolve_ai_selection",
                return_value=("gemini", "gemini-3.5-flash-lite"),
            ),
            patch(
                "app.main.run_agent",
                new_callable=AsyncMock,
                return_value=("The answer", None),
            ) as run_agent,
            patch("app.main.save_user_message") as save_user,
            patch("app.main.save_assistant_message") as save_assistant,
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
                    conversation_history=json.dumps(history),
                    db=db,
                )
            )

        run_agent.assert_awaited_once_with(
            "How is attendance recorded?",
            "9",
            "gemini",
            "gemini-3.5-flash-lite",
            history,
            3,
        )
        save_user.assert_called_once_with(
            db,
            9,
            "How is attendance recorded?",
        )
        save_assistant.assert_not_called()
        self.assertEqual(result.transcription, "How is attendance recorded?")
        self.assertEqual(result.answer, "The answer")
        self.assertEqual(result.audio_mime_type, "audio/wav")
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

    def test_empty_transcription_does_not_call_agent(self):
        with (
            patch("app.main.transcribe_audio", return_value=""),
            patch("app.main.run_agent", new_callable=AsyncMock) as run_agent,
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
        run_agent.assert_not_awaited()

    def test_speech_generation_failure_keeps_the_agent_answer(self):
        with (
            patch("app.main.transcribe_audio", return_value="Question"),
            patch("app.main.get_chat_with_messages", return_value=(
                SimpleNamespace(id=9),
                [],
            )),
            patch(
                "app.main.resolve_ai_selection",
                return_value=("gemini", "gemini-3.5-flash-lite"),
            ),
            patch(
                "app.main.run_agent",
                new_callable=AsyncMock,
                return_value=("Text answer", None),
            ),
            patch("app.main.save_user_message"),
            patch("app.main.generate_speech", side_effect=RuntimeError("TTS unavailable")),
            self.assertLogs("app.main", level="ERROR") as captured_logs,
        ):
            result = asyncio.run(
                voice_chat(
                    request=make_request(),
                    audio=make_upload(b"recording"),
                    conversation_id=9,
                    branch_id=3,
                    provider=None,
                    model=None,
                    conversation_history="[]",
                    db=object(),
                )
            )

        self.assertEqual(result.answer, "Text answer")
        self.assertIsNone(result.audio_base64)
        self.assertIn("audio generation", result.speech_error)
        self.assertRegex(
            "\n".join(captured_logs.output),
            r"Gemini TTS request failed; elapsed=\d+\.\d{3}s",
        )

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
