"""Things every page needs."""

import os

import streamlit as st

from tokentab import db
from tokentab.catalog import Catalog
from tokentab.demo import create_demo_workspace
from tokentab.gateway import Gateway
from tokentab.providers import connect_providers, simulate_providers
from tokentab.tools import personal_workspace

DOLLAR = 1_000_000


def is_demo() -> bool:
    return not os.environ.get("TOKENTAB_PERSONAL")


@st.cache_resource(show_spinner="Starting the database...")
def pool():
    return db.open_pool(max_size=20)


@st.cache_resource
def catalog() -> Catalog:
    return Catalog()


@st.cache_resource
def _real_providers():
    return connect_providers(catalog())


def workspace_id() -> int:
    """Each demo visitor gets their own workspace, so nobody sees anyone else's changes."""
    if not is_demo():
        return personal_workspace(pool())
    if "workspace_id" not in st.session_state:
        st.session_state.workspace_id = create_demo_workspace(pool(), catalog())
    return st.session_state.workspace_id


def gateway(down=()) -> Gateway:
    simulated = is_demo() or os.environ.get("TOKENTAB_SIMULATE")
    providers = simulate_providers(catalog(), down) if simulated else _real_providers()
    return Gateway(pool(), catalog(), providers)


def dollars(micro_dollars: float) -> str:
    """$1.50, or $0.0003 for amounts that would otherwise read as nothing."""
    amount = micro_dollars / DOLLAR
    return f"${amount:.4f}" if 0 < amount < 0.01 else f"${amount:,.2f}"
