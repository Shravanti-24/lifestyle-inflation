"""Opens every page of the demo the way a visitor would."""

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from views.subscriptions import next_renewal

APP = str(Path(__file__).parent.parent / "streamlit_app.py")


@pytest.mark.parametrize(
    "page", ["overview", "tools", "playground", "subscriptions", "lab", "connect"]
)
def test_page_opens(page):
    def run(page):
        import importlib

        importlib.import_module(f"views.{page}").show()

    app = AppTest.from_function(run, args=(page,), default_timeout=30).run()
    assert not app.exception
    assert app.title


def test_whole_app_starts():
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert not app.exception


@pytest.mark.parametrize(
    ("day", "today", "expected"),
    [
        (22, date(2026, 12, 22), date(2026, 12, 22)),
        (5, date(2026, 12, 22), date(2027, 1, 5)),
        (31, date(2027, 2, 10), date(2027, 2, 28)),
        (30, date(2027, 1, 31), date(2027, 2, 28)),
    ],
)
def test_next_renewal(day, today, expected):
    assert next_renewal(day, today) == expected
