from dataclasses import dataclass, field
from datetime import date, time


@dataclass(frozen=True)
class BookingRequest:
    booking_date: date
    start_time: time
    capacity: int
    equipment: frozenset[str] = field(default_factory=frozenset)
    duration_minutes: int = 0
    office_city: str | None = None


@dataclass(frozen=True)
class Room:
    room_id: str
    name: str
    capacity: int
    equipment: frozenset[str]
    location: str = ""


@dataclass(frozen=True)
class SlotOption:
    start_time: time
    rooms: tuple[Room, ...]