"""The "Cars to compare" card shared by Compare Models and Depreciation.

The user adds cars from a dropdown; each chosen car gets a color, an on/off toggle, and a remove button. A car keeps
its color while others are hidden or removed. Everything is kept in session state, so it survives page switches.
"""
import streamlit as st

# One color per slot. Blue first to match the app theme; the rest are color-blind-safe (Okabe-Ito).
PALETTE = ["#2171b5", "#e69f00", "#009e73", "#cc79a7", "#d55e00", "#56b4e9"]
MAX_CARS = len(PALETTE)


def car_picker(prefix, options, counts, defaults, help, beside=None):
    """Draw the card and return {car: color} for the cars switched on, in the order they were added.

    prefix: a short page name for the session keys. counts: listings per car, shown next to each name.
    beside: optional function that draws a widget to the right of the dropdown.
    Also returns the full list of chosen cars, so the page can tell "none chosen" from "all switched off".
    """
    list_key, add_key = f"{prefix}_cars", f"{prefix}_add"
    show_key = lambda car: f"keep_{prefix}_show_{car}"
    if list_key not in st.session_state:  # not a widget, so it's kept across pages as is
        starting = [car for car in defaults if car in options] or list(options[:1])
        st.session_state[list_key] = [{"car": car, "color": PALETTE[i]} for i, car in enumerate(starting)]
    compared = st.session_state[list_key]

    def add_car():
        car = st.session_state.get(add_key)
        if car and car not in [c["car"] for c in compared] and len(compared) < MAX_CARS:
            used = {c["color"] for c in compared}
            compared.append({"car": car, "color": next(p for p in PALETTE if p not in used)})
            st.session_state[show_key(car)] = True
        st.session_state[add_key] = None  # back to the placeholder, ready for the next car

    def remove_car(car):
        st.session_state[list_key] = [c for c in compared if c["car"] != car]
        st.session_state.pop(show_key(car), None)

    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="bottom", gap="large"):
            st.selectbox(
                "Cars to compare",
                [car for car in options if car not in [c["car"] for c in compared]],
                index=None,
                key=add_key,
                on_change=add_car,
                placeholder=f"Add a car (up to {MAX_CARS})" if len(compared) < MAX_CARS else f"Up to {MAX_CARS} cars",
                disabled=len(compared) >= MAX_CARS,
                help=help + " Switch a car off to hide it without losing it, or remove it with ✕.",
            )
            if beside:
                with st.container(width="content"):  # sits beside the dropdown, bottom-aligned with it
                    beside()
        if not compared:
            st.caption("No cars yet. Pick one above.")
        grid = st.columns(3, gap="medium")  # the chosen cars, three to a row
        for i, entry in enumerate(compared):
            car, swatch = entry["car"], entry["color"]
            with grid[i % 3].container(horizontal=True, vertical_alignment="center", gap="small"):
                st.session_state.setdefault(show_key(car), True)
                st.toggle(car, key=show_key(car), label_visibility="collapsed", width="content")
                st.markdown(
                    f"<span style='color:{swatch};font-size:1.2rem;line-height:1'>●</span>&nbsp; {car}"
                    f"&nbsp;<span style='color:#8a8a8a;font-size:0.8rem'>{counts[car]:,} listings</span>",
                    unsafe_allow_html=True, width="stretch",
                )
                st.button("", icon=":material/close:", key=f"{prefix}_remove_{car}", type="tertiary",
                          on_click=remove_car, args=(car,), help=f"Remove {car}")

    visible = {c["car"]: c["color"] for c in compared if st.session_state.get(show_key(c["car"]), True)}
    return visible, compared
