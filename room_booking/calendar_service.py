import json
from datetime import datetime, time, timedelta
from pathlib import Path
from threading import RLock
from typing import Any

from room_booking.models import BookingRequest, Room, SlotOption


class CalendarServiceError(RuntimeError):
    """Raised when the mock calendar cannot complete an operation."""


class MockCalendar:
    """In-memory calendar backed by a checked-in synthetic fixture."""

    OPEN_TIME = time(9, 0)
    CLOSE_TIME = time(21, 0)
    SUGGESTION_STEP_MINUTES = 15

    def __init__(self, fixture_path: str | Path | None = None) -> None:
        path = Path(fixture_path) if fixture_path else Path(__file__).parent.parent / "data" / "calendar.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CalendarServiceError("The synthetic calendar fixture could not be loaded.") from exc

        self.rooms = tuple(
            Room(
                room_id=row["id"],
                name=row["name"],
                capacity=int(row["capacity"]),
                equipment=frozenset(row["equipment"]),
                location=row.get("location", ""),
            )
            for row in data["rooms"]
        )
        self.company = data.get("company", "Meeting Rooms")
        self.reservations: list[dict[str, Any]] = list(data.get("reservations", []))
        self._write_lock = RLock()

    def lookup(self, request: BookingRequest) -> tuple[Room, ...]:
        """Return rooms that fit and are free for the requested interval."""
        if not self._is_valid_slot(request):
            return ()
        compatible = [
            room for room in self.rooms
            if room.capacity >= request.capacity
            and request.equipment <= room.equipment
            and (
                request.office_city is None
                or room.location.split("·", 1)[0].strip() == request.office_city
            )
        ]
        return tuple(room for room in compatible if self._is_room_free(room, request))

    def alternatives(self, request: BookingRequest, limit: int = 4) -> tuple[SlotOption, ...]:
        options: list[SlotOption] = []
        for distance in range(self.SUGGESTION_STEP_MINUTES, 121, self.SUGGESTION_STEP_MINUTES):
            for offset in (distance, -distance):
                candidate = datetime.combine(request.booking_date, request.start_time) + timedelta(minutes=offset)
                candidate_request = BookingRequest(
                    booking_date=request.booking_date,
                    start_time=candidate.time(),
                    capacity=request.capacity,
                    equipment=request.equipment,
                    duration_minutes=request.duration_minutes,
                    office_city=request.office_city,
                )
                available = self.lookup(candidate_request)
                if available:
                    options.append(SlotOption(start_time=candidate.time(), rooms=available))
                if len(options) == limit:
                    return tuple(options)
        return tuple(options)

    def book(self, request: BookingRequest, room_id: str, owner_id: str = "anonymous") -> dict[str, Any]:
        """Write a confirmed booking, rechecking availability immediately first."""
        with self._write_lock:
            room = next((candidate for candidate in self.rooms if candidate.room_id == room_id), None)
            if room is None or room not in self.lookup(request):
                raise CalendarServiceError("That room or time is no longer available. Please check the calendar again.")

            day_key = request.booking_date.isoformat()
            count = sum(1 for row in self.reservations if row.get("date") == day_key and row.get("booking_id")) + 1
            booking_id = f"MRB-{request.booking_date:%Y%m%d}-{count:03d}"
            end_time = datetime.combine(request.booking_date, request.start_time) + timedelta(minutes=request.duration_minutes)
            record = {
                "booking_id": booking_id,
                "owner_id": owner_id,
                "date": day_key,
                "start": request.start_time.strftime("%H:%M"),
                "end": end_time.strftime("%H:%M"),
                "duration_minutes": request.duration_minutes,
                "room_id": room.room_id,
                "room_name": room.name,
                "location": room.location,
                "capacity": request.capacity,
                "equipment": sorted(request.equipment),
            }
            self.reservations.append(record)
            return record

    def bookings_for(self, owner_id: str) -> tuple[dict[str, Any], ...]:
        """Return confirmed bookings created by one app session."""
        return tuple(
            dict(row) for row in self.reservations
            if row.get("booking_id") and row.get("owner_id") == owner_id
        )

    def _is_valid_slot(self, request: BookingRequest) -> bool:
        start = datetime.combine(request.booking_date, request.start_time)
        end = start + timedelta(minutes=request.duration_minutes)
        return (
            start >= datetime.combine(request.booking_date, self.OPEN_TIME)
            and request.duration_minutes >= 1
            and end <= datetime.combine(request.booking_date, self.CLOSE_TIME)
        )

    def _is_room_free(self, room: Room, request: BookingRequest) -> bool:
        requested_start = datetime.combine(request.booking_date, request.start_time)
        requested_end = requested_start + timedelta(minutes=request.duration_minutes)
        for reservation in self.reservations:
            if reservation.get("room_id") != room.room_id or reservation.get("date") != request.booking_date.isoformat():
                continue
            reserved_start = datetime.combine(request.booking_date, time.fromisoformat(reservation["start"]))
            reserved_end = datetime.combine(request.booking_date, time.fromisoformat(reservation["end"]))
            if requested_start < reserved_end and reserved_start < requested_end:
                return False
        return True