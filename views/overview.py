import altair as alt
import streamlit as st

from tokentab import reports
from views.common import DOLLAR, dollars, pool, workspace_id

STATUS_NAMES = {
    "running": "Running",
    "ok": "Answered",
    "failed": "Failed",
    "cancelled": "Stopped early",
    "rate_limited": "Blocked: too fast",
    "over_budget": "Blocked: over budget",
}


def show():
    st.title("Overview")
    workspace = workspace_id()
    month = reports.month_summary(pool(), workspace)
    plans = reports.subscriptions(pool(), workspace)["monthly_cost"].sum()

    columns = st.columns(4)
    columns[0].metric(
        "AI cost this month",
        dollars(month["cost"] + plans),
        help="Usage through TokenTab plus your subscriptions.",
    )
    columns[1].metric("Usage", dollars(month["cost"]), help=f"{month['tokens']:,} tokens")
    columns[2].metric(
        "Saved by fallback",
        f"{month['rescued']:,} requests",
        help="The first provider failed and another one answered.",
    )
    columns[3].metric(
        "Blocked by your limits",
        f"{month['blocked']:,} requests",
        help="Too fast, or over the tool's monthly budget.",
    )

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Usage cost per day")
        st.altair_chart(_daily_chart(reports.daily_cost(pool(), workspace)))
        st.caption("Last 30 days, UTC.")
    with right:
        st.subheader("Budgets this month")
        _budgets(reports.tools(pool(), workspace))

    st.subheader("Models this month")
    models = reports.cost_by_model(pool(), workspace)
    if models.empty:
        st.write("No requests yet. Send one from **Try a request**.")
    else:
        st.dataframe(
            models,
            hide_index=True,
            column_config={
                "model": "Model",
                "dollars": st.column_config.ProgressColumn(
                    "Cost", format="$%.4f", min_value=0, max_value=float(models["dollars"].max())
                ),
                "requests": st.column_config.NumberColumn("Requests", format="localized"),
                "tokens": st.column_config.NumberColumn("Tokens", format="localized"),
                "typical_ms": st.column_config.NumberColumn("Typical reply time", format="%d ms"),
            },
        )

    st.subheader("Latest requests")
    st.caption("TokenTab records counts and costs. It never stores what you or the AI wrote.")
    recent = reports.recent_requests(pool(), workspace)
    recent["status"] = recent["status"].map(STATUS_NAMES)
    st.dataframe(
        recent,
        hide_index=True,
        height=320,
        column_config={
            "created_at": st.column_config.DatetimeColumn("Time", format="D MMM, HH:mm"),
            "tool": "Tool",
            "requested": "Asked for",
            "model": "Answered by",
            "status": "Result",
            "tokens": st.column_config.NumberColumn("Tokens", format="localized"),
            "dollars": st.column_config.NumberColumn("Cost", format="$%.4f"),
            "latency_ms": st.column_config.NumberColumn("Time taken", format="%d ms"),
            "note": "Failed on the way",
        },
    )


def _daily_chart(daily):
    color = "#338ced" if st.context.theme.type == "dark" else "#257de0"
    return (
        alt.Chart(daily)
        .mark_bar(color=color, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X(
                "day:T",
                title=None,
                timeUnit="yearmonthdate",
                axis=alt.Axis(format="%-d %b", grid=False),
            ),
            y=alt.Y("dollars:Q", title=None, axis=alt.Axis(format="$.2f", tickCount=4)),
            tooltip=[
                alt.Tooltip("day:T", title="Day", format="%-d %B"),
                alt.Tooltip("dollars:Q", title="Cost", format="$.4f"),
            ],
        )
        .properties(height=260)
    )


def _budgets(tools):
    if tools.empty:
        st.write("Add your first tool under **Tools and limits**.")
    for tool in tools.itertuples():
        share = min(tool.spent / tool.monthly_budget, 1.0) if tool.monthly_budget else 1.0
        limit = f"${tool.monthly_budget / DOLLAR:,.2f}"
        warning = " :material/warning: nearly used up" if share >= 0.8 else ""
        st.progress(share, text=f"**{tool.name}**: {dollars(tool.spent)} of {limit}{warning}")
