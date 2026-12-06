"""Minimal Hindi text-to-speech smoke call for Sarvam AI."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError
from sarvamai.play import save


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env", override=False)


def main() -> None:
    api_key = os.environ.get("SARVAM_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("SARVAM_API_KEY is missing from the project .env file.")
    client = SarvamAI(api_subscription_key=api_key, timeout=35.0)
    try:
        response = client.text_to_speech.convert(
            text="अगर आपकी EMI की अपने आप होने वाली पेमेंट फेल हो जाती है, तो हर बार ₹590 और GST का जुर्माना देना होगा।",
            language_code="hi-IN",
            model="bulbul:v4-flash",
            speaker="roopa_hi_narration",
        )
        output = ROOT / ".finclause-data" / "sarvam_first_call.wav"
        output.parent.mkdir(parents=True, exist_ok=True)
        save(response, str(output))
        print(f"Hindi audio saved to {output}")
    except ApiError as exc:
        raise SystemExit(f"Sarvam TTS failed with HTTP status {exc.status_code}.") from None
    except Exception:
        raise SystemExit("Sarvam TTS failed. Check the backend network and SDK configuration.") from None


if __name__ == "__main__":
    main()
