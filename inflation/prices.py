"""Official price data from India's statistics ministry (MoSPI).

The app ships with a copy of the latest release. When it starts, it asks the ministry whether
there is a newer one. If the ministry can't be reached, the copy is used, and the page always
shows which month the prices are from.
"""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

URL = "https://api.mospi.gov.in/api/cpi/getCPIData"
ALL_INDIA = 1
PAGE_SIZE = 100  # the most the ministry allows
AREAS = ("Combined", "Urban", "Rural")
MONTHS = (
    "January February March April May June July August September October November December".split()
)
DATA = Path(__file__).parent.parent / "data"
SAVED_COPY = DATA / "prices.json"

log = logging.getLogger(__name__)


def latest_prices() -> dict:
    """The newest release we can get. Never raises: the saved copy is always there."""
    saved = json.loads(SAVED_COPY.read_text(encoding="utf-8"))
    try:
        with httpx.Client(timeout=httpx.Timeout(15, connect=5)) as client:
            year, month = newest_month(client)
            if (year, month) <= (saved["year"], saved["month"]):
                return saved
            return download(client, year, month)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        log.warning("Using the saved prices, the ministry's site failed: %r", error)
        return saved


def newest_month(client) -> tuple[int, int]:
    row = _page(client, limit=10)["data"][0]  # newest first
    return int(row["year"]), MONTHS.index(row["month"]) + 1


def download(client, year: int, month: int) -> dict:
    """Prices for one month and the same month a year earlier."""
    now = _month(client, year, month)
    then = _month(client, year - 1, month)
    prices = {}
    for code, entry in now.items():
        before = then.get(code)
        if before and all(area in entry["index"] and area in before["index"] for area in AREAS):
            prices[code] = {
                "name": entry["name"],
                "now": [entry["index"][area] for area in AREAS],
                "then": [before["index"][area] for area in AREAS],
            }
    result = {"year": year, "month": month, "prices": prices}
    check(result)
    return result


def check(result: dict) -> None:
    """Refuse a download that is incomplete or doesn't reproduce the official rate."""
    weights = json.loads((DATA / "weights.json").read_text(encoding="utf-8"))
    prices = result["prices"]
    missing = [code for code in weights if code not in prices]
    if missing:
        raise ValueError(f"No prices for {len(missing)} items, such as {missing[0]}")
    for area in range(len(AREAS)):
        cost_now = sum(w[area] * prices[code]["now"][area] for code, w in weights.items())
        cost_then = sum(w[area] * prices[code]["then"][area] for code, w in weights.items())
        total = prices["all"]
        official = total["now"][area] / total["then"][area]
        if abs(cost_now / cost_then - official) > 0.0005:
            raise ValueError(f"The items don't add up to the official rate for {AREAS[area]}")


def _month(client, year: int, month: int) -> dict:
    """Every published index for one month: {code: {name, index: {area: value}}}."""
    first = _page(client, year=year, month_code=month, page=1)
    pages = range(2, first["meta_data"]["totalPages"] + 1)
    with ThreadPoolExecutor(4) as threads:
        rest = threads.map(
            lambda page: _page(client, year=year, month_code=month, page=page), pages
        )
        rows = first["data"] + [row for page in rest for row in page["data"]]

    entries = {}
    for row in rows:
        levels = ("item", "sub_class", "class", "group", "division")
        name = next(row[level] for level in levels if row[level])
        entry = entries.setdefault(row["code"] or "all", {"name": name.strip(), "index": {}})
        if row["index"]:
            entry["index"][row["sector"]] = float(row["index"])
    return entries


def _page(client, limit=PAGE_SIZE, **filters) -> dict:
    fixed = {"base_year": 2024, "series": "Current", "Format": "JSON", "state_code": ALL_INDIA}
    response = client.get(URL, params=fixed | {"limit": limit} | filters)
    response.raise_for_status()
    return response.json()
