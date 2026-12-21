import base64
import logging
import os
import time

from google import genai
from google.genai import types

from app.services.ai_models import (
    VOICE_TRANSCRIPTION_MODEL_ID,
    VOICE_TTS_MODEL_ID,
)

VOICE_API_TIMEOUT_MS = 15_000
VOICE_API_RETRY_ATTEMPTS = 1


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

TRANSCRIPTION_PROMPT = """
Transcribe the provided audio verbatim. Return only the spoken words, preserve
the original language and any English/Hindi code-switching, and do not answer
or summarize the spoken question. Return an empty string if no speech is
intelligible.
"""

SPEECH_STYLE = (
    "Speak in a clear, friendly, natural Indian English accent at a moderate "
    "pace. Pronounce student IDs and school-related terms clearly."
)
VOICE_NAME = "Kore"


def _gemini_api_key() -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    return api_key


def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str,
    trace_id: str = "untracked",
) -> str:
    model = os.getenv("GEMINI_TRANSCRIBE_MODEL") or VOICE_TRANSCRIPTION_MODEL_ID

    started_at = time.perf_counter()
    logger.info(
        "Voice trace [%s]: sending audio to Gemini STT; model=%s bytes=%d mime=%s",
        trace_id,
        model,
        len(audio_bytes),
        mime_type,
    )
    client = genai.Client(
        api_key=_gemini_api_key(),
        http_options=types.HttpOptions(
            timeout=VOICE_API_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(
                attempts=VOICE_API_RETRY_ATTEMPTS,
            ),
        ),
    )
    audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)
    response = client.models.generate_content(
        model=model,
        contents=[TRANSCRIPTION_PROMPT, audio_part],
        config=types.GenerateContentConfig(temperature=0),
    )
    transcription = response.text.strip() if response.text else ""
    logger.info(
        "Voice trace [%s]: Gemini STT response received; "
        "transcript_chars=%d elapsed=%.3fs",
        trace_id,
        len(transcription),
        time.perf_counter() - started_at,
    )
    return transcription


def generate_speech(text: str, trace_id: str = "untracked") -> bytes:
    model = os.getenv("GEMINI_TTS_MODEL") or VOICE_TTS_MODEL_ID
    started_at = time.perf_counter()
    logger.info(
        "Voice trace [%s]: sending text to Gemini TTS; model=%s text_chars=%d",
        trace_id,
        model,
        len(text),
    )
    client = genai.Client(
        api_key=_gemini_api_key(),
        http_options=types.HttpOptions(
            api_version="v1beta",
            timeout=VOICE_API_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(
                attempts=VOICE_API_RETRY_ATTEMPTS,
            ),
        ),
    )
    response = client.interactions.create(
        model=model,
        input=[
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": text,
                        "annotations": [
                            {"type": "speech_metadata", "style": SPEECH_STYLE}
                        ],
                    }
                ],
            }
        ],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": VOICE_NAME}]},
    )
    if not response.output_audio or not response.output_audio.data:
        raise RuntimeError("Gemini did not return audio data.")
    audio_bytes = base64.b64decode(response.output_audio.data)
    logger.info(
        "Voice trace [%s]: Gemini TTS audio received; "
        "audio_bytes=%d elapsed=%.3fs",
        trace_id,
        len(audio_bytes),
        time.perf_counter() - started_at,
    )
    return audio_bytes
