import streamlit as st

from views.common import catalog, is_demo

ADDRESS = "http://localhost:8000/v1"


def show():
    st.title("Connect a tool")
    if is_demo():
        st.info(
            "The demo has no public gateway. To connect real tools, run TokenTab on your own "
            "computer: the steps are in the "
            "[README](https://github.com/Shravanti-24/seat-sure-mvp#run-it-for-yourself)."
        )
    st.write(
        "Any tool that lets you change the OpenAI address (often called *base URL*) will work. "
        "Pick **OpenAI compatible** as the provider and fill in:"
    )
    st.table(
        {
            "Setting": ["Base URL", "API key", "Model"],
            "Value": [ADDRESS, "The key you made under Tools and limits", "smart, cheap or local"],
        }
    )
    st.write("From Python:")
    st.code(
        f'''from openai import OpenAI

client = OpenAI(base_url="{ADDRESS}", api_key="tt-...")
reply = client.chat.completions.create(
    model="cheap",
    messages=[{{"role": "user", "content": "Hello"}}],
)
print(reply.choices[0].message.content)''',
        language="python",
    )
    st.subheader("Routes")
    st.write("A route tries its models from left to right until one answers.")
    st.table(
        {
            "Route": list(catalog().routes),
            "Models": [" → ".join(models) for models in catalog().routes.values()],
        }
    )
    st.caption("Edit models.toml to change routes, models and prices.")
