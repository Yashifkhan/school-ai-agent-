
from google import genai
from google.genai import types
from pathlib import Path
import os
import mimetypes
from dotenv import load_dotenv


# ----------------------------------
# 1. Project paths
# ----------------------------------

# stt_test.py is inside server/app/voice/
# parents[2] points to server/

BASE_DIR = Path(__file__).resolve().parents[2]

ENV_PATH = BASE_DIR / ".env"
load_dotenv(ENV_PATH)


# ----------------------------------
# 2. Audio file configuration
# ----------------------------------

AUDIO_FILENAME = "tts_output.wav"

audio_path = BASE_DIR / "data" / AUDIO_FILENAME

if not audio_path.exists():
    raise FileNotFoundError(
        f"Audio file not found: {audio_path}"
    )

# Detect MIME type from file extension
mime_type, _ = mimetypes.guess_type(str(audio_path))

if mime_type is None:
    raise ValueError("Could not determine audio MIME type")

ALLOWED_AUDIO_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp4",
    "audio/ogg",
    "audio/webm",
    "audio/flac"
}

if mime_type not in ALLOWED_AUDIO_TYPES:
    raise ValueError(f"Unsupported audio format: {mime_type}")


# ----------------------------------
# 3. Read audio file
# ----------------------------------

with open(audio_path, "rb") as audio_file:
    audio_bytes = audio_file.read()

if not audio_bytes:
    raise ValueError("Audio file is empty")

print("Audio file:", audio_path.name)
print("Audio size:", len(audio_bytes), "bytes")
print("Audio MIME type:", mime_type)


# ----------------------------------
# 4. Gemini configuration
# ----------------------------------

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing in .env")

if not GEMINI_MODEL:
    raise ValueError("GEMINI_MODEL is missing in .env")


# ----------------------------------
# 5. Transcription prompt
# ----------------------------------

TRANSCRIPTION_PROMPT = """
You are a speech-to-text transcription system.

Your task is to transcribe the provided audio.

Rules:
1. Return only the spoken words.
2. Do not summarize the audio.
3. Do not answer questions spoken in the audio.
4. Do not translate the spoken language.
5. Preserve the original language.
6. Preserve English and Hindi code-switching.
7. Keep names, student IDs, numbers and school terms
   as accurately as possible.
8. Do not invent words that are not audible.
9. If there is no intelligible speech, return an empty
   transcription.

Provide a verbatim transcription.
"""


# ----------------------------------
# 6. STT service function
# ----------------------------------

def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str
) -> str:

    client = genai.Client(
        api_key=GEMINI_API_KEY
    )

    audio_part = types.Part.from_bytes(
        data=audio_bytes,
        mime_type=mime_type
    )

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[
            TRANSCRIPTION_PROMPT,
            audio_part
        ],
        config=types.GenerateContentConfig(
            temperature=0
        )
    )

    if not response.text:
        return ""

    return response.text.strip()


# ----------------------------------
# 7. Direct STT testing
# ----------------------------------

if __name__ == "__main__":

    print("\nSending audio to Gemini...")

    transcription = transcribe_audio(
        audio_bytes=audio_bytes,
        mime_type=mime_type
    )

    print("\n========== STT RESULT ==========")
    print(transcription)
    print("================================")
