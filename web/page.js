// The page itself. Text from the list is only ever shown with textContent, never as HTML.

const $ = (id) => document.getElementById(id);
const match = makeMatcher(DATA.names, DATA.prices);
const LABELS = {
  "01.1.6.1+01.1.6.2+01.1.6.3+01.1.6.4+01.1.6.5": "Fresh fruits",
  "01.1.7.1+01.1.7.2+01.1.7.3+01.1.7.4+01.1.7.5": "Fresh vegetables",
};
const MONTH = new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric", timeZone: "UTC" });
const monthName = (year) => MONTH.format(Date.UTC(year, DATA.month - 1));
const label = (code) => LABELS[code] ?? DATA.prices[code].name;
const percent = (rate) => `${(rate * 100).toFixed(1).replace(/^-(?=0\.0$)/, "").replace("-", "−")}%`;
const signedPercent = (rate) => (rate >= 0.0005 ? "+" : "") + percent(rate);
const rupees = (value) => {
  const text = Math.abs(value).toLocaleString("en-IN", { maximumFractionDigits: 0 });
  return `${value < 0 && text !== "0" ? "−" : ""}₹${text}`;
};
const signed = (value) => (Math.round(value) > 0 ? "+" : "") + rupees(value);

const SAMPLE = `# Things I use every month
- Rent ₹8,500
- Mess fees 3,600
- Milk ₹35 per day
- Eggs 210
- Onions 160
- Cooking oil 220
- Fruits ₹150 per week
- Swiggy 900
- Petrol 1,200
- Mobile recharge ₹899 every 3 months
- Netflix 199
- Shampoo
- Face wash
- Haircut 150
- Bike insurance ₹1,500 per year`;

let items = []; // {name, amount, code, sure}

function element(tag, properties = {}, ...children) {
  const made = Object.assign(document.createElement(tag), properties);
  made.append(...children);
  return made;
}

// ------------------------------------------------------------ taking the list

function useList(text) {
  const found = readList(text);
  if (found.length === 0) throw new Error("No items were found in that list. Put one thing on each line.");
  items = found.map((item) => ({ ...item, ...(match(item.name) ?? { code: null, sure: true }) }));
  $("result").hidden = false;
  draw();
  $("result").scrollIntoView({ block: "start" });
}

async function attempt(work) {
  $("error").textContent = "";
  try {
    await work();
  } catch (error) {
    $("error").textContent = error.message;
  }
}

const open = (file) =>
  attempt(async () => useList(await readFile(file.name, new Uint8Array(await file.arrayBuffer()))));

$("file").addEventListener("change", (event) => {
  if (event.target.files[0]) open(event.target.files[0]);
  event.target.value = ""; // so the same file can be picked again after an edit
});
for (const type of ["dragenter", "dragover", "dragleave", "drop"]) {
  document.addEventListener(type, (event) => {
    event.preventDefault();
    $("drop").classList.toggle("over", type === "dragenter" || type === "dragover");
    if (type === "drop" && event.dataTransfer.files[0]) open(event.dataTransfer.files[0]);
  });
}
$("read").addEventListener("click", () => attempt(() => useList($("text").value)));
$("sample").addEventListener("click", () => attempt(() => useList(SAMPLE)));
$("area").addEventListener("change", draw);
$("clear").addEventListener("click", () => {
  items = [];
  $("text").value = "";
  $("rows").replaceChildren();
  $("bars").replaceChildren();
  $("result").hidden = true;
});

// ---------------------------------------------------------- showing the result

function draw() {
  $("rows").replaceChildren(...items.map(makeRow));
  update();
}

const spendOn = (item, area) => item.amount ?? typicalSpend(item.code, area, DATA);

/** Work everything out again and refresh the numbers, leaving the inputs alone. */
function update() {
  const area = Number($("area").value);
  const counted = items.filter((item) => item.code);
  const lines = counted.map((item) => ({ code: item.code, amount: spendOn(item, area) }));
  const mine = inflationOf(lines, area, DATA);
  const official = priceOf("all", area, DATA);
  const officialRate = official.now / official.then - 1;

  counted.forEach((item, index) => (item.extra = mine.extra[index]));
  items.forEach((item, index) => fillRow($("rows").children[index], item, area));

  $("mine").textContent = mine.rate === null ? "–" : percent(mine.rate);
  $("official").textContent = percent(officialRate);
  $("officialLabel").textContent = "Official rate, " + $("area").selectedOptions[0].text.toLowerCase().replace("all india", "all India");
  $("sentence").textContent = mine.rate === null ? "Nothing on the list has an official price yet." : summary(mine, officialRate);

  const estimated = counted.filter((item) => item.amount === null).length;
  const missing = items.length - counted.length;
  const cautions = [];
  if (estimated && mine.rate !== null) {
    cautions.push(estimated === counted.length
      ? "Your list has no amounts, so this uses what an average person spends. Fill in yours below for your own rate."
      : `${estimated} of ${counted.length} amounts ${estimated === 1 ? "is an estimate" : "are estimates"}. Add your own below for a better answer.`);
  }
  if (missing) cautions.push(`${missing} ${missing === 1 ? "thing has" : "things have"} no official price and ${missing === 1 ? "isn't" : "aren't"} counted.`);
  $("caution").textContent = cautions.join(" ");
  drawBars(counted);
}

function summary(mine, officialRate) {
  const extra = mine.now - mine.then;
  const gap = Math.round(mine.rate * 1000) / 10 - Math.round(officialRate * 1000) / 10;
  const points = Math.abs(gap).toFixed(1);
  const compared = points === "0.0"
    ? "the same as the official rate"
    : `${points} percentage points ${gap > 0 ? "higher" : "lower"} than the official rate`;
  const change = Math.round(extra) === 0
    ? `cost about the same as in ${monthName(DATA.year - 1)}`
    : `cost ${rupees(Math.abs(extra))} a month ${extra > 0 ? "more" : "less"} than in ${monthName(DATA.year - 1)}`;
  return `The same things now ${change}: ${rupees(mine.now)} instead of ${rupees(mine.then)}. That is ${compared}.`;
}

function drawBars(counted) {
  const top = counted
    .filter((item) => Math.abs(item.extra) >= 0.5)
    .sort((a, b) => Math.abs(b.extra) - Math.abs(a.extra))
    .slice(0, 8);
  $("chart").hidden = top.length === 0;
  const largest = Math.abs(top[0]?.extra ?? 1);
  $("bars").replaceChildren(...top.map((item) => {
    const bar = element("i", { className: item.extra < 0 ? "less" : "" });
    bar.style.width = `${(Math.abs(item.extra) / largest) * 70}%`;
    const title = `${label(item.code)}: ${signed(item.extra)} a month`;
    return element("div", { className: "bar", title },
      element("span", { textContent: item.name }),
      element("div", { className: "track" }, bar, element("span", { textContent: signed(item.extra) })));
  }));
}

function makeRow(item) {
  const amount = element("input", { type: "number", min: 0, step: "any", inputMode: "decimal" });
  amount.setAttribute("aria-label", `Rupees a month on ${item.name}`);
  amount.addEventListener("input", () => {
    const value = amount.valueAsNumber;
    item.amount = value >= 0 ? value : null; // emptying the box brings the estimate back
    update();
  });
  amount.addEventListener("blur", update);
  return element("tr", {},
    element("td", { textContent: item.name }), element("td"), element("td", {}, amount),
    element("td"), element("td"));
}

function fillRow(row, item, area) {
  const [, matched, amountCell, rise, extra] = row.children;
  const amount = amountCell.firstChild;
  if (!matched.querySelector("select")) showMatch(matched, item);

  row.classList.toggle("off", !item.code);
  amount.disabled = !item.code;
  amount.classList.toggle("guess", item.amount === null);
  if (document.activeElement !== amount) {
    amount.value = item.amount ?? (item.code ? Math.round(spendOn(item, area)) : "");
  }
  const price = item.code && priceOf(item.code, area, DATA);
  rise.textContent = price ? signedPercent(price.now / price.then - 1) : "–";
  extra.textContent = price ? signed(item.extra) : "–";
}

function showMatch(cell, item) {
  const change = element("button", {
    type: "button", className: "link",
    textContent: item.code ? label(item.code) : "No match",
  });
  change.setAttribute("aria-label", `${change.textContent}. Change the match for ${item.name}`);
  change.addEventListener("click", () => chooseMatch(cell, item));
  cell.replaceChildren(change);
  if (!item.code) cell.append(element("span", { className: "tag", textContent: "Not counted. Pick one if something fits." }));
  else if (!item.sure) cell.append(element("span", { className: "tag check", textContent: "Not sure, please check" }));
}

function chooseMatch(cell, item) {
  const select = element("select");
  select.setAttribute("aria-label", `Official item for ${item.name}`);
  select.append(new Option("No match, don't count it", ""));
  for (const [division, codes] of choices()) {
    const group = element("optgroup", { label: division });
    group.append(...codes.map((code) => new Option(label(code), code)));
    select.append(group);
  }
  select.value = item.code ?? "";
  const close = () => {
    if (!select.isConnected) return;
    showMatch(cell, item);
    update();
  };
  select.addEventListener("change", () => {
    item.code = select.value || null;
    item.sure = true;
    close();
  });
  select.addEventListener("blur", close);
  cell.replaceChildren(select);
  select.focus();
}

/** Every item, plus the groups the matcher can pick, by division. */
function choices() {
  const codes = new Set([...Object.keys(DATA.weights), ...Object.keys(DATA.names)]);
  const divisions = new Map();
  for (const code of codes) {
    const division = DATA.prices[code.slice(0, 2)].name;
    if (!divisions.has(division)) divisions.set(division, []);
    divisions.get(division).push(code);
  }
  for (const list of divisions.values()) list.sort((a, b) => label(a).localeCompare(label(b)));
  return [...divisions].sort(([a], [b]) => a.localeCompare(b));
}

$("source").textContent =
  `Prices: Consumer Price Index for ${monthName(DATA.year)}, compared with ${monthName(DATA.year - 1)}. ` +
  "Typical spending: Household Consumption Expenditure Survey 2023-24. Both are from the Ministry of " +
  "Statistics (MoSPI). The newest month is provisional and may be revised. Official prices are averages, " +
  "so a shop near you, or a brand you like, may have changed more or less.";
