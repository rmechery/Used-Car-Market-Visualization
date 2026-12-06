"""Keep each page's inputs when the user switches pages.

Streamlit deletes a widget's value at the end of any run where the widget isn't drawn, so leaving a page
resets everything on it. Re-assigning the value at the start of every run stops that clean-up. Only keys
starting with KEEP are carried over; give a widget such a key to keep it.
"""
import streamlit as st

KEEP = "keep_"


def keep_widget_state():
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith(KEEP):
            st.session_state[key] = st.session_state[key]


def default(key, value, options=None):
    """Set a kept widget's starting value; also reset it if it's no longer one of the options."""
    if key not in st.session_state or (options is not None and st.session_state[key] not in options):
        st.session_state[key] = value
    return key
