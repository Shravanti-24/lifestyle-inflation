# How inflation hits your list

India's official inflation rate describes an average shopping basket. This app works out the rate
for yours. Give it a Word or `.md` list of the things you use, and it matches each one to an item in
the latest official price data, then shows how much more your list costs than a year ago.

**Your list never leaves your device.** It is read, matched and calculated in your browser.

## Run it

```sh
pip install -r requirements.txt
streamlit run streamlit_app.py
```

[Put your own copy on Streamlit Community Cloud](https://share.streamlit.io/deploy?repository=Shravanti-24/personal-lifestyle-inflation-tracker&branch=main&mainModule=streamlit_app.py)
(free, and it needs no settings or keys).

## What a list can look like

```md
- Rent ₹8,500
- Milk ₹35 per day
- Mobile recharge ₹899 every 3 months
- Cooking oil 220
- Shampoo
```

Bullets, tick boxes, numbering, tables, headings such as "Weekly" and several things on one line all
work. If an amount is missing, the app uses what an average person in India spends on that item and
marks it as an estimate you can change.

## How it works

```
Ministry of Statistics ──prices──▶ Streamlit server ──page + all prices──▶ your browser
                                                                            ├ reads your file
                                                                            ├ matches each item
                                                                            └ works out your rate
```

- **Prices.** The Consumer Price Index (base 2024) has 358 items. The repository holds a copy of the
  November 2026 release. The app checks for a newer month at most every 12 hours and uses it only if every item
  is there and together they reproduce the official rate. Otherwise it keeps the copy. The page
  always says which month it shows.
- **Matching.** Names are compared with the official names and a list of everyday, Hindi and brand
  names in `data/names.json`. Small typos are allowed. Unclear matches are marked for you to check,
  and things without an official price, such as insurance, are left out rather than guessed.
- **Your rate.** What each thing cost a year ago is `amount × old index ÷ new index`. Your inflation
  is the total now divided by the total then, minus one. A test checks that a person who buys exactly the
  average basket gets the official rate.

## Privacy

| | |
|---|---|
| The server never gets the list | There is no upload. The file is opened by JavaScript in your browser. |
| The page can't send it | A content security policy refuses every network request, and the page runs in a sandboxed frame that can't reach the page around it, open windows or go to another site. |
| Nothing is kept | No cookies, browser storage, accounts, database or usage statistics. Refreshing forgets the list. |

`tests/test_privacy.py` opens the app in a real browser, uses a list and checks that nothing from
it was sent. It then tries eleven ways to send or store something from inside the page and one to
read the page around it, and checks that all of them fail.

The limits: this can't protect you from a browser extension that reads your pages, or from someone
who changes the code of the copy you are using. The host can see that you visited, but not your list.

## Limits of the numbers

Official prices are averages for India, its cities or its villages. Your shop or brand may differ.
The newest month is provisional. Rent moves slowly in the index, so a recent rent increase of your
own won't show.

## Code

[PROJECT.md](PROJECT.md) has the design, decisions, data and next steps.

| | |
|---|---|
| `web/list.js` | Reads files, understands lines, matches items, does the maths |
| `web/page.js`, `page.html`, `style.css` | The page |
| `inflation/prices.py` | Gets and checks the official prices |
| `inflation/page.py` | Puts the page together and locks it down |
| `data/` | Prices, official item weights, and everyday names |

```sh
pip install -r requirements-dev.txt && playwright install chromium
pytest
node --test tests/*.js
```

## Sources

All from India's Ministry of Statistics and Programme Implementation:
[price index](https://api.mospi.gov.in),
[item weights](https://www.mospi.gov.in/uploads/documents/documents/1770882060101-Annex_5pt3.xlsx)
(table 5.3d, added up over the states) and
[average spending, 2023-24](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2088390).
