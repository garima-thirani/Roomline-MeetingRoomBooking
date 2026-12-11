# Roomline-MeetingRoomBooking
An LLM-based Intelligent Meeting Room Booking System that leverages Natural Language Processing (NLP) to interpret user queries, extract booking details such as date, time, and room preferences, check room availability, and automate the reservation process.


**Group 169 · Conversational AI · Phase I**

## Run Locally

Requires Python 3.10 or later.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed by Streamlit, usually `http://localhost:8501`.


```bash
read -s GEMINI_API_KEY
export GEMINI_API_KEY
export GEMINI_MODEL=gemini-3.5-flash-lite
streamlit run app.py
```

## What It Does

- Keeps the conversation and booking state across user turns; the UI starts empty rather than showing a canned assistant greeting. The sidebar can start a new conversation or reopen previous conversations from the current browser session.
- Stores a separate assistant state and transcript for each conversation, so switching chats and returning resumes its previous details.
- Uses Gemini contextual extraction when `GEMINI_API_KEY` is configured, interpreting follow-ups and corrections from recent dialogue and current state. Without a key or when the API fails, local parsing remains available.
- Requires Gurugram (GGN), Gurgaon, or Noida to be specified before lookup. The selected city scopes both room lookup and alternatives.
- Locally validates the model's extracted dates, times, attendee count, duration, and requested amenities before calendar lookup.
- Lists **GGN 01, GGN 02, GGN 03** in Gurugram and **NOI 01, NOI 02, NOI 03** in Noida. Each office has rooms for 4, 8, and 10 people respectively.
- Books from 09:00 to 21:00 India Standard Time with custom start and end times. No meeting duration is assumed: when a start is provided without an end, the assistant offers common end-time examples and accepts any custom end time or duration.
- Supports projector, whiteboard, video conferencing, extension cable, markers, notebooks, and pens.
- Includes **Book a room**, **My bookings**, and **Meeting rooms** sections. The room view is an inventory directory filtered by office, attendee capacity, and amenities; it does not calculate free-time windows.
- Shares confirmed bookings across sessions in the running app process for conflict checks. Each browser session can see its own bookings in **My bookings**.
- Requires explicit confirmation and rechecks availability before writing a booking.

The data in `data/calendar.json` is the assignment's synthetic room catalog; the app does not connect to a real corporate calendar. New bookings are held in memory and reset when the app process restarts. The conflict demo seeds test-only Noida reservations and does not change the app catalog.

## Reproducible Checks

Run the unit tests:

```bash
python -m unittest discover -s tests -v
```

Run five end-to-end conversational scenarios through the same assistant and calendar used by the app:

```bash
python demo_scenarios.py
```

The five scenarios are: confirmed GGN booking for 4 people, multi-turn Noida booking for 8, corrected GGN booking for 10, negative request for 11 people when no room fits, and a Noida conflict alternative that remains unwritten before confirmation.

## Implementation Map

- `app.py`: Streamlit UI, per-session conversation memory, personal booking list, and room inventory filters.
- `room_booking/assistant.py`: turn management, state, local validation, model integration, clarification, availability response, and confirmation flow.
- `room_booking/ai_extractor.py`: Gemini Interactions API extraction with structured JSON and safe local fallback.
- `room_booking/calendar_service.py`: room fitting, interval overlap, alternatives, and confirmed writes.
- `room_booking/models.py`: typed requests, room records, and alternative-slot records.
- `data/calendar.json`: six Gurugram/Noida rooms with 4/8/10 capacities and no seeded reservations.
- `tests/`: offline tests for extraction, conversation state, local validation, and calendar behavior.
- `demo_scenarios.py`: runnable UC1–UC5 demonstrations.
- `docs/PHASE_I_REPORT.md`: assignment report template and evidence notes.
- `docs/TECHNICAL_WALKTHROUGH.md`: execution flow and function-by-function guide for the app, assistant, extractor, and calendar.
- `README_CONTRIBUTIONS.md`: person-wise contribution plan.

The language model interprets messages; Python validation and the calendar service remain authoritative for whether a room can be booked. In the report, record the configured Gemini model only if you actually use it in the demonstration.

## Team and Equal Contribution

This is a four-member group project (Group 169). Each member owns approximately 25% of the implementation and has an equal share of the demonstration and reporting work:

| Member | Owned implementation area | Approx. share |
|---|---|---|
| Member 1 (P1) | Conversation state, parsing, validation, confirmation flow | 25% |
| Member 2 (P2) | Room catalog, synthetic calendar rules, room fitting and alternatives | 25% |
| Member 3 (P3) | Gemini contextual extraction, model configuration, no-key fallback | 25% |
| Member 4 (P4) | Streamlit UI, reproducible demo scenarios, integration and documentation | 25% |


## Deploy a Shareable Demo

The project includes a [Dockerfile](Dockerfile) and [Render blueprint](render.yaml).

1. Push the repository to GitHub without API keys or personal information.
2. In Render, choose **New → Blueprint** and connect the repository.
3. Set `GEMINI_API_KEY` and `GEMINI_MODEL` as private service environment variables. Do not put the API key in `render.yaml` or GitHub.
4. Deploy and wait for Render to provide the public HTTPS address. Open it from another device and test booking and the room inventory filters.
5. Put the real URL in the assignment report only after the group verifies access.
