"""Builds the web page that does all the work in the visitor's browser.

The visitor's list must never leave their device, so this program only sends the page and the
public price data. Three locks keep it that way, even if the page had a bug:

1. The content security policy refuses every request: no fetch, image, form or other page.
2. The page runs in a sandboxed frame with no access to the Streamlit page around it. It can only
   tell that page how tall it is.
3. The outer frame has the same policy, so the inner one can't be pointed at another site.
"""

import html
import json
from pathlib import Path

from inflation.prices import DATA

WEB = Path(__file__).parent.parent / "web"
POLICY = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "form-action 'none'; base-uri 'none'"
)
# Average spending per person a month, 2023-24: https://www.pib.gov.in/PressReleasePage.aspx?PRID=2088390
RURAL, URBAN = 4122, 6996
# Villages make up this much of all spending in the official weights.
RURAL_SHARE = 0.5542

OUTER = """<!doctype html>
<html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{policy}">
<style>
body {{ margin: 0 }}
iframe {{ display: block; width: 100%; height: 900px; border: 0 }}
</style>
</head><body>
<iframe title="Your inflation" sandbox="allow-scripts" srcdoc="{page}"></iframe>
<script>
const frame = document.querySelector("iframe");
addEventListener("message", (event) => {{
  const height = Number(event.data);
  if (event.source === frame.contentWindow && height > 0) frame.style.height = height + "px";
}});
</script></body></html>"""

REPORT_HEIGHT = """
new ResizeObserver(() => parent.postMessage(Math.ceil(document.body.offsetHeight), "*"))
  .observe(document.body);
"""


def typical_spend() -> list[float]:
    """Average spending per person for all India, cities and villages."""
    # The all-India average needs the share of people, which follows from the share of spending.
    people = RURAL_SHARE / RURAL, (1 - RURAL_SHARE) / URBAN
    return [round(1 / sum(people), 2), URBAN, RURAL]


def build_page(prices: dict) -> str:
    data = prices | {
        "weights": json.loads((DATA / "weights.json").read_text(encoding="utf-8")),
        "names": json.loads((DATA / "names.json").read_text(encoding="utf-8")),
        "typical": typical_spend(),
    }
    # "<" is escaped so that no text in the data can end the script early.
    data_js = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    script = f"const DATA = {data_js};\n{_read('list.js')}\n{_read('page.js')}\n{REPORT_HEIGHT}"
    policy_tag = f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">'
    page = (
        _read("page.html")
        .replace("<head>", f"<head>\n{policy_tag}", 1)
        .replace("/*STYLE*/", _read("style.css"), 1)
        .replace("/*SCRIPT*/", script, 1)
    )
    return OUTER.format(policy=POLICY, page=html.escape(page))


def _read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")
