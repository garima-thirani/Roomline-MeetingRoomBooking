# Phase I Technical Report: Roomline Meeting Room Booking Assistant

## Cover and Group Identification

- Course: Conversational AI (S1-26_AIMLCZG521)
- Project allocation: Group 169 — Meeting Room Booking Assistant
- Phase: I — Core Implementation
- Member 1 / registration number: P1 — Name: ___ · Reg. no.: ___
- Member 2 / registration number: P2 — Name: ___ · Reg. no.: ___
- Member 3 / registration number: P3 — Name: ___ · Reg. no.: ___
- Member 4 / registration number: P4 — Name: ___ · Reg. no.: ___
- Repository link: ___ (GitHub)
- Microsoft Stream link (institutional access tested): ___
- Report date: ___

## Abstract

Roomline is a task-oriented conversational assistant for booking meeting rooms in Optum's Gurugram (GGN) and Noida offices. A user describes a meeting (office, date, start/end time, attendee count, equipment) in natural language, and the assistant keeps these constraints in a multi-turn dialogue state, asks for missing or invalid values, validates them locally, checks room fit and calendar availability, offers same-city alternative slots when the requested slot is busy, and creates a booking only after an explicit yes/no confirmation, returning a booking ID.

The application combines a deterministic Python dialogue manager with an optional Gemini-based contextual extractor (Google `google-genai` SDK Interactions API) for interpreting follow-ups and corrections. A Streamlit frontend provides per-session chat memory, a personal bookings view, and a filterable room inventory. Room and booking data live in a checked-in synthetic JSON fixture and an in-memory mock calendar, making all behavior reproducible without real calendar credentials.

Target users are office staff arranging in-office meetings. Measurable success criteria include: correct extraction and retention of booking fields across turns, rejection of unsupported values (capacity above the catalog, out-of-hours times, unknown amenities), no calendar write before explicit confirmation, correct handling of a negative no-fit case and a city-scoped conflict edge case, passage of 38 unit tests and 5 deterministic demo scenarios, and a working Streamlit interface.

## 1. Problem Statement

### (a) Domain and problem
Domain: workplace/meeting-room facilities management for Optum's Gurugram and Noida offices. Problem: employees must find an available room matching a date, time, headcount, and equipment list across a small catalog of six rooms (three per city, sized for 4, 8, and 10 attendees). A manual form-based workflow forces users to re-enter all constraints when any one changes and offers no conversational context or confirmation guardrail.

### (b) Intended users
Office staff, team leads, and student/project teams who need to reserve a meeting room for an in-office session at the Gurugram or Noida Optum offices. Users may know only part of the booking details at first and need to refine them across turns.

### (c) Why a conversational interface is useful
A conversational interface lets users supply several constraints in a single message, fill in missing values in follow-up turns, correct earlier answers (for example, "make it 11:00 instead") without restarting, and receive a targeted confirmation prompt before any reservation is written. It reduces form fatigue and prevents premature or incorrect bookings.

### (d) In-scope and out-of-scope functions
In scope:
- Collect office (Gurugram/GGN/Gurgaon or Noida), date, start time, end time or duration, attendee capacity (1–30), and supported equipment through dialogue.
- Maintain dialogue state across turns; resolve corrections using prior context.
- Local validation of every extracted or typed value before calendar lookup.
- Room fit filtering by city, capacity, and amenities; interval-overlap availability against the in-memory calendar.
- Same-city alternative slots when the requested time is busy.
- Explicit yes/no confirmation; write to mock calendar only after confirmation; return a booking ID.
- Personal bookings view (per browser session/owner) and a filterable room-inventory directory.
- Deterministic offline fallback when no Gemini key is configured.

Out of scope:
- Real corporate calendar integration, authentication, persistent database, confirmed-booking cancellation, production security/rate limiting/monitoring, arbitrary equipment outside the supported catalog, and multi-tenant concurrency controls. The language model interprets language only; all room decisions are made by validated local Python code.

### (e) Measurable success criteria
1. Extract and retain office, date, start time, capacity, and end time/duration across a multi-turn dialogue.
2. Ask for missing fields and reject invalid/unsupported values without silently accepting them.
3. Enforce city-scoped room fit (4/8/10-seat tiers), equipment compatibility, and 09:00–21:00 IST office hours.
4. Correctly handle at least one negative no-fit case (e.g., 11 attendees) and one city-scoped conflict edge case without writing before confirmation.
5. Perform zero calendar writes before an explicit yes; return an MRB booking ID after confirmation.
6. Pass 38 unit tests and 5 deterministic demo scenarios (UC1–UC5).
7. Provide a working Streamlit interface reachable via `streamlit run app.py`.

## 2. Requirements and Objectives

Functional requirements (from the acceptance evidence):
- R1: Multi-turn state — the assistant preserves office, date, time, capacity, duration, equipment, and workflow status across turns.
- R2: Office-aware lookup — Gurugram (GGN/Gurgaon) and Noida are recognized; city scopes room search and alternatives.
- R3: Validation — dates, times, capacity (1–30), duration, and supported amenities are validated locally; invalid values are rejected and not retained.
- R4: Availability and alternatives — compatible free rooms are offered; busy slots trigger same-city nearby alternatives.
- R5: Confirmation gate — a booking is written only after explicit confirmation, with a write-time recheck.
- R6: Transparency — a booking ID and summary are returned; personal bookings and room inventory are viewable.

Objectives:
1. Extract booking fields from a multi-detail message and preserve them across turns.
2. Ask for missing office/date/time/capacity/end time and reject invalid or unsupported values.
3. Enforce city, room capacity (4, 8, or 10), and equipment compatibility from the six-room fixture.
4. Demonstrate a no-fit negative case and a city-scoped conflict edge case with alternatives.
5. Make no calendar write before explicit confirmation; after confirmation, return a booking ID from the mock service.
6. Pass the unit suite and five deterministic demo scenarios and provide a working Streamlit interface.

## 3. Conversational Use Cases

| ID | Goal | User input and prior context | Expected system action | Expected response | Success condition |
|----|------|-----------------------------|------------------------|-------------------|-------------------|
| UC1 | Confirm a Gurugram 4-seat booking | `Book a room in GGN on 2026-12-12 from 09:00 to 10:00 for 4 people with a projector`; then `yes` | Resolve GGN to Gurugram, filter by capacity/equipment, wait for confirmation, then write | Offer GGN 01 and return an MRB booking ID after yes | Booking record exists only after confirmation |
| UC2 | Complete a Noida 8-seat request over multiple turns | `I need a meeting room in Noida for 8 people`; then date/start/amenity, end time, `yes` | Keep city and attendee state while asking only missing fields | Offer NOI 02 and confirm after yes | Follow-ups preserve Noida and select an 8-seat-compatible room |
| UC3 | Correct a Gurugram 10-seat booking | `Book a room in Gurugram on 2026-12-11 at 09:00 for 2 hours for 10 people`; then `Make it 11:00 instead`, `yes` | Update start and re-run city-scoped lookup | Offer GGN 03 at corrected time and confirm after yes | Corrected time appears in the booking record |
| UC4 | Negative: reject an attendee count above catalog capacity | `Book a room in Noida on 2026-12-12 from 09:00 to 10:00 for 11 people` | Find no compatible room; do not write | Explain no room matches and invite changed requirements | No room or booking is returned |
| UC5 | Edge: handle a Noida conflict without premature write | `Book a room in Noida on 2026-12-11 from 10:00 to 11:00 for 8 people`; then `option 1` | Demo-only reservations trigger Noida alternatives; selecting an option still waits for yes | Show Noida-only alternatives and confirmation prompt | No booking exists before explicit confirmation |

UC2 is the multi-turn scenario; UC3 is the user-correction scenario; UC4 and UC5 are negative/edge cases.


## 4. Architecture and Data Flow

Figure 1 — Annotated user-to-response pipeline:

```mermaid
flowchart TD
    User((User)) -->|1. natural-language message| UI[Streamlit UI + per-session chat history]
    UI -->|2. handle(message)| Assistant[BookingAssistant + DialogueState]
    Assistant -->|3a. Gemini extraction (when key configured)| Extractor[ConversationExtractor / google-genai Interactions API]
    Extractor -->|structured JSON slots| Assistant
    Assistant -->|3b. local parsing + validation| Validate[Local validation]
    Validate -->|missing/invalid| Clarify[Targeted clarification question]
    Validate -->|complete| Lookup[MockCalendar lookup]
    Lookup -->|busy| Alternatives[Same-city alternative-slot search]
    Alternatives --> Clarify
    Lookup -->|free| Confirm[Explicit yes/no confirmation gate]
    Confirm -->|edit/no| Assistant
    Confirm -->|yes| Write[Recheck + mock booking write]
    Write --> Response[Booking ID + summary]
    Clarify --> UI
    Response --> UI
```

Figure 1 labels each stage of the pipeline. Data flows from the user through the Streamlit UI into the dialogue manager; the manager optionally calls Gemini for contextual slot extraction, but Python validation owns all room decisions. The `DialogueState` holds office, date, start/end time, capacity, duration, equipment, status, alternatives, selected room, and last request. The mock calendar applies city/capacity/amenity filtering and interval-overlap checks, rechecks availability before writing, and returns confirmed records.

Module interfaces:

| Module | Responsibility and interface |
|--------|------------------------------|
| `app.py` | Streamlit UI; per-session owner/conversation state; calls `BookingAssistant.handle(message)`; renders chat with user avatar and typing hint; bookings and room-inventory tabs |
| `room_booking/assistant.py` | `BookingAssistant.handle(text) -> str`; turn controller combining extraction/parsing, state updates, validation, clarification, confirmation gate |
| `room_booking/ai_extractor.py` | `ConversationExtractor.extract(message, state, history) -> dict | None`; Gemini Interactions API with JSON schema and `store=False`; local-parser fallback |
| `room_booking/calendar_service.py` | `MockCalendar`: `lookup`, `alternatives(limit)`, `book`, `bookings_for`; room fit, overlap, write-time recheck |
| `room_booking/models.py` | Immutable `BookingRequest`, `Room`, `SlotOption` records |
| `data/calendar.json` | Six Gurugram/Noida rooms (4/8/10 capacity), loaded at service init |
| `tests/` | Behavior assertions against dialogue state and mock-service records |
| `demo_scenarios.py` | Five offline end-to-end conversations with assertions |

## 5. Design Choices and Technology Decision Table

| Choice | Reason | Trade-off |
|--------|--------|-----------|
| Python 3.10+ | Readable implementation; standard-library date handling; built-in `unittest` | Regex date/time coverage intentionally narrow |
| Streamlit | Runnable chat UI with session state; minimal setup; wide layout | Not a multi-user production web service; state resets on process restart |
| Gemini contextual extraction + local state machine | Interprets flexible language and corrections while keeping room decisions testable and locally validated | Requires a Gemini API key for model-based interpretation; model availability/cost are deployment concerns |
| `google-genai` Interactions API with JSON schema + `store=False` | Structured slot extraction; stateless calls avoid retaining conversation on the provider side | Depends on an external model and network for AI-enhanced interpretation |
| JSON demo fixture + in-memory mock calendar | Reproducible lookup/write without real calendar credentials or side effects | Data is illustrative, not synchronized with a real calendar; resets on restart |
| Deterministic local parser fallback | Works with no API key; keeps demos and CI hermetic | Covers common phrasings only; not every paraphrase |

Dialogue state/context design: `DialogueState` is a dataclass carrying all booking fields plus workflow status (`collecting`, `awaiting_end_time`, `awaiting_confirmation`, `offering_alternatives`, `confirmed`, `cancelled`). Each Streamlit conversation owns one `BookingAssistant` and transcript; the sidebar switches between conversations in the current browser session.


## 6. Evaluation Metrics (Justified)

Because Roomline is a task-oriented, tool-using booking assistant rather than a free-form chatbot, evaluation focuses on task completion, correctness of constraints, and the confirmation guardrail rather than on fluency alone. Metrics are justified by the application requirements (correct booking, no premature writes, graceful handling of invalid input).

| Metric | Definition / how measured | Justification | Target |
|--------|--------------------------|---------------|--------|
| Task completion rate | % of demo scenarios (UC1–UC5) reaching the expected terminal state (confirmed / correctly rejected / correctly offered alternatives) | Directly measures whether the assistant accomplishes the booking task | 5/5 (100%) |
| Field extraction accuracy | % of required booking fields (office, date, start time, capacity, end time/duration) correctly retained across turns | Measures dialogue-state tracking and correction handling | 100% on scripted scenarios |
| Confirmation-guardrail compliance | % of calendar writes preceded by an explicit user `yes` and a write-time availability recheck | Core safety requirement: no booking without consent | 100% |
| Invalid-input rejection rate | % of edge/negative inputs (capacity > 10, out-of-hours time, unknown amenity, no office) rejected and not retained | Measures robustness to bad input | 100% on defined edge cases |
| Localization correctness | % of responses scoped to the requested city (no cross-city rooms in Noida lookups) | Requirement: city scopes lookup and alternatives | 100% |
| Test pass rate | % of unit tests passing (`python -m unittest discover -s tests`) | Reproducible correctness evidence | 38/38 |
| Deterministic demo pass rate | % of `demo_scenarios.py` scenarios reporting PASS | End-to-end evidence without network/model | 5/5 |

Repeat measurements: the unit suite and demo runner are deterministic (local parser, in-memory calendar), so re-running yields identical results; this satisfies the repeat-measurement requirement. No quantization or batch inference is used because the model, when enabled, is called one interaction at a time via the provider API (batch size = 1 per turn), and no local model weights are quantized or hosted by this application.


## 7. Conversation Transcripts

Table 1 — Actual output from `python demo_scenarios.py` (deterministic local parser; offline; no Gemini key required). Each scenario ends with `Scenario result: PASS`. This is the labeled demonstration result for UC1–UC5.

**UC1 — Gurugram 4-seat room and confirmation**
```
User: Book a room in GGN on 2026-12-12 from 09:00 to 10:00 for 4 people with a projector
Roomline: Available: GGN 01 for 4 people on Saturday, December 12, 2026 from 09:00 to 10:00 IST (60 minutes) at the Gurugram office. Equipment: projector. Should I confirm this booking? Reply yes or no.
User: yes
Roomline: Booking confirmed. ID: MRB-20261212-001. GGN 01 on Gurugram, Saturday, December 12, 2026, 09:00–10:00 IST (60 minutes) for 4 people. Equipment: projector.
Scenario result: PASS
```

**UC2 — Noida 8-seat request collected over multiple turns (multi-turn scenario)**
```
User: I need a meeting room in Noida for 8 people
Roomline: What date, start time do you need? Amenities include projector, whiteboard, video conferencing, extension cable, markers, notebooks, pens.
User: 2026-12-11 at 09:00 with a whiteboard
Roomline: What end time should I use? Give me any end time or a meeting duration. The meeting must finish by 21:00 IST.
User: until 10:00
Roomline: Available: NOI 02 for 8 people on Friday, December 11, 2026 from 09:00 to 10:00 IST (60 minutes) at the Noida office. Equipment: whiteboard. Should I confirm this booking? Reply yes or no.
User: yes
Roomline: Booking confirmed. ID: MRB-20261211-001. NOI 02 on Noida, Friday, December 11, 2026, 09:00–10:00 IST (60 minutes) for 8 people. Equipment: whiteboard.
Scenario result: PASS
```

**UC3 — Correct a Gurugram 10-seat booking time (user-correction scenario)**
```
User: Book a room in Gurugram on 2026-12-11 at 09:00 for 2 hours for 10 people with a projector
Roomline: Available: GGN 03 for 10 people on Friday, December 11, 2026 from 09:00 to 11:00 IST (120 minutes) at the Gurugram office. Equipment: projector. Should I confirm this booking? Reply yes or no.
User: Make it 11:00 instead
Roomline: Available: GGN 03 for 10 people on Friday, December 11, 2026 from 11:00 to 13:00 IST (120 minutes) at the Gurugram office. Equipment: projector. Should I confirm this booking? Reply yes or no.
User: yes
Roomline: Booking confirmed. ID: MRB-20261211-001. GGN 03 on Gurugram, Friday, December 11, 2026, 11:00–13:00 IST (120 minutes) for 10 people. Equipment: projector.
Scenario result: PASS
```

**UC4 — Negative case: no room fits 11 Noida attendees**
```
User: Book a room in Noida on 2026-12-12 from 09:00 to 10:00 for 11 people
Roomline: No matching room or nearby available slot was found for those requirements. Change the time, capacity, or equipment and I will check again.
Scenario result: PASS
```

**UC5 — Edge case: Noida conflict offers a city-scoped choice but does not write**
```
User: Book a room in Noida on 2026-12-11 from 10:00 to 11:00 for 8 people with a projector
Roomline: That slot is unavailable. Here are the nearest available options on the same date:
1. 11:00 (NOI 02 + 1 more rooms, Noida)
2. 09:00 (NOI 02 + 1 more rooms, Noida)
3. 11:15 (NOI 02 + 1 more rooms, Noida)
4. 11:30 (NOI 02 + 1 more rooms, Noida)
Choose an option number, or tell me a different date or time.
User: option 1
Roomline: Option 1 selected: NOI 02 at the Noida office on Friday, December 11, 2026 at 11:00 for 60 minutes for 8 people. Should I confirm it? Reply yes or no.
Scenario result: PASS
```

Note: UC5 stops before `yes`, so no booking is written — confirming the confirmation guardrail. All five scenarios were captured from the actual command-line runner and each reports `Scenario result: PASS`.


## 8. Source-Code Implementation and Original Code Walkthrough

The implementation is original application logic across UI, dialogue manager, calendar service, and typed models; Streamlit and `google-genai` supply UI and model transport, not booking behavior.

- `BookingAssistant.handle` is the turn-level controller. It applies extracted values to `DialogueState`, handles restart/confirmation replies, requests missing fields, and routes complete requests to lookup.
- `ConversationExtractor` sends recent conversation turns and current booking state to the configured model. `_apply_extracted_fields` validates structured fields before lookup; the deterministic local parser is the fallback.
- `_update_from_text` extracts date, time, capacity, duration, and amenities. It validates values and clears invalid fields so stale values cannot silently pass to lookup.
- `_check_availability` constructs a `BookingRequest`, invokes room fitting and calendar lookup, and asks for confirmation, offers nearby slots, or explains no match.
- `MockCalendar.lookup` filters the selected city by capacity/equipment and checks duration-aware overlaps. `alternatives` suggests nearby times within the same city. `book` rechecks availability before writing and returns the booking record.
- `app.py` keeps a separate assistant state and transcript for every conversation in the current Streamlit session; the sidebar switches between them. The user message uses a `:material/person:` avatar, and a typing hint (`🔑 Type your message in the box below...`) marks the input area.
- `demo_scenarios.py` executes five end-to-end conversations with assertions. Run it from the repository root and capture its actual output for the team walkthrough.

Source-code ownership is recorded per member in `README_CONTRIBUTIONS.md` and the contribution matrix in Section 13; each module is tied to a specific member and commit subject.

Key files: `app.py`, `room_booking/assistant.py`, `room_booking/ai_extractor.py`, `room_booking/calendar_service.py`, `room_booking/models.py`, `data/calendar.json`, `tests/`, `demo_scenarios.py`.


## 9. Test Cases and Results

Table 2 — Verified in the local workspace: `python -m unittest discover -s tests -v` passed 38 tests; `python demo_scenarios.py` passed all five scenarios; `pip check` found no broken requirements.

| Test | Expected result | Actual result |
|------|-----------------|---------------|
| Multi-detail extraction and lookup | Compatible room offered; all fields retained | Passed |
| Missing fields across turns | Assistant asks for missing values, then checks | Passed |
| Time correction | Updated time looked up again | Passed |
| Date/time correction into seeded conflict | Alternatives offered for corrected slot | Passed |
| Conflict option + confirmation | No write before yes; booking ID and record after yes | Passed |
| Decline confirmation | No booking write | Passed |
| Capacity above 30 | Rejected and not retained | Passed |
| Start time outside business hours | Rejected | Passed |
| Unsupported equipment | Rejected explicitly | Passed |
| Capacity/equipment with no compatible room | No-match outcome | Passed |
| Restart | Dialogue state cleared | Passed |
| Ordinary `I need a room` phrasing | Not mistaken for equipment request | Passed |
| Direct service room fit | Capacity and equipment filter rooms | Passed |
| Direct service overlap | Seeded conflict found; adjacent slot available | Passed |
| Direct service alternatives | Only compatible available slots returned | Passed |
| Direct service write | Booking appended; duplicate write rejected | Passed |
| Model extractor request | Recent turns sent; structured response parsed | Passed (mocked provider) |
| Contextual correction | Prior turn/current state supplied; corrected time rechecked | Passed (stub extractor) |
| Invalid AI slot | Invalid model-extracted time rejected by local validation | Passed |
| City-scoped booking | GGN/Gurgaon → Gurugram; Noida → Noida only | Passed |
| Room directory scope | Three rooms per city; capacities 4, 8, 10 | Passed |
| Removed/unknown amenity | Refreshments rejected rather than silently accepted | Passed |
| Demo regression | Exactly five offline scenarios pass | Passed |

Negative/edge cases covered: 11 attendees (largest room seats 10), out-of-hours time, unsupported amenity, occupied time, city-scoped alternatives, invalid model-extracted values, declined confirmation, and capacity above 30.

Screenshots/logs: attach genuine Streamlit UI screenshots and the terminal log above from the demonstration environment before submission. No browser recording is claimed in this document.


## 10. Deployment Techniques

### Local deployment
Run `python -m venv .venv && source .venv/bin/activate && python -m pip install -r requirements.txt && streamlit run app.py`. Streamlit hosts the app on `http://localhost:8501`. `.env` (gitignored) holds `GEMINI_API_KEY` and `GEMINI_MODEL`; `load_dotenv` loads them at startup. Without a key, the deterministic local parser remains available.

### Shareable/demo deployment (Docker + Render)
The repository includes a `Dockerfile` and a Render blueprint (`render.yaml`). How it works:
1. Push the repository to GitHub without API keys or personal information.
2. In Render, choose New → Blueprint and connect the repository. Render reads `render.yaml`, builds the Docker image, and provisions a web service.
3. Set `GEMINI_API_KEY` and `GEMINI_MODEL` as private service environment variables (never in `render.yaml` or GitHub).
4. Render deploys and provides a public HTTPS address. Open it from another device to test booking and room-inventory filters.

Reasoning and trade-offs:
- Docker containerizes Python + Streamlit with pinned dependency versions, so the demo runs identically on any host (reproducibility).
- Render blueprint is declarative and requires no server management; it suits a coursework demo with low traffic.
- Trade-offs: it is a single-container, in-memory service — bookings reset on restart, there is no authentication, persistent database, rate limiting, or real calendar integration. It is a demonstration, not a production booking system. A production deployment would add authentication, persistent storage with concurrent-write protection, monitoring, privacy controls, and an authorized calendar integration.


## 11. Reproducibility

All experiments are reproducible from the repository root without network access or a Gemini key:

- Startup command: `streamlit run app.py`
- Unit tests: `python -m unittest discover -s tests -v`
- Demo scenarios: `python demo_scenarios.py`

Documented environment:
- Python: 3.13.9
- streamlit: 1.68.0
- google-genai: 2.34.0
- python-dotenv: 1.2.4
- google-auth: 2.63.4
- Operating system: macOS (Darwin); also runs on Linux via Docker/Render

Model and inference details:
- Model identifier (when enabled): `GEMINI_MODEL`, default `gemini-3.5-flash-lite`; recorded only if actually used in the demonstration.
- Inference framework: Google `google-genai` SDK, Interactions API (`client.interactions.create`), stateless per-turn calls.
- Quantization: not applicable — no local model weights are quantized or hosted by this application; inference runs on Google's infrastructure.
- Batch size: 1 interaction per user turn (one `interactions.create` call per message); no batching.
- Temperature: 0 (deterministic extraction).
- Context supplied to the model: up to 10 recent conversation turns plus the current `DialogueState` snapshot.
- `store=False`: each Gemini call is stateless; the application, not the provider, owns conversation memory via `DialogueState` and Streamlit session state.
- Test workload: 38 unit tests plus 5 end-to-end demo scenarios, all using a local parser and in-memory calendar (hermetic, offline).
- Measurement procedures: run the unit suite and demo runner; record pass/fail counts. Repeat runs yield identical results because the calendar and parser are deterministic.
- Repeat measurements: both commands are deterministic; re-running produces the same pass counts (38 tests, 5 scenarios).

The Google AI Studio project number is not needed for Gemini Developer API key authentication. If the key was created for Vertex AI instead, use Vertex AI credentials/configuration rather than `GEMINI_API_KEY`.

## 12. Limitations

- Without model credentials, the local parser handles ISO dates, today/tomorrow, weekdays, common time forms, numeric capacity phrases, durations, and a fixed amenity vocabulary; it does not understand every paraphrase or ambiguous natural-language date.
- Booking hours are 09:00–21:00 IST. Start and end times accept custom minute values; no meeting length is assumed. The user must provide an end time or duration before availability is checked.
- Previous conversations remain in the sidebar for the current Streamlit browser session only; they are not in a persistent database.
- The six-room calendar and new bookings exist in memory while the app process runs; restarting restores the checked-in fixture.
- No user authentication, real calendar integration, persistence, confirmed-booking cancellation, or production privacy/security controls are implemented.
- Phase II (planned, not implemented) can add a persistent database, authorized calendar adapter, broader language/date parsing, auditability, monitoring, and evaluation over a larger held-out scenario set.


## 13. Individual Contribution Matrix (Equal Contribution — 4 Members × 25%)

Verified evidence (commit hash, challenge/resolution, video timestamp) is recorded in `README_CONTRIBUTIONS.md` after work is performed and must be consistent with the report, Git history, and Microsoft Stream recording.

| Member | Registration no. | Owned files / functions | Approx. share | Commit evidence | Video time | Challenge / resolution |
|--------|------------------|-------------------------|---------------|-----------------|------------|------------------------|
| P1 | ___ | `room_booking/assistant.py` — `DialogueState`, `BookingAssistant.handle`, validation, confirmation flow; `tests/test_booking_assistant.py` | 25% | ___ | ___ | ___ |
| P2 | ___ | `room_booking/calendar_service.py` — room fit, overlap, alternatives, write recheck; `room_booking/models.py`; `data/calendar.json`; `tests/test_calendar_service.py` | 25% | ___ | ___ | ___ |
| P3 | ___ | `room_booking/ai_extractor.py` — Gemini Interactions API extraction, JSON schema, `store=False`, no-key fallback; `tests/test_ai_extractor.py`; `requirements.txt`; `.env.example` | 25% | ___ | ___ | ___ |
| P4 | ___ | `app.py` — Streamlit UI, per-session memory, user avatar, typing hint, bookings and room-inventory tabs; `demo_scenarios.py`; tests and documentation (`README.md`, `docs/*`, `README_CONTRIBUTIONS.md`) | 25% | ___ | ___ | ___ |

Fair-work rules: each member implements and commits their own area, reviews one other module, explains and runs their own module in the recording, and the 12–20 minute Microsoft Stream video divides technical time approximately equally (≈25% per member). Do not invent commit hashes, challenges, timestamps, screenshots, or test results.

## 14. Stream and GitHub Links

- GitHub repository: ___ (push without API keys/personal information)
- Microsoft Stream recording: ___ (institutional access tested; all four members appear with approximately equal technical time)
- Live demo URL (Render): ___ (only after the group verifies access)

## 15. References

1. Google `google-genai` Python SDK — Interactions API and structured JSON extraction: https://github.com/googleapis/python-genai
2. Streamlit documentation — `st.chat_input`, `st.chat_message`, session state: https://docs.streamlit.io/
3. Python `unittest` framework: https://docs.python.org/3/library/unittest.html
4. `python-dotenv`: https://github.com/theskumar/python-dotenv
5. Docker and Render blueprint deployment: https://render.com/docs (course project materials)
6. Optum Gurugram/Noida meeting-room context (synthetic/demo data): project scope definition, Group 169

## AI Assistance Disclosure

GitHub Copilot was used to help draft and refine code and documentation. The group reviewed, understood, adapted, and reran all code and tests. All diagram labels, transcripts, test claims, and environment versions were verified against the actual repository output. No generated explanation or test claim is submitted that the group cannot reproduce and defend.

