"""The dashboard. Runs as a public demo unless it was started with `python -m tokentab`."""

import streamlit as st

from views import connect, lab, overview, playground, subscriptions, tools
from views.common import is_demo

st.set_page_config(page_title="TokenTab", page_icon=":material/receipt_long:", layout="wide")

pages = [
    st.Page(overview.show, title="Overview", icon=":material/monitoring:", url_path="overview"),
    st.Page(tools.show, title="Tools and limits", icon=":material/tune:", url_path="tools"),
    st.Page(playground.show, title="Try a request", icon=":material/send:", url_path="try"),
    st.Page(
        subscriptions.show, title="Subscriptions", icon=":material/event_repeat:", url_path="plans"
    ),
    st.Page(lab.show, title="Rush test", icon=":material/science:", url_path="rush"),
    st.Page(connect.show, title="Connect a tool", icon=":material/cable:", url_path="connect"),
]
page = st.navigation(pages)

with st.sidebar:
    st.markdown("**TokenTab**  \nOne tab for all your AI tools.")
    if is_demo():
        st.info(
            "This is a demo with made-up history and simulated AI replies. "
            "It never asks for an API key.",
            icon=":material/info:",
        )

page.run()
