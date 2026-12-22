"""Start with: streamlit run streamlit_app.py"""

import streamlit as st

from inflation.page import build_page
from inflation.prices import latest_prices

st.set_page_config(page_title="How inflation hits your list", page_icon="🧺", layout="wide")


# Everyone sees the same public prices, so they are shared. Nobody's list ever gets here.
@st.cache_data(ttl="12h", show_spinner="Getting the latest official prices…")
def page() -> str:
    return build_page(latest_prices())


st.iframe(page(), alt="How inflation hits your list")
