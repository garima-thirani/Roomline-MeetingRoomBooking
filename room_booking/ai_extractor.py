import json
import os
import re
from typing import Any


class ConversationExtractor:
    """Use Gemini for contextual slot extraction with a local-parser fallback."""

    def __init__(self) -> None:
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.provider = "gemini" if self.gemini_api_key else "none"
        self.model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        self.last_error: str | None = None

    @property
    def enabled(self) -> bool:
        return bool(self.gemini_api_key)

    def extract(
        self,
        message: str,
        state: dict[str, Any],
        history: list[dict[str, str]],
    ) -> dict[str, Any] | None:
        """Extract explicit or context-resolved booking fields; return None if unavailable."""
        self.last_error = None
        if not self.enabled:
            return None

        system_message = (
            "You extract meeting booking intent and slots from a conversation. "
            "Use prior turns and current state to resolve corrections such as 'make it Friday' or 'change that to 45 minutes'. "
            "If current state dialogue_status is awaiting_end_time, interpret a bare time in the latest message as end_time, not start_time. "
            "Recognize Gurugram, Gurgaon, and GGN as Gurugram; recognize Noida as Noida. "
            "Return only a JSON object with keys intent, office_city, booking_date, start_time, end_time, capacity, duration_minutes, equipment. "
            "office_city must be Gurugram or Noida when explicitly stated, otherwise null. "
            "intent is booking, my_bookings, or other. Normalize dates to YYYY-MM-DD and times to 24-hour HH:MM. "
            "Use null for a field not stated or resolved by the latest message. equipment is null when not discussed, "
            "an empty array when the user explicitly requests no amenities, or an array containing only these canonical values: "
            "projector, whiteboard, video_conferencing, extension_cable, markers, notebooks, pens. "
            "Do not invent a date, attendee count, or requested amenity. "
            "Return end_time when the user gives an end time; otherwise return duration_minutes only when a duration is stated. "
            "Do not assume a meeting length when neither is stated. Duration is an integer number of minutes and may be any positive whole-minute value. "
            "Be conservative: latest user text changes only what it specifies."
        )
        conversation = history[-10:]
        return self._extract_gemini(system_message, message, state, conversation)

    def _extract_gemini(
        self,
        system_message: str,
        message: str,
        state: dict[str, Any],
        history: list[dict[str, str]],
    ) -> dict[str, Any] | None:
        try:
            from google import genai

            client = genai.Client(api_key=self.gemini_api_key)
            response = client.interactions.create(
                model=self.model,
                input=json.dumps(
                    {
                        "current_booking_state": state,
                        "recent_conversation": history,
                        "latest_user_message": message,
                    },
                    ensure_ascii=True,
                ),
                system_instruction=system_message,
                generation_config={"temperature": 0},
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": {
                        "type": "object",
                        "properties": {
                            "intent": {"type": ["string", "null"]},
                            "office_city": {
                                "type": ["string", "null"],
                                "enum": ["Gurugram", "Noida", None],
                            },
                            "booking_date": {"type": ["string", "null"]},
                            "start_time": {"type": ["string", "null"]},
                            "end_time": {"type": ["string", "null"]},
                            "capacity": {"type": ["integer", "null"]},
                            "duration_minutes": {"type": ["integer", "null"]},
                            "equipment": {
                                "type": ["array", "null"],
                                "items": {
                                    "type": "string",
                                    "enum": [
                                        "projector",
                                        "whiteboard",
                                        "video_conferencing",
                                        "extension_cable",
                                        "markers",
                                        "notebooks",
                                        "pens",
                                    ],
                                },
                            },
                        },
                        "required": [
                            "intent",
                            "office_city",
                            "booking_date",
                            "start_time",
                            "end_time",
                            "capacity",
                            "duration_minutes",
                            "equipment",
                        ],
                    },
                },
                store=False,
            )
            if not response.output_text:
                raise ValueError("Gemini returned an empty response.")
            result = json.loads(response.output_text)
            if not isinstance(result, dict):
                raise ValueError("Gemini response was not a JSON object.")
            return result
        except Exception as exc:
            code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            detail = getattr(exc, "message", None) or str(exc)
            detail = " ".join(str(detail).split())
            detail = detail.replace(self.gemini_api_key, "[redacted]")
            detail = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "[redacted key]", detail)
            status = f", HTTP {code}" if code else ""
            self.last_error = (
                f"Gemini extraction unavailable ({type(exc).__name__}{status}): "
                f"{detail[:240]}. Using the local parser."
            )
            return None