import json

import httpx
import pytest

from inflation import prices


@pytest.fixture
def saved():
    return json.loads(prices.SAVED_COPY.read_text(encoding="utf-8"))


def ministry(monkeypatch, answer):
    """Stand in for the ministry's website."""
    real = httpx.Client
    monkeypatch.setattr(
        prices.httpx, "Client", lambda **_: real(transport=httpx.MockTransport(answer))
    )


def serve(rows_for, newest):
    def answer(request):
        query = request.url.params
        if "month_code" not in query:
            return httpx.Response(200, json={"data": [newest]})
        rows = rows_for(int(query["year"]))
        page = int(query["page"])
        size = prices.PAGE_SIZE
        return httpx.Response(
            200,
            json={
                "data": rows[(page - 1) * size : page * size],
                "meta_data": {"totalPages": -(-len(rows) // size)},
            },
        )

    return answer


def next_year(saved):
    return {"year": saved["year"] + 1, "month": "January"}


def rows_from(saved):
    """The saved prices in the shape the ministry sends them."""

    def rows_for(year):
        when = "now" if year == saved["year"] + 1 else "then"
        return [
            {
                "code": None if code == "all" else code,
                "sector": area,
                "index": str(entry[when][number]),
                "item": entry["name"],
            }
            | dict.fromkeys(["sub_class", "class", "group", "division"])
            for code, entry in saved["prices"].items()
            for number, area in enumerate(prices.AREAS)
        ]

    return rows_for


def test_saved_prices_reproduce_the_official_rate(saved):
    prices.check(saved)


def test_nothing_is_downloaded_when_the_saved_copy_is_newest(monkeypatch, saved):
    calls = []
    newest = {"year": saved["year"], "month": prices.MONTHS[saved["month"] - 1]}

    def answer(request):
        calls.append(request)
        return httpx.Response(200, json={"data": [newest]})

    ministry(monkeypatch, answer)
    assert prices.latest_prices() == saved
    assert len(calls) == 1


def test_a_newer_month_is_downloaded(monkeypatch, saved):
    ministry(monkeypatch, serve(rows_from(saved), next_year(saved)))
    result = prices.latest_prices()
    assert (result["year"], result["month"]) == (saved["year"] + 1, 1)
    assert result["prices"] == saved["prices"]


@pytest.mark.parametrize("problem", ["down", "not json", "items missing", "does not add up"])
def test_the_saved_copy_is_used_when_the_ministry_fails(monkeypatch, saved, problem):
    def rows_for(year):
        rows = rows_from(saved)(year)
        if problem == "items missing":
            return [row for row in rows if row["item"] != "Rice"]
        for row in rows:
            if row["code"] is None and year == saved["year"] + 1:
                row["index"] = "150"
        return rows

    def answer(request):
        if problem == "down":
            raise httpx.ConnectError("no route")
        if problem == "not json":
            return httpx.Response(200, text="<html>Maintenance</html>")
        return serve(rows_for, next_year(saved))(request)

    ministry(monkeypatch, answer)
    assert prices.latest_prices() == saved
