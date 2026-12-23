#!/usr/bin/env python3
"""Provision an original Gemini voice for Frieren. This operation is billable."""
import argparse
import base64
import wave
from pathlib import Path

import frieren_tts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm-billed-operation",
        action="store_true",
        help="Confirm that Google bills voice design for input and generated sample audio.",
    )
    parser.add_argument(
        "--sample-output",
        default="frieren_voice_sample.wav",
        help="Path for the generated preview WAV (default: frieren_voice_sample.wav).",
    )
    args = parser.parse_args()
    if not args.confirm_billed_operation:
        parser.error("Voice design has a charge. Re-run with --confirm-billed-operation after reviewing Google Cloud pricing.")

    result = frieren_tts.create_designed_voice()
    voice_id = result["id"]
    sample = result.get("sampleAudio") or result.get("sample_audio") or {}
    encoded = sample.get("data")
    mime = str(sample.get("mimeType") or sample.get("mime_type") or "").lower()
    if encoded:
        audio = base64.b64decode(encoded, validate=True)
        output = Path(args.sample_output)
        output.parent.mkdir(parents=True, exist_ok=True)
        if mime.startswith("audio/l16"):
            with wave.open(str(output), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(24000)
                wav.writeframes(audio)
        elif mime.startswith("audio/wav") or audio.startswith(b"RIFF"):
            output.write_bytes(audio)
        else:
            raise SystemExit("Voice was created, but the preview format is unsupported: " + mime)
        print("Preview saved to: " + str(output))
    print("Voice created successfully.")
    print("Set this Render environment variable: FRIEREN_TTS_VOICE_ID=" + voice_id)
    usage = result.get("usage")
    if usage:
        print("Provider-reported usage: " + str(usage))


if __name__ == "__main__":
    main()
