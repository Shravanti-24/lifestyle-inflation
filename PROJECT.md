# Project notes

Read this first when picking the project up again, whether you are a person or a new Claude thread.
`README.md` explains the app to visitors. This file explains how it is built, why, and what is left.

## Where things stand (22 December 2026)

- The app is finished and works on a computer with `streamlit run streamlit_app.py`.
- Everything is on `main`.
- It is **not deployed**. Streamlit Community Cloud is planned for later (steps below).

## What it is for

The original request: enter a Word or `.md` list of things you use, match it to the latest official
inflation records, and see how much inflation affects you specifically. The list must be extremely
private. Nothing more than that, so think twice before adding features.

## Rules to keep

1. **The list never leaves the browser.** Don't use `st.file_uploader` or any other Streamlit input
   for it, because those send the data to the server. No accounts, database, analytics or AI service.
2. **Never loosen the lock** in `inflation/page.py` (the content policy and `sandbox="allow-scripts"`).
   `tests/test_privacy.py` must keep passing.
3. **Never invent a price or a match.** No official item means "No match", and estimates are labelled.
4. **Never put a real list in the repository.** The sample in `web/page.js` is made up.
5. Text from the list is shown with `textContent`, never as HTML.

## How it works

1. `streamlit_app.py` gets the prices, builds one HTML page and shows it in a frame. The result is
   shared between visitors for 12 hours, because it holds only public data.
2. `inflation/prices.py` asks the ministry for the newest month. If it is newer than the saved copy, it
   downloads that month and the same month a year before.
3. `inflation/page.py` joins the files in `web/` and `data/` into the page. There are two frames: the
   outer one passes on the height, the inner one is sandboxed and does everything else.
4. `web/list.js` reads the file, understands each line, finds the official item and does the maths.
   It has no access to the page, so Node can test it alone. `web/page.js` draws the result.

### The maths

- Cost a year ago = amount now × index then ÷ index now.
- Your inflation = total now ÷ total then − 1.
- Estimated amount = average monthly spending per person × the item's official weight × index now ÷ 100.
  Average spending in 2023-24 was ₹4,122 in villages and ₹6,996 in cities. The all-India figure is
  worked out from those two and the rural share of the weights (55.42%).

### How an item is matched

In order: the whole name, then the part before words such as "for" or "to", then the longest known
phrase inside it, then a small typo. Words such as "insurance" or "EMI" stop the search. A match with
unexplained words left over, or found through a typo, is marked "Not sure, please check".

## Common changes

**Teach it a new name.** Add it to the right code in `data/names.json`. A name may appear only once;
a test checks this. `data/prices.json` shows which code is which item.

**Save a newer month in the repository.** The app looks for newer prices itself, so this only matters
if the ministry's site can't be reached from where the app runs. New figures normally come out around
the 12th of each month; the next release is due on 12 January 2027. Run:

```sh
python -c "import json; from inflation import prices as p; new = p.latest_prices(); p.SAVED_COPY.write_text(json.dumps(new, separators=(',', ':'))); print(new['year'], new['month'])"
```

Then run the tests and update the month named in `README.md`.

## The data

| File | What it holds | Source |
|---|---|---|
| `data/prices.json` | Index now and a year ago for every item and group, in the order all India, cities, villages | `https://api.mospi.gov.in/api/cpi/getCPIData` |
| `data/weights.json` | Each item's share of spending, same order | Table 5.3d of the [official weights workbook](https://www.mospi.gov.in/uploads/documents/documents/1770882060101-Annex_5pt3.xlsx), added up over the states |
| `data/names.json` | Everyday, Hindi and brand names for each code | Written by hand |

The ministry's service needs no key and gives at most 100 rows a page. The base year is 2024 = 100.
A download is refused unless all 358 weighted items are present and together give the official rate, to
within 0.05 percentage points or so, for all three areas. If the ministry changes the base year or the
item codes, the app keeps showing the saved month, and the weights and names need redoing.

## Run and test

Python 3.12 or newer, and Node 22 for the JavaScript tests.

```sh
pip install -r requirements-dev.txt
playwright install chromium
streamlit run streamlit_app.py
node --test tests/*.js
pytest
ruff check . && ruff format --check .
```

To use a Chromium that is already installed, set `CHROMIUM_PATH`. GitHub runs all of these on every
pull request and on every push to `main`.

## Decisions

- **Browser instead of server.** Reading the file on the server and deleting it afterwards would need
  trust. Never receiving it doesn't.
- **Name list instead of an AI model.** An AI service would see the list. A name list is also
  predictable and easy to correct.
- **All 358 items, not the 12 broad groups.** Onions and potatoes can move in opposite directions.
- **A saved copy of the prices.** The app still works when the ministry's site is down.
- **No libraries in the page.** Its content policy blocks loading any, and a `.docx` is only a zip file
  with text inside, so a small reader is enough.

## Deploying later

1. Open the [prefilled Streamlit page](https://share.streamlit.io/deploy?repository=Shravanti-24/personal-lifestyle-inflation-tracker&branch=main&mainModule=streamlit_app.py)
   and sign in with GitHub.
2. Check that it says branch `main` and file `streamlit_app.py`, then press Deploy. No secrets needed.
3. Try the made-up list, and look at the month at the bottom of the page.

## Not tested yet

- The real Streamlit Community Cloud. A container like it (Python 3.12, 690 MB of memory) worked and
  used about 105 MB.
- Whether the ministry's site answers from Streamlit's servers. If not, save newer months by hand.
- Browsers other than Chromium. Word files need Chrome 103, Firefox 113 or Safari 16.4 or newer.
- Word files with unusual layouts, such as text boxes.
