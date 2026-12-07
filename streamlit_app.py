"""Dashboard entry point. Locally: streamlit run streamlit_app.py"""
import streamlit as st

from app.state import keep_widget_state

st.set_page_config(page_title="Car Finder", page_icon="🚗", layout="wide")

# Icons match the ones on the Overview page.
home = st.Page("app/views/home.py", title="Overview", icon=":material/home:", default=True)
explore_market = st.Page("app/views/budget.py", title="Explore Market", icon=":material/grid_view:",
                         url_path="explore-market")
compare_models = st.Page("app/views/compare_models.py", title="Compare Models", icon=":material/compare_arrows:",
                         url_path="compare-models")
value_my_car = st.Page("app/views/compare_competition.py", title="Value My Car", icon=":material/price_check:",
                       url_path="value-my-car")
depreciation = st.Page("app/views/depreciation.py", title="Depreciation", icon=":material/trending_down:",
                       url_path="depreciation")

sections = {
    "First-time buyer": [explore_market, compare_models],
    "Seller": [value_my_car, depreciation],
}

# Build the sidebar ourselves so the "Car Finder" header sits above the links.
current = st.navigation([home, *[p for pages in sections.values() for p in pages]], position="hidden")

with st.sidebar:
    st.title("Car Finder")
    st.page_link(home)
    for section, pages in sections.items():
        st.subheader(section)
        for page in pages:
            st.page_link(page)

# Carry each page's inputs across page switches (see app/state.py).
keep_widget_state()
current.run()
