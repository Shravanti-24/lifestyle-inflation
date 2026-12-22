import psycopg
import streamlit as st

from tokentab import reports
from tokentab.tools import create_tool, delete_tool, update_tool
from views.common import DOLLAR, dollars, pool, workspace_id


def show():
    st.title("Tools and limits")
    st.write(
        "Give each AI tool its own key. You can then see what it costs, slow it down, "
        "or switch it off without touching the others."
    )
    _add_tool()
    if created := st.session_state.pop("new_key", None):
        name, key = created
        st.success(
            f"Key for {name}. Copy it now, because it is not stored and cannot be shown again."
        )
        st.code(key, language=None)

    for tool in reports.tools(pool(), workspace_id()).itertuples():
        _tool_card(tool)


def _add_tool():
    with st.expander("Add a tool", icon=":material/add:"), st.form("add", clear_on_submit=True):
        name = st.text_input("Name", placeholder="Cline in VS Code", max_chars=60).strip()
        per_minute, budget = _limit_inputs(per_minute=20, budget=5.0)
        if not st.form_submit_button("Create key", type="primary"):
            return
        if not name:
            st.error("Give the tool a name.")
            return
        try:
            _, key = create_tool(pool(), workspace_id(), name, per_minute, round(budget * DOLLAR))
        except psycopg.errors.UniqueViolation:
            st.error(f"You already have a tool called {name}.")
            return
    st.session_state.new_key = (name, key)
    st.rerun()


def _tool_card(tool):
    with st.container(border=True):
        title, state = st.columns([4, 1])
        title.markdown(f"**{tool.name}** `{tool.key_hint}`")
        state.markdown(":green-badge[Active]" if tool.active else ":gray-badge[Paused]")
        st.caption(f"{tool.requests:,} requests and {dollars(tool.spent)} this month")
        with st.form(f"tool-{tool.id}", border=False):
            per_minute, budget = _limit_inputs(
                tool.requests_per_minute, tool.monthly_budget / DOLLAR
            )
            active = st.toggle("Active", value=tool.active)
            if st.form_submit_button("Save"):
                update_tool(pool(), tool.id, per_minute, round(budget * DOLLAR), active)
                st.rerun()
        with st.popover("Delete"):
            st.write(f"Delete {tool.name} and its request history? Its key stops working.")
            if st.button("Delete for good", key=f"delete-{tool.id}", type="primary"):
                delete_tool(pool(), tool.id)
                st.rerun()


def _limit_inputs(per_minute, budget):
    left, right = st.columns(2)
    return (
        left.number_input("Requests per minute", 1, 10_000, per_minute),
        right.number_input("Monthly budget ($)", 0.0, 100_000.0, budget, step=1.0),
    )
