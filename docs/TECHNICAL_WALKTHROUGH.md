# Roomline Technical Walkthrough

## Runtime Flow

1. `app.py` loads the private `.env`, configures Streamlit, and gets the process-shared `MockCalendar`.
2. Streamlit session state creates an owner ID and one `BookingAssistant` plus transcript per conversation.
3. The user submits a message. The UI appends it, shows the thinking spinner, and calls `BookingAssistant.handle`.
4. The assistant checks direct commands first, then asks Gemini to interpret recent context when a key is configured. Local parsing and validation remain authoritative.
5. The assistant requires an office, date, start time, attendee count, and end time or duration. It validates the values before it builds a `BookingRequest`.
6. `MockCalendar.lookup` filters to that city, required capacity, requested amenities, office hours, and non-overlapping reservations.
7. An available room is offered for explicit yes/no confirmation. If the time is busy, alternatives are searched within the same city and still require confirmation.
8. `MockCalendar.book` rechecks availability, adds an in-memory booking record, and returns it for the assistant's confirmation message.

The checked-in catalog has three rooms per office, sized for 4, 8, and 10 people. Gurugram aliases are `Gurugram`, `Gurgaon`, and `GGN`; Noida is `Noida`. Display names are `GGN 01` through `GGN 03` and `NOI 01` through `NOI 03`. The room directory filters inventory; it does not calculate free windows. The catalog starts with no reservations. Tests and the conflict demo add synthetic reservations only to their own in-memory calendars.

## `app.py`

- `get_shared_calendar()` is decorated with `st.cache_resource`, so sessions in one running app process share the same mock calendar.
- `start_conversation()` creates an independent assistant and transcript, inserts them at the top of the sidebar history, and activates the new conversation.
- `conversation_title(message)` collapses whitespace and truncates the first user message for the sidebar label.
- Module-level startup loads `.env`, configures a wide/minimal-toolbar Streamlit page, initializes the session owner and conversations, and selects the active conversation.
- Sidebar rendering switches conversations, starts a new one, lists amenities and booking rules, and shows the active Gemini model or a missing-key notice.
- The Book a room tab renders saved chat messages, assigns the user a Material person icon, accepts a natural-language message, displays `Roomline is thinking...`, invokes the assistant, saves the response, and reruns the page.
- The My bookings tab calls `calendar.bookings_for(owner_id)` and displays only confirmed bookings owned by that browser session.
- The Meeting rooms tab filters the room inventory by office, attendee capacity, and amenities. It displays each matching room's name, location, capacity, and amenities.

## `room_booking/assistant.py`

- `DialogueState` stores the selected city, meeting fields, workflow status, alternatives, selected room, and last request.
- `BookingAssistant.__init__()` wires a calendar, state, owner ID, and Gemini/local extractor.
- `handle(message)` calls `_handle_turn`, then appends the user and assistant messages to contextual history.
- `_handle_turn(message)` routes empty input, booking-list requests, restart/cancel, confirmation replies, alternative choices, extraction, local parsing, validation, missing-field prompts, and availability checks.
- `_state_snapshot()` serializes the current state for Gemini without exposing calendar internals.
- `_apply_extracted_fields(extracted)` validates Gemini's date, times, capacity, duration, and amenity values before applying them.
- `_update_from_text(text)` parses locally, including Gurugram/GGN and Noida, and rejects ambiguous offices or invalid values.
- `_check_availability()` builds a request, asks the calendar for compatible rooms, offers a confirmation or city-scoped alternatives, and handles calendar errors.
- `_confirm()` writes only after explicit confirmation; it handles write-time conflicts and formats the booking ID and summary.
- `_choose_option(number)` validates the selected alternative and moves the conversation to the confirmation state without writing.
- `chosen_room_name` exposes the chosen room's display name, or an empty string when no room is selected.
- `_request()` converts the validated dialogue state into a typed `BookingRequest`, calculating duration from end time when needed.
- `_missing_fields()` lists required details; `_missing_prompt()` asks for the office and other missing values, or specifically asks for an end time when that is the only missing item.
- `_validate_end_time()` ensures end time/duration follows the start and finishes by 21:00 IST.
- `_parse_office_city()` maps office aliases to canonical city values and identifies requests naming both cities.
- `_parse_date()` handles ISO dates, today/tomorrow, and weekdays in India Standard Time.
- `_parse_time()` parses 12-hour and 24-hour times; `_parse_end_time()` recognizes explicit end-time phrasing.
- `_parse_capacity()` reads attendee counts; `_parse_duration()` reads whole-minute or hour durations; `_parse_equipment()` maps supported amenity aliases.
- `_mentions_date()`, `_mentions_time()`, `_mentions_capacity()`, `_mentions_equipment()`, and `_mentions_duration()` detect invalid or unsupported mentions so they are not silently ignored.
- `_is_yes()` and `_is_no()` recognize confirmation replies; `_equipment_summary()` formats selected amenities; `_my_bookings()` formats the current owner's booking records.

## `room_booking/ai_extractor.py`

- `ConversationExtractor.__init__()` reads only `GEMINI_API_KEY` and `GEMINI_MODEL`; without a key, the provider is reported as unconfigured.
- `enabled` reports whether a Gemini key is present.
- `extract(message, state, history)` builds the slot-extraction instructions, supplies up to 10 history messages plus current state, and returns `None` when Gemini is unavailable so the assistant can use local parsing.
- `_extract_gemini(...)` calls Google's Interactions API with a JSON schema and `store=False`, parses the JSON object, and sanitizes API errors so keys are not included in messages.

The model only interprets language. Python owns city normalization, value validation, capacity and amenity checks, availability, alternative selection, and writes.

## `room_booking/models.py`

- `BookingRequest` carries the validated date, start, capacity, amenities, duration, and office city.
- `Room` carries a catalog ID, display name, capacity, amenities, and location.
- `SlotOption` carries an alternative start time and rooms available at that time.

## `room_booking/calendar_service.py`

- `CalendarServiceError` represents a user-safe calendar-operation failure.
- `MockCalendar.__init__()` loads the room fixture; the `reservations` key is optional and defaults to an empty list.
- `lookup(request)` rejects invalid intervals, then filters by city, capacity, amenities, and overlap.
- `alternatives(request, limit)` searches nearby 15-minute offsets and preserves the requested city, capacity, and amenities.
- `book(request, room_id, owner_id)` locks writes, rechecks lookup, and appends a booking record only when still available.
- `bookings_for(owner_id)` returns copies of confirmed records for one owner.
- `_is_valid_slot(request)` enforces 09:00-21:00 office hours and positive duration.
- `_is_room_free(room, request)` applies the interval overlap rule against reservations.

## `demo_scenarios.py`

- `LocalExtractor.extract(...)` deliberately returns no model result, keeping the five demos deterministic and offline.
- `run_scenario(title, steps, verify)` creates a fresh calendar/assistant, optionally seeds the Noida conflict for the edge case, runs each turn, and asserts the resulting state.
- `main()` defines exactly five scenarios: GGN capacity 4, Noida capacity 8 with missing details, corrected GGN capacity 10, negative Noida capacity 11, and a city-scoped Noida conflict that remains unwritten before confirmation.
- `_seed_city_conflicts(calendar, city)` adds one synthetic 10:00-11:00 reservation for each room in the selected city; it never edits `data/calendar.json`.
- `_require(condition, message)` fails the demo immediately when an expected result is not true.

## Tests and Commands

- `tests/test_ai_extractor.py` mocks Gemini and checks structured output, the required office field, errors/key redaction, and the no-key fallback.
- `tests/test_booking_assistant.py` covers city parsing, missing details, corrections, invalid values, amenities, alternatives, ownership, and explicit confirmation.
- `tests/test_calendar_service.py` covers city/capacity/amenity filtering, overlaps, alternatives, write-time rechecks, and the six-room capacity catalog.
- `tests/test_demo_scenarios.py` checks that all five offline scenarios report success.

Run the reproducible checks from the repository root:

```bash
python -m unittest discover -s tests -v
python demo_scenarios.py
```