
import os
import base64
from pathlib import Path
from dotenv import load_dotenv
from google import genai
import subprocess


# ----------------------------------
# 1. Project paths
# ----------------------------------

# server/app/voice/tts_test.py
# parents[2] = server/

BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(BASE_DIR / ".env")


# ----------------------------------
# 2. Gemini configuration
# ----------------------------------

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

GEMINI_MODEL = "gemini-3.8-flash-tts"

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing in .env")


# Explicitly use v1beta for TTS API compatibility.
client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options={"api_version": "v1beta"}
)


# ----------------------------------
# 3. Dummy text
# ----------------------------------

TEXT_TO_SPEAK = """
Hello and welcome to EduPilot School Assistant.

Your school management system helps you check student
attendance, fee payments, transport information, and
academic records.

For example, you can ask:
What is the fee status of student STU001?

I am here to help you with your school-related questions.
thank you sir jii,
"""


# ----------------------------------
# 4. TTS configuration
# ----------------------------------

VOICE_NAME = "Kore"

SPEECH_STYLE = """
Speak in a clear, friendly and natural Indian English
accent. Use a moderate speaking speed and pronounce
student IDs and school-related terms clearly.
"""


# ----------------------------------
# 5. Generate speech
# ----------------------------------

def generate_speech(text: str) -> bytes:

    response = client.interactions.create(
        model=GEMINI_MODEL,

        input=[
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": text,
                        "annotations": [
                            {
                                "type": "speech_metadata",
                                "style": SPEECH_STYLE
                            }
                        ]
                    }
                ]
            }
        ],

        response_format={
            "type": "audio"
        },

        generation_config={
            "speech_config": [
                {
                    "voice": VOICE_NAME
                }
            ]
        }
    )

    if not response.output_audio or not response.output_audio.data:
        raise ValueError("Gemini did not return audio data")

    # Decode Base64 audio into binary bytes
    audio_bytes = base64.b64decode(
        response.output_audio.data
    )

    return audio_bytes



def speak_response(response_text: str):

    if not response_text.strip():
        print("No response text to speak.")
        return

    print("\nGenerating speech...")

    audio_bytes = generate_speech(response_text)

    output_path = BASE_DIR / "data" / "tts_output.wav"

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(output_path, "wb") as audio_file:
        audio_file.write(audio_bytes)

    print("Audio generated:", output_path)

    # Automatically play audio on macOS
    subprocess.run(
        ["afplay", str(output_path)],
        check=True
    )

    print("Speech playback completed.")


# ----------------------------------
# 6. Direct TTS testing
# ----------------------------------


if __name__ == "__main__":

    # Simulate a response received from Gemini
    gemini_response = """
    my name is yashif,
    i am a gen ai engineer and working on school saa product,
    """

    speak_response(gemini_response)
