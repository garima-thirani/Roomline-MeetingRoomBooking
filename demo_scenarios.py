"""Run five representative conversations through the real booking components."""

from collections.abc import Callable

from room_booking.assistant import BookingAssistant
from room_booking.calendar_service import MockCalendar


class LocalExtractor:
    enabled = False
    provider = "none"
    model = "local parser"
    last_error = None

    def extract(self, message, state, history):
        return None


def run_scenario(title: str, steps: list[str], verify: Callable[[BookingAssistant], None]) -> None:
    calendar = MockCalendar()
    if "conflict" in title.lower():
        _seed_city_conflicts(calendar, "Noida")
    assistant = BookingAssistant(calendar=calendar, extractor=LocalExtractor())
    print(f"\n## {title}")
    for message in steps:
        response = assistant.handle(message)
        print(f"User: {message}")
        print(f"Roomline: {response}")
    verify(assistant)
    print("Scenario result: PASS")


def main() -> None:
    run_scenario(
        "UC1 - Gurugram 4-seat room and confirmation",
        [
            "Book a room in GGN on 2026-12-12 from 09:00 to 10:00 for 4 people with a projector",
            "yes",
        ],
        lambda assistant: _require(
            assistant.state.status == "confirmed" and assistant.state.chosen_room.name == "GGN 01",
            "Gurugram 4-seat booking was not confirmed in GGN 01",
        ),
    )
    run_scenario(
        "UC2 - Noida 8-seat request collected over multiple turns",
        [
            "I need a meeting room in Noida for 8 people",
            "2026-12-11 at 09:00 with a whiteboard",
            "until 10:00",
            "yes",
        ],
        lambda assistant: _require(
            assistant.state.status == "confirmed" and assistant.state.chosen_room.name == "NOI 02",
            "Noida 8-seat booking was not confirmed in NOI 02",
        ),
    )
    run_scenario(
        "UC3 - Correct a Gurugram 10-seat booking time",
        [
            "Book a room in Gurugram on 2026-12-11 at 09:00 for 2 hours for 10 people with a projector",
            "Make it 11:00 instead",
            "yes",
        ],
        lambda assistant: _require(
            assistant.state.status == "confirmed"
            and assistant.state.start_time.strftime("%H:%M") == "11:00"
            and assistant.state.chosen_room.name == "GGN 03",
            "Corrected 10-seat booking was not confirmed in GGN 03",
        ),
    )
    run_scenario(
        "UC4 - Negative case: no room fits 11 Noida attendees",
        ["Book a room in Noida on 2026-12-12 from 09:00 to 10:00 for 11 people"],
        lambda assistant: _require(
            assistant.state.status == "collecting"
            and assistant.state.chosen_room is None
            and not assistant.calendar.bookings_for(assistant.owner_id),
            "The unsupported capacity must not produce or write a booking",
        ),
    )
    run_scenario(
        "UC5 - Edge case: Noida conflict offers a city-scoped choice but does not write",
        [
            "Book a room in Noida on 2026-12-11 from 10:00 to 11:00 for 8 people with a projector",
            "option 1",
        ],
        lambda assistant: _require(
            assistant.state.status == "awaiting_confirmation"
            and assistant.state.chosen_room is not None
            and assistant.state.chosen_room.location.startswith("Noida")
            and not assistant.calendar.bookings_for(assistant.owner_id),
            "The Noida alternative must remain unbooked until explicit confirmation",
        ),
    )


def _seed_city_conflicts(calendar: MockCalendar, city: str) -> None:
    for room in calendar.rooms:
        room_city = room.location.split("·", 1)[0].strip()
        if room_city == city:
            calendar.reservations.append(
                {
                    "date": "2026-12-11",
                    "start": "10:00",
                    "end": "11:00",
                    "room_id": room.room_id,
                    "booking_id": None,
                }
            )


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


if __name__ == "__main__":
    main()