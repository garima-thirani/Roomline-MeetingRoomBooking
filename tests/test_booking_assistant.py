import unittest
from datetime import date

from room_booking.assistant import BookingAssistant
from room_booking.calendar_service import MockCalendar


TEST_DATE = "2026-12-11"


def gurugram_assistant(calendar, **kwargs):
    assistant = BookingAssistant(calendar=calendar, **kwargs)
    assistant.state.office_city = "Gurugram"
    return assistant


def seed_demo_conflicts(calendar):
    for room in calendar.rooms:
        calendar.reservations.append(
            {
                "date": TEST_DATE,
                "start": "10:00",
                "end": "11:00",
                "room_id": room.room_id,
                "booking_id": None,
            }
        )


class StubExtractor:
    enabled = True
    model = "test-model"
    last_error = None

    def __init__(self) -> None:
        self.calls = []

    def extract(self, message, state, history):
        self.calls.append((message, state, list(history)))
        if message == "make it 11:15 instead":
            return {
                "intent": "booking",
                "booking_date": state["booking_date"],
                "start_time": "11:15",
                "end_time": "12:15",
                "capacity": state["capacity"],
                "duration_minutes": None,
                "equipment": state["equipment"],
            }
        return None


class BookingAssistantTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calendar = MockCalendar()
        seed_demo_conflicts(self.calendar)
        self.assistant = gurugram_assistant(calendar=self.calendar)

    def test_extracts_multiple_details_and_checks_calendar(self) -> None:
        response = self.assistant.handle(f"Book a room on {TEST_DATE} at 09:00 until 09:59 for 8 people with a projector")
        self.assertIn("Available: GGN 02", response)
        self.assertIn("Gurugram office", response)
        self.assertEqual(self.assistant.state.booking_date, date.fromisoformat(TEST_DATE))
        self.assertEqual(self.assistant.state.capacity, 8)
        self.assertEqual(self.assistant.state.equipment, {"projector"})
        self.assertEqual(self.assistant.state.status, "awaiting_confirmation")

    def test_requires_office_when_booking_details_are_complete(self) -> None:
        assistant = BookingAssistant(calendar=self.calendar, extractor=StubExtractor())
        response = assistant.handle(f"Book a room on {TEST_DATE} at 09:00 until 10:00 for 8 people")
        self.assertIn("Gurugram (GGN) or Noida", response)
        self.assertIsNone(assistant.state.chosen_room)

    def test_gurugram_alias_and_noida_select_their_own_rooms(self) -> None:
        ggn_assistant = BookingAssistant(calendar=self.calendar, extractor=StubExtractor())
        ggn_response = ggn_assistant.handle(f"Book a room in GGN on {TEST_DATE} at 09:00 until 10:00 for 8 people")
        self.assertIn("Available: GGN 02", ggn_response)
        self.assertEqual(ggn_assistant.state.office_city, "Gurugram")

        noida_assistant = BookingAssistant(calendar=self.calendar, extractor=StubExtractor())
        noida_response = noida_assistant.handle(f"Book a room in Noida on {TEST_DATE} at 09:00 until 10:00 for 8 people")
        self.assertIn("Available: NOI 02", noida_response)
        self.assertNotIn("GGN 02", noida_response)
        self.assertEqual(noida_assistant.state.office_city, "Noida")

    def test_noida_alternatives_do_not_include_gurugram_rooms(self) -> None:
        assistant = BookingAssistant(calendar=self.calendar, extractor=StubExtractor())
        response = assistant.handle(f"Book a room in Noida on {TEST_DATE} at 10:00 until 11:00 for 8 people")
        self.assertIn("nearest available options", response)
        self.assertTrue(assistant.state.options)
        for option in assistant.state.options:
            self.assertTrue(option.rooms)
            self.assertTrue(all(room.location.startswith("Noida") for room in option.rooms))

    def test_generic_need_word_does_not_require_equipment(self) -> None:
        response = self.assistant.handle(f"I need a room on {TEST_DATE} at 09:00 until 10:00 for 8 people")
        self.assertIn("Available:", response)
        self.assertEqual(self.assistant.state.equipment, set())

    def test_start_without_end_asks_for_end_and_does_not_assume_duration(self) -> None:
        response = self.assistant.handle(f"Book a room on {TEST_DATE} at 14:00 for 5 people")
        self.assertIn("What end time should I use?", response)
        self.assertIn("any end time or a meeting duration", response)
        self.assertNotIn("10:00, 10:30, or 11:00", response)
        self.assertIsNone(self.assistant.state.duration_minutes)
        self.assertNotEqual(self.assistant.state.status, "awaiting_confirmation")

    def test_followup_custom_end_time_uses_prior_date_start_and_attendees(self) -> None:
        custom_date = "2026-12-12"
        self.assistant.handle(f"Book a room on {custom_date} at 09:07 for 8 people")
        response = self.assistant.handle("10:23")
        self.assertIn("09:07 to 10:23 IST (76 minutes)", response)
        self.assertEqual(self.assistant.state.start_time.strftime("%H:%M"), "09:07")
        self.assertEqual(self.assistant.state.end_time.strftime("%H:%M"), "10:23")

    def test_ai_receives_pending_end_time_state_for_bare_time_reply(self) -> None:
        extractor = StubExtractor()
        assistant = gurugram_assistant(calendar=self.calendar, extractor=extractor)
        assistant.handle(f"Book a room on 2026-12-12 at 09:07 for 8 people")
        assistant.handle("10:23")
        self.assertEqual(extractor.calls[-1][1]["dialogue_status"], "awaiting_end_time")

    def test_followup_custom_duration_accepts_non_quarter_hour_minutes(self) -> None:
        self.assistant.handle(f"Book a room on {TEST_DATE} at 09:07 for 8 people")
        response = self.assistant.handle("make it 37 minutes")
        self.assertIn("09:07 to 09:44 IST (37 minutes)", response)

    def test_contextual_ai_extractor_receives_previous_turn_and_updates_correction(self) -> None:
        extractor = StubExtractor()
        assistant = gurugram_assistant(calendar=self.calendar, extractor=extractor)
        assistant.handle(f"{TEST_DATE} at 09:00 until 10:00 for 8 people")
        response = assistant.handle("make it 11:15 instead")
        self.assertIn("11:15", response)
        self.assertEqual(assistant.state.start_time.strftime("%H:%M"), "11:15")
        _, state, history = extractor.calls[-1]
        self.assertEqual(state["start_time"], "09:00")
        self.assertEqual(history[-2]["content"], f"{TEST_DATE} at 09:00 until 10:00 for 8 people")

    def test_invalid_ai_extracted_slot_is_still_rejected(self) -> None:
        class InvalidExtractor(StubExtractor):
            def extract(self, message, state, history):
                return {
                    "intent": "booking",
                    "booking_date": None,
                    "start_time": "22:00",
                    "capacity": 8,
                    "duration_minutes": 60,
                    "equipment": [],
                }

        assistant = gurugram_assistant(calendar=self.calendar, extractor=InvalidExtractor())
        response = assistant.handle(f"{TEST_DATE} at 09:00 for 8 people")
        self.assertIn("09:00 and 20:59", response)
        self.assertIsNone(assistant.state.start_time)

    def test_asks_for_missing_details_across_turns(self) -> None:
        first = self.assistant.handle("Please book a meeting room")
        second = self.assistant.handle(f"{TEST_DATE} at 09:00")
        third = self.assistant.handle("for 5 people, no equipment, until 10:00")
        self.assertIn("date", first)
        self.assertIn("number of attendees", second)
        self.assertIn("Available:", third)

    def test_correction_updates_time_and_rechecks(self) -> None:
        self.assistant.handle(f"{TEST_DATE} at 09:00 for 2 hours for 8 people with a projector")
        response = self.assistant.handle("Make it 11:00 instead")
        self.assertIn("Available:", response)
        self.assertEqual(self.assistant.state.start_time.strftime("%H:%M"), "11:00")
        self.assertEqual(self.assistant.state.status, "awaiting_confirmation")

    def test_quarter_hour_duration_and_requested_amenities(self) -> None:
        response = self.assistant.handle(
            f"{TEST_DATE} at 09:15 for 8 people for 45 minutes with an extension cable, markers, notebooks, and pens"
        )
        self.assertIn("09:15 to 10:00 IST (45 minutes)", response)
        self.assertEqual(
            self.assistant.state.equipment,
            {"extension_cable", "markers", "notebooks", "pens"},
        )
        self.assertEqual(self.assistant.state.duration_minutes, 45)

    def test_duration_defaults_to_one_hour_and_can_be_corrected_at_closing_time(self) -> None:
        first = self.assistant.handle(f"{TEST_DATE} at 20:30 for 8 people")
        self.assertIn("What end time should I use?", first)
        updated = self.assistant.handle("Make it 30 minutes")
        self.assertIn("20:30 to 21:00 IST (30 minutes)", updated)
        self.assertEqual(self.assistant.state.status, "awaiting_confirmation")

    def test_duration_can_use_any_whole_minute_value(self) -> None:
        response = self.assistant.handle(f"{TEST_DATE} at 09:00 for 8 people for 20 minutes")
        self.assertIn("09:00 to 09:20 IST (20 minutes)", response)
        self.assertEqual(self.assistant.state.status, "awaiting_confirmation")

    def test_each_booking_is_listed_only_for_its_owner(self) -> None:
        owner_assistant = gurugram_assistant(calendar=self.calendar, owner_id="owner-a")
        owner_assistant.handle(f"{TEST_DATE} at 09:00 until 10:00 for 8 people")
        owner_assistant.handle("yes")
        self.assertIn("MRB-20261211-", owner_assistant.handle("show my bookings"))
        other_assistant = gurugram_assistant(calendar=self.calendar, owner_id="owner-b")
        self.assertIn("don't have any confirmed bookings", other_assistant.handle("show my bookings"))

    def test_date_correction_rechecks_and_offers_alternatives(self) -> None:
        self.assistant.handle(f"{TEST_DATE} at 09:00 until 10:00 for 8 people")
        response = self.assistant.handle(f"Change it to {TEST_DATE} at 10:00 until 11:00")
        self.assertIn("unavailable", response)
        self.assertIn("11:00", response)
        self.assertEqual(self.assistant.state.status, "offering_alternatives")

    def test_conflict_choice_requires_confirmation_before_write(self) -> None:
        response = self.assistant.handle(f"{TEST_DATE} at 10:00 until 11:00 for 8 people")
        self.assertIn("unavailable", response)
        count_before = len(self.calendar.reservations)
        selected = self.assistant.handle("option 1")
        self.assertIn("Should I confirm", selected)
        self.assertEqual(len(self.calendar.reservations), count_before)
        confirmed = self.assistant.handle("yes")
        self.assertIn("Booking confirmed. ID: MRB-20261211-", confirmed)
        self.assertEqual(len(self.calendar.reservations), count_before + 1)

    def test_declining_confirmation_does_not_write(self) -> None:
        self.assistant.handle(f"{TEST_DATE} at 09:00 until 10:00 for 8 people")
        count_before = len(self.calendar.reservations)
        response = self.assistant.handle("no")
        self.assertIn("No booking was made", response)
        self.assertEqual(len(self.calendar.reservations), count_before)

    def test_invalid_capacity_is_rejected_and_not_retained(self) -> None:
        response = self.assistant.handle(f"{TEST_DATE} at 09:00 for 50 people")
        self.assertIn("between 1 and 30", response)
        self.assertIsNone(self.assistant.state.capacity)

    def test_invalid_time_is_rejected(self) -> None:
        response = self.assistant.handle(f"{TEST_DATE} at 08:45 for 4 people")
        self.assertIn("09:00 and 20:59", response)
        self.assertIsNone(self.assistant.state.start_time)

    def test_unsupported_equipment_is_not_silently_accepted(self) -> None:
        response = self.assistant.handle(f"{TEST_DATE} at 09:00 for 4 people with a microphone")
        self.assertIn("Supported amenities", response)
        self.assertNotEqual(self.assistant.state.status, "awaiting_confirmation")

    def test_removed_refreshments_are_rejected(self) -> None:
        response = self.assistant.handle(f"{TEST_DATE} at 09:00 for 4 people with refreshments")
        self.assertIn("Supported amenities", response)
        self.assertNotIn("refreshments", self.assistant.state.equipment)

    def test_room_capacity_and_equipment_are_checked(self) -> None:
        response = self.assistant.handle(f"{TEST_DATE} at 09:00 until 10:00 for 30 people with video conferencing")
        self.assertIn("No matching room", response)
        self.assertEqual(self.assistant.state.status, "collecting")

    def test_restart_clears_dialogue_state(self) -> None:
        self.assistant.handle(f"{TEST_DATE} at 09:00 for 8 people")
        response = self.assistant.handle("restart")
        self.assertIn("cleared this booking", response)
        self.assertIsNone(self.assistant.state.booking_date)
        self.assertEqual(self.assistant.state.status, "collecting")


if __name__ == "__main__":
    unittest.main()