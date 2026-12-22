import streamlit as st

from tokentab import reports
from tokentab.errors import GatewayError
from tokentab.tools import Tool
from views.common import dollars, gateway, is_demo, pool, workspace_id


def show():
    st.title("Try a request")
    tools = reports.tools(pool(), workspace_id())
    tools = tools[tools["active"]]
    if tools.empty:
        st.info("Add a tool under **Tools and limits** first.")
        return

    left, right = st.columns([3, 2], gap="large")
    with right:
        down = _outages()
    with left:
        engine = gateway(down)
        choices = engine.catalog.available(engine.providers)
        if not choices:
            st.warning("No provider is connected. Add an API key to your .env file and restart.")
            return
        ids = dict(zip(tools["name"], tools["id"], strict=True))
        name = st.selectbox("Send as", list(ids))
        model = st.selectbox(
            "Route or model",
            choices,
            help="A route such as 'smart' tries several models in order. A model is used alone.",
        )
        prompt = st.text_area("Message", "Explain what a database transaction is.")
        if st.button("Send", type="primary", disabled=not prompt.strip()):
            tool = Tool(int(ids[name]), workspace_id(), name)
            _send(engine, tool, model, prompt)


def _outages() -> list[str]:
    if not is_demo():
        return []
    st.subheader("Break something")
    st.write("Switch a provider off, then send a request to **smart** or **cheap**.")
    st.caption("A provider that failed is tried last for the next 30 seconds.")
    names = {"anthropic": "Anthropic", "openai": "OpenAI", "gemini": "Gemini", "groq": "Groq"}
    return [id for id, label in names.items() if st.toggle(f"{label} is down", key=f"down-{id}")]


def _send(engine, tool, model, prompt):
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1000,
    }
    try:
        with st.chat_message("assistant"):
            st.write_stream(_words(engine.stream(tool, body)))
    except GatewayError as error:
        st.error(f"{error} (HTTP {error.status})")
        return
    latest = reports.recent_requests(pool(), workspace_id(), limit=1).iloc[0]
    st.caption(
        f"Answered by **{latest['model']}** in {latest['latency_ms']} ms. "
        f"{latest['tokens']} tokens, {dollars(latest['dollars'] * 1_000_000)}."
    )
    if latest["note"]:
        st.warning(f"Moved on after a failure. {latest['note']}", icon=":material/alt_route:")


def _words(chunks):
    for chunk in chunks:
        if chunk["choices"]:
            yield chunk["choices"][0]["delta"].get("content") or ""
