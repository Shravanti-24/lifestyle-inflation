import pytest

from tokentab import db
from tokentab.catalog import Catalog
from tokentab.tools import create_tool, create_workspace


@pytest.fixture(scope="session")
def pool():
    with db.open_pool(max_size=20) as pool:
        yield pool


@pytest.fixture(scope="session")
def catalog():
    return Catalog()


@pytest.fixture
def workspace(pool):
    """A new workspace per test, removed afterwards with everything in it."""
    workspace_id = create_workspace(pool, "Test")
    yield workspace_id
    with pool.connection() as conn:
        conn.execute("DELETE FROM workspaces WHERE id = %s", (workspace_id,))


@pytest.fixture
def make_tool(pool, workspace):
    def make(name="Test tool", per_minute=1000, budget=1_000_000_000):
        return create_tool(pool, workspace, name, per_minute, budget)

    return make


@pytest.fixture
def last_request(pool, workspace):
    def read():
        with pool.connection() as conn:
            row = conn.execute(
                "SELECT r.status, r.model, r.cost, r.input_tokens, r.output_tokens, r.note"
                " FROM requests r JOIN tools t ON t.id = r.tool_id WHERE t.workspace_id = %s"
                " ORDER BY r.id DESC LIMIT 1",
                (workspace,),
            ).fetchone()
        names = ("status", "model", "cost", "input_tokens", "output_tokens", "note")
        return dict(zip(names, row, strict=True))

    return read
