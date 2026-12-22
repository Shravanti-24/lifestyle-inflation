import calendar
from datetime import date

import streamlit as st

from tokentab import reports
from tokentab.tools import add_subscription, delete_subscription
from views.common import DOLLAR, dollars, pool, workspace_id


def show():
    st.title("Subscriptions")
    st.write(
        "Chat plans such as ChatGPT Plus or Claude Pro do not share their usage with other apps, "
        "so TokenTab cannot measure them. Enter them here to see your full monthly cost."
    )
    with st.expander("Add a subscription", icon=":material/add:"):
        with st.form("add-plan", clear_on_submit=True):
            left, middle, right = st.columns([2, 1, 1])
            name = left.text_input("Name", max_chars=60).strip()
            cost = middle.number_input("Per month ($)", 0.0, 10_000.0, 20.0, step=1.0)
            day = right.number_input("Renews on day", 1, 31, 1)
            if st.form_submit_button("Add", type="primary"):
                if name:
                    add_subscription(pool(), workspace_id(), name, round(cost * DOLLAR), day)
                    st.rerun()
                st.error("Give the subscription a name.")

    plans = reports.subscriptions(pool(), workspace_id())
    if plans.empty:
        st.info("Nothing here yet.")
        return
    st.metric("Subscriptions per month", dollars(plans["monthly_cost"].sum()))
    today = date.today()
    renewals = [(next_renewal(plan.renewal_day, today), plan) for plan in plans.itertuples()]
    for renews, plan in sorted(renewals, key=lambda item: item[0]):
        with st.container(border=True):
            name, cost, when, remove = st.columns([3, 1, 2, 1], vertical_alignment="center")
            name.markdown(f"**{plan.name}**")
            cost.write(dollars(plan.monthly_cost))
            when.write(f"Renews {renews.day} {renews:%B} ({_in_days((renews - today).days)})")
            if remove.button("Remove", key=f"remove-{plan.id}"):
                delete_subscription(pool(), plan.id)
                st.rerun()


def next_renewal(day: int, today: date) -> date:
    """The next time a plan renews. Day 31 becomes the last day of a shorter month."""
    this_month = _in_month(today.year, today.month, day)
    if this_month >= today:
        return this_month
    return _in_month(today.year + today.month // 12, today.month % 12 + 1, day)


def _in_month(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _in_days(days: int) -> str:
    return {0: "today", 1: "tomorrow"}.get(days, f"in {days} days")
