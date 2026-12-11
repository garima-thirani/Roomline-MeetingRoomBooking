import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from room_booking.ai_extractor import ConversationExtractor
from room_booking.calendar_service import CalendarServiceError, MockCalendar
from room_booking.models import BookingRequest, Room, SlotOption


EQUIPMENT_ALIASES = {
    "projector": ("projector", "projector screen"),
    "whiteboard": ("whiteboard", "white board"),
    "video_conferencing": ("video conferencing", "videoconference", "conference camera", "video call"),
    "extension_cable": ("extension cable", "extension cord", "power extension"),
    "markers": ("markers", "marker", "whiteboard markers"),
    "notebooks": ("notebooks", "notebook", "notepads", "notepad"),
    "pens": ("pens", "pen", "writing pens"),
}
EQUIPMENT_LABELS = {
    "projector": "projector",
    "whiteboard": "whiteboard",
    "video_conferencing": "video conferencing",
    "extension_cable": "extension cable",
    "markers": "markers",
    "notebooks": "notebooks",
    "pens": "pens",
}
EQUIPMENT_CHOICES = ", ".join(EQUIPMENT_LABELS.values())
WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


@dataclass
class DialogueState:
    office_city: str | None = None
    booking_date: date | None = None
    start_time: time | None = None
    capacity: int | None = None
    equipment: set[str] = field(default_factory=set)
    duration_minutes: int | None = None
    end_time: time | None = None
    status: str = "collecting"
    options: tuple[SlotOption, ...] = ()
    chosen_room: Room | None = None
    last_request: BookingRequest | None = None


class BookingAssistant:
    """A deterministic, stateful dialogue manager for the booking task."""

    def __init__(
        self,
        calendar: MockCalendar | None = None,
        state: DialogueState | None = None,
        owner_id: str = "local",
        extractor: ConversationExtractor | None = None,
    ) -> None:
        self.calendar = calendar or MockCalendar()
        self.state = state or DialogueState()
        self.owner_id = owner_id
        self.extractor = extractor or ConversationExtractor()
        self.conversation_history: list[dict[str, str]] = []

    def handle(self, message: str) -> str:
        response = self._handle_turn(message)
        if message.strip():
            self.conversation_history.extend(
                ({"role": "user", "content": message.strip()}, {"role": "assistant", "content": response})
            )
        return response

    def _handle_turn(self, message: str) -> str:
        text = message.strip()
        if not text:
            return "Tell me the date, start time, number of attendees, and any equipment you need."

        lowered = text.lower()
        if lowered in {"my bookings", "show my bookings", "list my bookings"}:
            return self._my_bookings()
        if lowered in {"restart", "start over", "reset"}:
            self.state = DialogueState()
            self.conversation_history.clear()
            return "All right, I cleared this booking. What date, start time, capacity, and equipment do you need?"
        if lowered in {"cancel", "cancel booking", "stop"}:
            self.state.status = "cancelled"
            self.state.chosen_room = None
            self.state.options = ()
            return "I cancelled this unconfirmed booking request. No calendar change was made."

        if self.state.status == "awaiting_confirmation" and self._is_yes(lowered):
            return self._confirm()
        if self.state.status == "awaiting_confirmation" and self._is_no(lowered):
            self.state.status = "collecting"
            self.state.chosen_room = None
            return "No booking was made. Tell me the detail you would like to change, or say 'restart'."
        if self.state.status == "offering_alternatives":
            choice = re.search(r"\b(?:option|slot)\s*(\d+)\b", lowered)
            if choice:
                return self._choose_option(int(choice.group(1)))

        extracted = self.extractor.extract(
            text,
            state=self._state_snapshot(),
            history=self.conversation_history,
        )
        if extracted and extracted.get("intent") == "my_bookings":
            return self._my_bookings()

        errors, changed = self._update_from_text(text)
        if extracted:
            model_errors, model_changed = self._apply_extracted_fields(extracted)
            errors.extend(model_errors)
            changed = changed or model_changed
        errors.extend(self._validate_end_time())
        if errors:
            self.state.status = "collecting"
            self.state.options = ()
            self.state.chosen_room = None
            return " ".join(errors) + " " + self._missing_prompt()
        if changed:
            self.state.status = "collecting"
            self.state.options = ()
            self.state.chosen_room = None

        missing = self._missing_fields()
        if missing:
            return self._missing_prompt()
        if not changed and self.state.status == "cancelled":
            return "This request was cancelled. Say 'restart' to begin another booking."

        return self._check_availability()

    def _state_snapshot(self) -> dict[str, Any]:
        return {
            "dialogue_status": self.state.status,
            "office_city": self.state.office_city,
            "booking_date": self.state.booking_date.isoformat() if self.state.booking_date else None,
            "start_time": self.state.start_time.strftime("%H:%M") if self.state.start_time else None,
            "capacity": self.state.capacity,
            "duration_minutes": self.state.duration_minutes,
            "end_time": self.state.end_time.strftime("%H:%M") if self.state.end_time else None,
            "equipment": sorted(self.state.equipment),
        }

    def _apply_extracted_fields(self, extracted: dict[str, Any]) -> tuple[list[str], bool]:
        errors: list[str] = []
        changed = False

        extracted_city = extracted.get("office_city")
        if extracted_city is not None:
            if extracted_city not in {"Gurugram", "Noida"}:
                errors.append("Please choose one office: Gurugram (GGN) or Noida.")
                self.state.office_city = None
            else:
                self.state.office_city = extracted_city
            changed = True

        extracted_date = extracted.get("booking_date")
        if extracted_date is not None:
            try:
                self.state.booking_date = date.fromisoformat(str(extracted_date))
                changed = True
            except ValueError:
                errors.append("I couldn't validate that date. Please give a calendar date.")
                self.state.booking_date = None

        extracted_time = extracted.get("start_time")
        if extracted_time is not None:
            try:
                candidate_time = time.fromisoformat(str(extracted_time))
            except ValueError:
                candidate_time = None
            if candidate_time is None or not (time(9, 0) <= candidate_time < time(21, 0)):
                self.state.start_time = None
                errors.append("Start times must be between 09:00 and 20:59.")
            else:
                self.state.start_time = candidate_time
            changed = True

        extracted_end = extracted.get("end_time")
        if extracted_end is not None:
            try:
                candidate_end = time.fromisoformat(str(extracted_end))
            except ValueError:
                candidate_end = None
            if candidate_end is None or not (time(9, 1) <= candidate_end <= time(21, 0)):
                self.state.end_time = None
                errors.append("End times must be later than 09:00 and no later than 21:00.")
            else:
                self.state.end_time = candidate_end
                self.state.duration_minutes = None
            changed = True

        extracted_capacity = extracted.get("capacity")
        if extracted_capacity is not None:
            try:
                candidate_capacity = int(extracted_capacity)
            except (TypeError, ValueError):
                candidate_capacity = 0
            if isinstance(extracted_capacity, bool) or not 1 <= candidate_capacity <= 30:
                self.state.capacity = None
                errors.append("Capacity must be between 1 and 30 people.")
            else:
                self.state.capacity = candidate_capacity
            changed = True

        extracted_duration = extracted.get("duration_minutes")
        if extracted_duration is not None:
            try:
                candidate_duration = int(extracted_duration)
            except (TypeError, ValueError):
                candidate_duration = 0
            if isinstance(extracted_duration, bool) or candidate_duration < 1 or candidate_duration > 720:
                errors.append("Meeting duration must be a positive number of minutes and fit within office hours.")
            else:
                self.state.duration_minutes = candidate_duration
                self.state.end_time = None
            changed = True

        extracted_equipment = extracted.get("equipment")
        if extracted_equipment is not None:
            supported = set(EQUIPMENT_ALIASES)
            if not isinstance(extracted_equipment, list) or not all(item in supported for item in extracted_equipment):
                errors.append(f"I couldn't validate the requested amenities. Supported options: {EQUIPMENT_CHOICES}.")
            else:
                self.state.equipment = set(extracted_equipment)
            changed = True

        return errors, changed

    def _update_from_text(self, text: str) -> tuple[list[str], bool]:
        errors: list[str] = []
        changed = False
        parsed_city = self._parse_office_city(text)
        if parsed_city == "ambiguous":
            errors.append("Please choose one office: Gurugram (GGN) or Noida.")
        elif parsed_city is not None:
            self.state.office_city = parsed_city
            changed = True

        parsed_date = self._parse_date(text)
        if parsed_date is not None:
            self.state.booking_date = parsed_date
            changed = True
        elif self._mentions_date(text):
            self.state.booking_date = None
            errors.append("I couldn't validate that date. Use a date like 2026-12-11, tomorrow, or a weekday.")
            changed = True

        time_text = re.sub(
            r"\b(?:until|till|to|ending\s+at|ends?\s+at|end\s+time\s*(?:is|at)?)\s+((?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s*(?:a\.m\.|p\.m\.|am|pm)|(?:[01]?\d|2[0-3]):[0-5]\d)\b",
            "",
            text,
            flags=re.IGNORECASE,
        )
        parsed_time = self._parse_time(time_text)
        awaiting_end_time = self.state.status == "awaiting_end_time"
        bare_end_reply = parsed_time is not None and awaiting_end_time and self._parse_end_time(text) is None
        if bare_end_reply:
            parsed_end = parsed_time
            parsed_time = None
        else:
            parsed_end = self._parse_end_time(text)
        if parsed_time is not None:
            if not (time(9, 0) <= parsed_time < time(21, 0)):
                self.state.start_time = None
                errors.append("Start times must be between 09:00 and 20:59.")
            else:
                self.state.start_time = parsed_time
            changed = True
        elif not bare_end_reply and self._mentions_time(time_text):
            self.state.start_time = None
            errors.append("I couldn't validate that start time. Try a time such as 09:30 or 2 pm.")
            changed = True

        if parsed_end is not None:
            if not (time(9, 1) <= parsed_end <= time(21, 0)):
                self.state.end_time = None
                errors.append("End times must be later than 09:00 and no later than 21:00.")
            else:
                self.state.end_time = parsed_end
                self.state.duration_minutes = None
            changed = True

        parsed_capacity = self._parse_capacity(text)
        if parsed_capacity is not None:
            if not 1 <= parsed_capacity <= 30:
                self.state.capacity = None
                errors.append("Capacity must be between 1 and 30 people.")
            else:
                self.state.capacity = parsed_capacity
            changed = True
        elif self._mentions_capacity(text):
            self.state.capacity = None
            errors.append("I couldn't validate the attendee count. Please give a whole number from 1 to 30.")
            changed = True

        parsed_duration = self._parse_duration(text)
        if parsed_duration is not None:
            if parsed_duration < 1 or parsed_duration > 720:
                errors.append("Meeting duration must be a positive number of minutes and fit within office hours.")
            else:
                self.state.duration_minutes = parsed_duration
                self.state.end_time = None
            changed = True
        elif self._mentions_duration(text):
            errors.append("I couldn't validate that duration. Give an end time or a duration such as 40 minutes or 1.5 hours.")
            changed = True

        parsed_equipment = self._parse_equipment(text)
        if parsed_equipment is not None:
            self.state.equipment = parsed_equipment
            changed = True
        elif self._mentions_equipment(text):
            errors.append(f"Supported amenities are {EQUIPMENT_CHOICES}.")
            changed = True

        return errors, changed

    def _check_availability(self) -> str:
        request = self._request()
        self.state.last_request = request
        try:
            rooms = self.calendar.lookup(request)
            if rooms:
                self.state.chosen_room = rooms[0]
                self.state.status = "awaiting_confirmation"
                room = rooms[0]
                end_time = datetime.combine(request.booking_date, request.start_time) + timedelta(minutes=request.duration_minutes)
                return (
                    f"Available: {room.name} for {request.capacity} people on "
                    f"{request.booking_date:%A, %B %-d, %Y} from {request.start_time:%H:%M} "
                    f"to {end_time:%H:%M} IST ({request.duration_minutes} minutes) "
                    f"at the {request.office_city} office. "
                    f"Equipment: {self._equipment_summary(request.equipment)}. "
                    "Should I confirm this booking? Reply yes or no."
                )

            self.state.options = self.calendar.alternatives(request)
            self.state.chosen_room = None
            if not self.state.options:
                self.state.status = "collecting"
                return "No matching room or nearby available slot was found for those requirements. Change the time, capacity, or equipment and I will check again."

            self.state.status = "offering_alternatives"
            lines = ["That slot is unavailable. Here are the nearest available options on the same date:"]
            for index, option in enumerate(self.state.options, start=1):
                first_room = option.rooms[0].name
                remaining = len(option.rooms) - 1
                room_summary = first_room if remaining == 0 else f"{first_room} + {remaining} more rooms"
                lines.append(f"{index}. {option.start_time:%H:%M} ({room_summary}, {request.office_city})")
            lines.append("")
            lines.append("Choose an option number, or tell me a different date or time.")
            return "\n".join(lines)
        except CalendarServiceError as exc:
            self.state.status = "collecting"
            return f"The mock calendar could not complete the lookup: {exc}"

    def _confirm(self) -> str:
        if self.state.last_request is None or self.state.chosen_room is None:
            self.state.status = "collecting"
            return "I don't have a confirmed slot ready. Please provide the booking details again."
        try:
            record = self.calendar.book(self.state.last_request, self.state.chosen_room.room_id, self.owner_id)
        except CalendarServiceError as exc:
            self.state.status = "collecting"
            self.state.chosen_room = None
            return f"I couldn't complete the booking: {exc} Please give me another time to check."
        self.state.status = "confirmed"
        return (
            f"Booking confirmed. ID: {record['booking_id']}. {record['room_name']} on "
            f"{self.state.office_city}, "
            f"{self.state.last_request.booking_date:%A, %B %-d, %Y}, "
            f"{record['start']}–{record['end']} IST ({record['duration_minutes']} minutes) "
            f"for {record['capacity']} people. "
            f"Equipment: {self._equipment_summary(self.state.last_request.equipment)}."
        )

    def _choose_option(self, number: int) -> str:
        if number < 1 or number > len(self.state.options):
            return f"Please choose an option from 1 to {len(self.state.options)}, or give me a different time."
        option = self.state.options[number - 1]
        duration_minutes = self.state.last_request.duration_minutes if self.state.last_request else self.state.duration_minutes
        self.state.start_time = option.start_time
        self.state.duration_minutes = duration_minutes
        self.state.end_time = None
        self.state.chosen_room = option.rooms[0]
        self.state.last_request = self._request()
        self.state.status = "awaiting_confirmation"
        return (
            f"Option {number} selected: {self.chosen_room_name} at the {self.state.office_city} office on "
            f"{self.state.booking_date:%A, %B %-d, %Y} at {self.state.start_time:%H:%M} "
            f"for {self.state.duration_minutes} minutes "
            f"for {self.state.capacity} people. Should I confirm it? Reply yes or no."
        )

    @property
    def chosen_room_name(self) -> str:
        return self.state.chosen_room.name if self.state.chosen_room else ""

    def _request(self) -> BookingRequest:
        assert self.state.booking_date is not None
        assert self.state.start_time is not None
        assert self.state.capacity is not None
        if self.state.end_time is not None:
            start = datetime.combine(self.state.booking_date, self.state.start_time)
            end = datetime.combine(self.state.booking_date, self.state.end_time)
            duration_minutes = int((end - start).total_seconds() // 60)
        else:
            assert self.state.duration_minutes is not None
            duration_minutes = self.state.duration_minutes
        return BookingRequest(
            booking_date=self.state.booking_date,
            start_time=self.state.start_time,
            capacity=self.state.capacity,
            equipment=frozenset(self.state.equipment),
            duration_minutes=duration_minutes,
            office_city=self.state.office_city,
        )

    def _missing_fields(self) -> list[str]:
        missing = [
            label for value, label in (
                (self.state.office_city, "office"),
                (self.state.booking_date, "date"),
                (self.state.start_time, "start time"),
                (self.state.capacity, "number of attendees"),
            ) if value is None
        ]
        if not missing and self.state.end_time is None and self.state.duration_minutes is None:
            missing.append("end time")
        return missing

    def _missing_prompt(self) -> str:
        missing = self._missing_fields()
        if missing == ["end time"]:
            self.state.status = "awaiting_end_time"
            return (
                "What end time should I use? Give me any end time or a meeting duration. "
                "The meeting must finish by 21:00 IST."
            )
        if "office" in missing:
            question = "Which office should I search: Gurugram (GGN) or Noida?"
            other_missing = [field for field in missing if field != "office"]
            if other_missing:
                question += " I also need the " + ", ".join(other_missing) + "."
            question += " "
        else:
            question = "What " + ", ".join(missing) + " do you need? " if missing else "Please provide the corrected details. "
        return question + f"Amenities include {EQUIPMENT_CHOICES}."

    @staticmethod
    def _parse_office_city(text: str) -> str | None:
        lowered = text.lower()
        mentions_gurugram = bool(re.search(r"\b(?:gurugram|gurgaon|ggn)\b", lowered))
        mentions_noida = bool(re.search(r"\bnoida\b", lowered))
        if mentions_gurugram and mentions_noida:
            return "ambiguous"
        if mentions_gurugram:
            return "Gurugram"
        if mentions_noida:
            return "Noida"
        return None

    def _validate_end_time(self) -> list[str]:
        if self.state.start_time is None:
            return []
        start = datetime.combine(date.today(), self.state.start_time)
        if self.state.end_time is not None:
            end = datetime.combine(date.today(), self.state.end_time)
            if end <= start:
                return ["The end time must be later than the start time on the same day."]
            if end.time() > time(21, 0):
                return ["The meeting must finish by 21:00 IST."]
            self.state.duration_minutes = int((end - start).total_seconds() // 60)
            return []
        if self.state.duration_minutes is not None:
            end = start + timedelta(minutes=self.state.duration_minutes)
            if end.time() > time(21, 0):
                return ["The meeting must finish by 21:00 IST. Choose an earlier start or shorter duration."]
        return []

    @staticmethod
    def _parse_date(text: str) -> date | None:
        iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
        if iso:
            try:
                return date.fromisoformat(iso.group(1))
            except ValueError:
                return None
        lowered = text.lower()
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        if re.search(r"\btoday\b", lowered):
            return today
        if re.search(r"\btomorrow\b", lowered):
            return today + timedelta(days=1)
        for weekday, index in WEEKDAYS.items():
            if re.search(rf"\b{weekday}s?\b", lowered):
                days_ahead = (index - today.weekday()) % 7
                if days_ahead == 0 and re.search(r"\bnext\b", lowered):
                    days_ahead = 7
                return today + timedelta(days=days_ahead)
        return None

    @staticmethod
    def _parse_time(text: str) -> time | None:
        match = re.search(r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(a\.m\.|p\.m\.|am|pm)\b", text, re.IGNORECASE)
        if match:
            hour = int(match.group(1)) % 12
            if match.group(3).lower().startswith("p"):
                hour += 12
            return time(hour, int(match.group(2) or 0))
        match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
        if match:
            return time(int(match.group(1)), int(match.group(2)))
        return None

    @classmethod
    def _parse_end_time(cls, text: str) -> time | None:
        match = re.search(
            r"\b(?:until|till|to|ending\s+at|ends?\s+at|end\s+time\s*(?:is|at)?)\s+((?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s*(?:a\.m\.|p\.m\.|am|pm)|(?:[01]?\d|2[0-3]):[0-5]\d)\b",
            text,
            re.IGNORECASE,
        )
        return cls._parse_time(match.group(1)) if match else None

    @staticmethod
    def _parse_capacity(text: str) -> int | None:
        match = re.search(r"\b(\d+)\s*(?:people|persons|attendees|participants|pax)\b", text, re.IGNORECASE)
        if not match:
            match = re.search(r"\bfor\s+(\d+)(?!\s*(?:minutes?|mins?|hours?|hrs?)\b)\b", text, re.IGNORECASE)
        if not match:
            match = re.search(r"\bcapacity\s*(?:of\s*)?(\d+)\b", text, re.IGNORECASE)
        return int(match.group(1)) if match else None

    @staticmethod
    def _parse_duration(text: str) -> int | None:
        lowered = text.lower()
        if re.search(r"\bhalf an hour\b", lowered):
            return 30
        word_hour = re.search(r"\bfor\s+(?:an?|one)\s+hour\b", lowered)
        if word_hour:
            return 60
        match = re.search(
            r"\b(?:(?:for|lasting|duration(?:\s+of)?|make it|change to)\s+)?(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?)\b",
            lowered,
        )
        if not match:
            return None
        amount = float(match.group(1))
        minutes = amount * 60 if match.group(2).startswith(("hour", "hr")) else amount
        return int(minutes) if minutes.is_integer() else -1

    @staticmethod
    def _parse_equipment(text: str) -> set[str] | None:
        lowered = text.lower()
        found = {
            canonical for canonical, aliases in EQUIPMENT_ALIASES.items()
            if any(re.search(rf"\b{re.escape(alias)}\b", lowered) for alias in aliases)
        }
        if found:
            return found
        if re.search(r"\b(?:none|no equipment|without equipment)\b", lowered):
            return set()
        return None

    @staticmethod
    def _mentions_date(text: str) -> bool:
        lowered = text.lower()
        return bool(re.search(r"\b(?:date|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|on)\b|\b20\d{2}-", lowered))

    @staticmethod
    def _mentions_time(text: str) -> bool:
        return bool(re.search(r"\b(?:time|at)\b|\b\d{1,2}(?::\d{2})?\s*(?:a\.m\.|p\.m\.|am|pm)\b", text, re.IGNORECASE))

    @staticmethod
    def _mentions_capacity(text: str) -> bool:
        return bool(
            re.search(r"\b(?:people|persons|attendees|participants|pax|capacity)\b", text, re.IGNORECASE)
            or re.search(r"\bfor\s+\d+(?!\s*(?:minutes?|mins?|hours?|hrs?)\b)\b", text, re.IGNORECASE)
        )

    @staticmethod
    def _mentions_equipment(text: str) -> bool:
        lowered = text.lower()
        return bool(
            re.search(
                r"\bequipment\b|\b(?:microphone|mic|speaker|monitor|television|tv|camera|hdmi|refreshments?|snacks?|water|tea|coffee|catering)\b",
                lowered,
            )
        ) and not re.search(r"\b(?:none|no equipment|without equipment)\b", lowered)

    @staticmethod
    def _mentions_duration(text: str) -> bool:
        return bool(re.search(r"\b(?:duration|\d+(?:\.\d+)?\s*(?:minutes?|mins?|hours?|hrs?))\b", text, re.IGNORECASE))

    @staticmethod
    def _is_yes(text: str) -> bool:
        return text in {"yes", "y", "confirm", "confirmed", "book it", "please book", "yes please"}

    @staticmethod
    def _is_no(text: str) -> bool:
        return text in {"no", "n", "don't book", "do not book", "not now"}

    @staticmethod
    def _equipment_summary(equipment: set[str] | frozenset[str]) -> str:
        return ", ".join(EQUIPMENT_LABELS[item] for item in sorted(equipment)) or "none"

    def _my_bookings(self) -> str:
        bookings = self.calendar.bookings_for(self.owner_id)
        if not bookings:
            return "You don't have any confirmed bookings yet."
        lines = ["Your confirmed bookings:"]
        for booking in bookings:
            lines.append(
                f"- {booking['booking_id']}: {booking['room_name']} on {booking['date']} "
                f"from {booking['start']} to {booking['end']} ({booking['duration_minutes']} minutes)."
            )
        return "\n".join(lines)