from uuid import uuid4
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"), override=False)

from room_booking.assistant import BookingAssistant, EQUIPMENT_LABELS
from room_booking.calendar_service import MockCalendar


st.set_page_config(page_title="Roomline | Meeting rooms", page_icon="M", layout="wide")
st.markdown(
    """
    <style>
        :root { --ink: #15252f; --muted: #647681; --paper: #f6f9fa; --teal: #087f80; --teal-soft: #e4f4f2; --line: #d9e3e7; --white: #ffffff; }
        html, body, [class*="css"] { font-family: 'Avenir Next', 'Trebuchet MS', sans-serif; color: var(--ink) !important; letter-spacing: 0; }
        .stApp { background: #f7f9fa; }
        h1, h2, h3 { font-family: 'Avenir Next', 'Trebuchet MS', sans-serif; letter-spacing: 0; color: var(--ink) !important; }
        h1 { font-size: 2rem !important; line-height: 1.15 !important; margin: .25rem 0 .4rem !important; }
        h2 { font-size: 1.45rem !important; }
        .block-container { max-width: none; padding: 1.1rem 2rem 2rem; }
    [data-testid="stDeployButton"] { display: none !important; }
        .eyebrow { color: var(--teal); font-size: .7rem; font-weight: 750; text-transform: uppercase; }
        .lead { color: var(--muted); margin: 0 0 1rem; font-size: .96rem; }
        [data-testid="stTabs"] [role="tablist"] { border-bottom: 1px solid var(--line); gap: 1.1rem; }
        [data-testid="stTabs"] button { color: var(--ink); font-size: .9rem; font-weight: 650; padding: .65rem .15rem; }
        [data-testid="stTabs"] button[aria-selected="true"] { color: var(--teal) !important; }
        [data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 8px; }
        [data-testid="stExpander"] { border: 1px solid var(--line); border-radius: 8px; background: var(--white); }
        [data-testid="stChatMessage"] { border: 1px solid var(--line); border-radius: 9px; background: var(--white); padding: .9rem 1rem; }
        [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) { background: var(--teal-soft); border-color: #cce8e4; }
        [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"], [data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li { line-height: 1.55; color: var(--ink) !important; }
        [data-testid="stChatInput"] { border: 1px solid #cbd9df; border-radius: 9px; background: var(--white); }
        [data-testid="stChatInput"] textarea { color: var(--ink) !important; background: transparent !important; caret-color: var(--teal); }
        [data-testid="stChatInput"] textarea::placeholder { color: #788a93 !important; opacity: 1; }
        .typing-hint { color: var(--teal); font-size: .85rem; font-weight: 700; margin: .25rem 0 .5rem; display: flex; align-items: center; gap: .45rem; }
        .typing-hint::before { content: ""; display: inline-block; width: .55rem; height: .55rem; border: 2px solid var(--teal); border-radius: 50%; background: var(--teal); flex-shrink: 0; }
        [data-testid="stSidebar"] { background: #edf5f6; border-right: 1px solid var(--line); }
        [data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding: 1.15rem .9rem; }
        [data-testid="stSidebar"] p, [data-testid="stSidebar"] strong, [data-testid="stSidebar"] h3 { color: var(--ink) !important; }
        [data-testid="stSidebar"] h3 { font-size: 1.08rem; margin-bottom: 0; }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { font-size: .82rem; }
        div.stButton > button { min-height: 2.45rem; border-radius: 7px; border-color: #82b8b5; color: #176f70; background: var(--white); font-weight: 650; }
        div.stButton > button:hover { border-color: var(--teal); color: var(--teal); background: #f3fbfa; }
        .brand-mark { display: inline-flex; width: 2.15rem; height: 2.15rem; align-items: center; justify-content: center; margin-right: .55rem; border-radius: 8px; background: var(--teal); color: white; font-size: 1.2rem; vertical-align: middle; }
        .brand-subtitle { color: var(--muted); font-size: .72rem; margin: .15rem 0 .9rem 2.72rem; }
        .side-heading { margin: 1.1rem 0 .55rem; color: var(--ink); font-size: .82rem; font-weight: 750; }
        .amenity-grid { display: flex; flex-wrap: wrap; gap: .38rem; }
        .amenity-chip { display: inline-flex; padding: .34rem .5rem; border: 1px solid #d5e4e6; border-radius: 7px; background: white; color: #304650; font-size: .69rem; font-weight: 600; }
        .guidance { padding: .8rem; border: 1px solid #d5e8e7; border-radius: 9px; background: #e2f2f0; }
        .guidance-title { margin-bottom: .6rem; font-size: .82rem; font-weight: 750; color: var(--ink); }
        .guidance-row { display: flex; gap: .5rem; padding: .28rem 0; color: #425963; font-size: .72rem; line-height: 1.4; }
        .guidance-icon { color: var(--teal); font-weight: 750; }
        @media (max-width: 760px) {
            .block-container { padding: .8rem .75rem 1.5rem; }
            h1 { font-size: 1.65rem !important; }
            [data-testid="stTabs"] [role="tablist"] { gap: .5rem; }
            [data-testid="stTabs"] button { font-size: .78rem; }
        }
    </style>
    """,
    unsafe_allow_html=True,
)

@st.cache_resource
def get_shared_calendar() -> MockCalendar:
    return MockCalendar()


calendar = get_shared_calendar()
if "owner_id" not in st.session_state:
    st.session_state.owner_id = uuid4().hex

if "conversations" not in st.session_state:
    initial_conversation = {
        "id": uuid4().hex,
        "title": "New conversation",
        "assistant": st.session_state.get("assistant") or BookingAssistant(calendar=calendar, owner_id=st.session_state.owner_id),
        "messages": st.session_state.get("messages", []),
    }
    st.session_state.conversations = [initial_conversation]
    st.session_state.active_conversation_id = initial_conversation["id"]


def start_conversation() -> None:
    conversation = {
        "id": uuid4().hex,
        "title": "New conversation",
        "assistant": BookingAssistant(calendar=calendar, owner_id=st.session_state.owner_id),
        "messages": [],
    }
    st.session_state.conversations.insert(0, conversation)
    st.session_state.active_conversation_id = conversation["id"]


def conversation_title(message: str) -> str:
    title = " ".join(message.split())
    return title if len(title) <= 38 else title[:35].rstrip() + "..."


active_conversation = next(
    (item for item in st.session_state.conversations if item["id"] == st.session_state.active_conversation_id),
    st.session_state.conversations[0],
)
assistant = active_conversation["assistant"]
messages = active_conversation["messages"]

with st.sidebar:
    st.markdown("### :material/meeting_room: Roomline")
    st.markdown('<div class="brand-subtitle">Optum · India offices</div>', unsafe_allow_html=True)
    if st.button("New conversation", icon=":material/add:", use_container_width=True, key="new_conversation"):
        start_conversation()
        st.rerun()
    previous_conversations = [
        item for item in st.session_state.conversations
        if item["id"] != st.session_state.active_conversation_id
    ]
    if previous_conversations:
        st.markdown("**Previous conversations**")
        for conversation in previous_conversations[:12]:
            if st.button(
                conversation["title"],
                key=f"conversation_{conversation['id']}",
                use_container_width=True,
            ):
                st.session_state.active_conversation_id = conversation["id"]
                st.rerun()
    st.markdown('<div class="side-heading">Room amenities</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="amenity-grid">'
        '<span class="amenity-chip">Projector</span><span class="amenity-chip">Whiteboard</span>'
        '<span class="amenity-chip">Video conferencing</span><span class="amenity-chip">Extension cable</span>'
        '<span class="amenity-chip">Markers</span><span class="amenity-chip">Notebooks</span>'
        '<span class="amenity-chip">Pens</span></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="guidance"><div class="guidance-title">Before you book</div>'
        '<div class="guidance-row"><span class="guidance-icon">◷</span><span>09:00–21:00 IST</span></div>'
        '<div class="guidance-row"><span class="guidance-icon">↔</span><span>Choose your own start and end times.</span></div>'
        '<div class="guidance-row"><span class="guidance-icon">i</span><span>No default duration. A start time alone prompts for an end time.</span></div></div>',
        unsafe_allow_html=True,
    )
    if assistant.extractor.enabled:
        st.caption(f"Contextual AI · {assistant.extractor.provider.title()} · {assistant.extractor.model}")
    else:
        st.caption("Contextual AI is not configured. Set GEMINI_API_KEY before launching to enable Gemini.")
    st.divider()
    st.caption("Bookings are made only after you confirm.")

st.markdown(f'<div class="eyebrow">{calendar.company} · Workplace services · India</div>', unsafe_allow_html=True)
st.title("Meeting rooms, made easy.")
st.markdown('<p class="lead">Book at our Gurugram (GGN) or Noida offices.</p>', unsafe_allow_html=True)

booking_tab, bookings_tab, rooms_tab = st.tabs(["01 Book a room", "02 My bookings", "03 Meeting rooms"])

with booking_tab:
    if not messages:
        st.caption("Choose Gurugram (GGN) or Noida, then describe your meeting. Roomline checks that office and asks before booking.")
    if assistant.extractor.last_error:
        st.warning(assistant.extractor.last_error)

    for message in messages:
        avatar = ":material/person:" if message["role"] == "user" else None
        with st.chat_message(message["role"], avatar=avatar):
            st.markdown(message["content"])

    st.markdown(
        '<div class="typing-hint">🔑 Type your message in the box below, then press Enter to send it to Roomline.</div>',
        unsafe_allow_html=True,
    )
    prompt = st.chat_input("Example: Noida, 8 people, 09:00–10:00, projector")
    if prompt:
        messages.append({"role": "user", "content": prompt})
        if active_conversation["title"] == "New conversation":
            active_conversation["title"] = conversation_title(prompt)
        with st.spinner("Roomline is thinking...", show_time=True):
            response = assistant.handle(prompt)
        messages.append({"role": "assistant", "content": response})
        st.rerun()

with bookings_tab:
    st.subheader("My bookings")
    st.caption("Confirmed bookings made in this browser session.")
    bookings = calendar.bookings_for(st.session_state.owner_id)
    if not bookings:
        st.info("No confirmed bookings yet. Your confirmed reservations will appear here.")
    else:
        booking_rows = [
            {
                "Booking ID": row["booking_id"],
                "Date": row["date"],
                "Time": f"{row['start']}–{row['end']}",
                "Room": row["room_name"],
                "Location": row["location"],
                "Attendees": row["capacity"],
                "Duration": f"{row['duration_minutes']} min",
                "Amenities": ", ".join(row["equipment"]) or "None requested",
            }
            for row in bookings
        ]
        st.dataframe(booking_rows, hide_index=True, use_container_width=True)

with rooms_tab:
    st.subheader("Meeting rooms")
    filter_columns = st.columns([1.2, 1, 0.8, 1.4])
    locations = sorted({room.location.split("·", 1)[0].strip() for room in calendar.rooms})
    selected_location = filter_columns[0].selectbox("Office", ["All offices", *locations], key="room_directory_location")
    selected_capacity = filter_columns[1].number_input("Attendees", min_value=1, max_value=30, value=4, step=1, key="room_directory_capacity")
    selected_amenities = st.multiselect(
        "Required amenities",
        options=list(EQUIPMENT_LABELS),
        format_func=lambda item: EQUIPMENT_LABELS[item],
        key="room_directory_amenities",
    )
    filtered_rooms = [
        room for room in calendar.rooms
        if room.capacity >= selected_capacity
        and frozenset(selected_amenities) <= room.equipment
        and (selected_location == "All offices" or room.location.split("·", 1)[0].strip() == selected_location)
    ]
    if not filtered_rooms:
        st.info("No rooms match those attendees and amenities. Adjust the filters to see other rooms.")
    for room in filtered_rooms:
        summary = f"{room.name} · {room.location.split('·', 1)[0].strip()} · {room.capacity} seats"
        with st.expander(summary):
            st.caption(f"{room.room_id} · {room.location}")
            visible_amenities = [EQUIPMENT_LABELS[item] for item in sorted(room.equipment) if item in EQUIPMENT_LABELS]
            st.caption("Amenities: " + " · ".join(visible_amenities))