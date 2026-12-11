import unittest
from datetime import date, time

from room_booking.calendar_service import CalendarServiceError, MockCalendar
from room_booking.models import BookingRequest


TEST_DATE = date(2026, 12, 11)


class MockCalendarTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calendar = MockCalendar()
        for room in self.calendar.rooms:
            self.calendar.reservations.append(
                {
                    "date": TEST_DATE.isoformat(),
                    "start": "10:00",
                    "end": "11:00",
                    "room_id": room.room_id,
                    "booking_id": None,
                }
            )

    def request(self, start: str, capacity: int = 8, equipment: frozenset[str] = frozenset()) -> BookingRequest:
        return BookingRequest(TEST_DATE, time.fromisoformat(start), capacity, equipment, duration_minutes=60)

    def test_lookup_filters_room_capacity_and_equipment(self) -> None:
        rooms = self.calendar.lookup(self.request("09:00", equipment=frozenset({"projector"})))
        self.assertEqual(
            {room.room_id for room in rooms},
            {"GGN-02", "GGN-03", "NOI-02", "NOI-03"},
        )

    def test_room_capacities_are_four_eight_and_ten_per_city(self) -> None:
        capacities = {}
        for room in self.calendar.rooms:
            city = room.location.split("·", 1)[0].strip()
            capacities.setdefault(city, []).append(room.capacity)
        self.assertEqual(
            {city: sorted(room_capacities) for city, room_capacities in capacities.items()},
            {"Gurugram": [4, 8, 10], "Noida": [4, 8, 10]},
        )

    def test_lookup_detects_seeded_conflict_and_adjacent_slot(self) -> None:
        self.assertEqual(self.calendar.lookup(self.request("10:00")), ())
        self.assertEqual(len(self.calendar.lookup(self.request("11:00"))), 4)

    def test_alternatives_include_only_available_compatible_slots(self) -> None:
        options = self.calendar.alternatives(self.request("10:00", equipment=frozenset({"projector"})))
        self.assertTrue(options)
        self.assertTrue(all(option.rooms for option in options))
        self.assertTrue(all(all("projector" in room.equipment for room in option.rooms) for option in options))
        self.assertNotIn(time(10, 0), {option.start_time for option in options})

    def test_book_writes_record_and_rechecks_before_second_write(self) -> None:
        request = self.request("09:00")
        room = self.calendar.lookup(request)[0]
        record = self.calendar.book(request, room.room_id)
        self.assertTrue(record["booking_id"].startswith("MRB-20261211-"))
        self.assertIn(record, self.calendar.reservations)
        with self.assertRaises(CalendarServiceError):
            self.calendar.book(request, room.room_id)

    def test_custom_minute_booking_allows_adjacent_slot_and_tracks_owner(self) -> None:
        first_request = BookingRequest(TEST_DATE, time(9, 7), 4, duration_minutes=17)
        room = next(room for room in self.calendar.lookup(first_request) if room.room_id == "GGN-02")
        record = self.calendar.book(first_request, room.room_id, owner_id="owner-a")
        self.assertEqual(record["end"], "09:24")
        self.assertEqual(record["duration_minutes"], 17)
        self.assertEqual(len(self.calendar.bookings_for("owner-a")), 1)
        self.assertEqual(self.calendar.bookings_for("owner-b"), ())

        next_request = BookingRequest(TEST_DATE, time(9, 24), 4, duration_minutes=13)
        self.assertIn(room, self.calendar.lookup(next_request))

    def test_lookup_rejects_slots_outside_hours_but_accepts_any_minute(self) -> None:
        self.assertEqual(self.calendar.lookup(self.request("08:45", capacity=4)), ())
        self.assertEqual(self.calendar.lookup(BookingRequest(TEST_DATE, time(20, 45), 4, duration_minutes=20)), ())
        self.assertTrue(self.calendar.lookup(BookingRequest(TEST_DATE, time(20, 42), 4, duration_minutes=18)))

    def test_company_catalog_has_exactly_three_rooms_per_requested_city(self) -> None:
        city_counts = {}
        names_by_city = {}
        buildings_by_city = {}
        for room in self.calendar.rooms:
            city = room.location.split("·", 1)[0].strip()
            city_counts[city] = city_counts.get(city, 0) + 1
            names_by_city.setdefault(city, set()).add(room.name)
            buildings_by_city.setdefault(city, set()).add(room.location.split("·", 2)[1].strip())
        self.assertEqual(city_counts, {"Gurugram": 3, "Noida": 3})
        self.assertEqual(names_by_city["Gurugram"], {"GGN 01", "GGN 02", "GGN 03"})
        self.assertEqual(names_by_city["Noida"], {"NOI 01", "NOI 02", "NOI 03"})
        self.assertEqual(len(buildings_by_city["Gurugram"]), 1)
        self.assertEqual(len(buildings_by_city["Noida"]), 1)


if __name__ == "__main__":
    unittest.main()