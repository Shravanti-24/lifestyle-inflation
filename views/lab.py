import threading

import streamlit as st

from tokentab.lab import burst
from views.common import DOLLAR, dollars, pool, workspace_id

ESTIMATE = 10_000  # each test request reserves one cent


@st.cache_resource
def _one_at_a_time() -> threading.Lock:
    return threading.Lock()


def show():
    st.title("Rush test")
    st.write(
        "AI agents often send many requests at the same moment. A simple check reads the budget, "
        "sees room, and lets the request through. When many requests look at once, they all see "
        "the same room. TokenTab makes requests from one tool take turns by locking its row in "
        "PostgreSQL."
    )
    left, right = st.columns(2)
    requests = left.slider("Requests sent at once", 10, 60, 40, step=10)
    allowed = right.slider("Requests the budget can pay for", 1, 20, 5)
    if not st.button("Send them", type="primary"):
        return

    with st.spinner("Sending..."), _one_at_a_time():
        naive, safe = (
            burst(
                pool(),
                workspace_id(),
                requests,
                per_minute=10_000,  # high, so that only the budget is being tested
                budget=allowed * ESTIMATE,
                estimate=ESTIMATE,
                locked=locked,
            )
            for locked in (False, True)
        )
    budget = allowed * ESTIMATE / DOLLAR
    for column, title, result in zip(
        st.columns(2), ("Simple check", "TokenTab"), (naive, safe), strict=True
    ):
        with column.container(border=True):
            st.subheader(title)
            st.metric("Allowed through", f"{result.allowed} of {result.sent}")
            st.metric("Spent", dollars(result.spent), help=f"The budget was ${budget:.2f}.")
            over = result.allowed - allowed
            if over > 0:
                st.error(f"{over} more than the budget allows", icon=":material/close:")
            else:
                st.success("Within the budget", icon=":material/check:")
    st.caption(
        "Both ran just now against the same PostgreSQL. The simple check gives a different "
        "answer each time, because it depends on timing."
    )
