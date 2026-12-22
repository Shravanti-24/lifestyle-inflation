// Run with: node --test tests/
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { deflateRawSync } = require("node:zlib");
const list = require("../web/list.js");

const prices = require("../data/prices.json");
const data = {
  ...prices,
  weights: require("../data/weights.json"),
  names: require("../data/names.json"),
  typical: [5000, 7000, 4000],
};
const match = list.makeMatcher(data.names, data.prices);
const nameOf = (text) => data.prices[match(text)?.code]?.name ?? null;
const amounts = (text) => list.readList(text).map((item) => [item.name, item.amount]);

test("bullets, tick boxes, numbering and bold text are removed", () => {
  assert.deepEqual(amounts("- [ ] **Rice**\n* Milk\n1. Soap\n2) _Tea_\n• Salt"), [
    ["Rice", null], ["Milk", null], ["Soap", null], ["Tea", null], ["Salt", null],
  ]);
});

test("amounts are read in the ways people write them", () => {
  assert.deepEqual(
    amounts("Rent ₹12,000\nMaid 2,000/-\nGym Rs. 500\nCollege bus: 900\nPG rent 15k\nPetrol 3000"),
    [["Rent", 12000], ["Maid", 2000], ["Gym", 500], ["College bus", 900], ["PG rent", 15000], ["Petrol", 3000]],
  );
});

test("amounts are turned into rupees a month", () => {
  assert.deepEqual(
    amounts("Milk ₹60/day\nFruit 210 per week\nInsurance ₹1,200 yearly\nRecharge ₹899 every 3 months"),
    [["Milk", 1825], ["Fruit", 913], ["Insurance", 100], ["Recharge", 300]],
  );
});

test("quantities and unit prices are not taken as monthly amounts", () => {
  assert.deepEqual(amounts("Rice 5kg\nEggs 12\nMilk ₹60 per litre\nAtta 10 kg 450\nMilk, 2 litres, ₹60"), [
    ["Rice", null], ["Eggs", null], ["Milk", null], ["Atta", 450], ["Milk", 60],
  ]);
});

test("a line can hold several things", () => {
  assert.deepEqual(amounts("Food: rice, dal and milk\nsoap 60, tea 120").flat(), [
    "rice", null, "dal", null, "milk", null, "soap", 60, "tea", 120,
  ]);
});

test("headings set the period, and headings, totals and table headers are not items", () => {
  const text = "# My list\n## Weekly\n- Chicken 280\n## Other\nBread 50\n\n| Item | Cost per week |\n|---|--:|\n| Milk | 300 |\nTotal: 9000";
  assert.deepEqual(amounts(text), [["Chicken", 1217], ["Bread", 50], ["Milk", 1304]]);
});

test("everyday, Hindi and brand names find their official item", () => {
  const expected = {
    doodh: "Milk: liquid", Pyaaz: "Onion", "Amul milk": "Milk: liquid", Potatoes: "Potato",
    Maggi: "Noodles", "Milk chocolate": "Chocolates, etc.", "Rent for my flat": "House Rent",
    "Auto to college": "Auto-rickshaw/e-rickshaw fare", "Jio recharge": "Telephone charges: mobile",
    Uber: "Taxi fare", "Coconut oil": "Coconut oil", "Hair oil": "Hair oil and hair colour",
  };
  for (const [text, name] of Object.entries(expected)) {
    assert.equal(nameOf(text), name, text);
    assert.equal(match(text).sure, true, text);
  }
});

test("a typo or an unexplained word is marked for checking", () => {
  assert.deepEqual(match("Tomatto"), { code: "01.1.7.2.1.01", sure: false });
  assert.equal(match("Milk frother").sure, false);
});

test("things without an official price are not guessed", () => {
  for (const text of ["Car insurance", "Bike EMI", "ChatGPT Plus", "Phone case", "Cat food", "asdfgh"]) {
    assert.equal(match(text), null, text);
  }
});

test("every name points to an official price, and to only one", () => {
  const seen = new Map();
  for (const [code, names] of Object.entries(data.names)) {
    for (const part of code.split("+")) assert.ok(data.prices[part], code);
    for (const name of names.split(", ")) {
      assert.ok(!seen.has(name), `${name}: ${code} and ${seen.get(name)}`);
      seen.set(name, code);
    }
  }
});

test("inflation is the cost now over the cost of the same things a year ago", () => {
  const small = { prices: { a: { now: [120], then: [100] }, b: { now: [100], then: [100] } }, weights: {} };
  const result = list.inflationOf([{ code: "a", amount: 600 }, { code: "b", amount: 500 }], 0, small);
  assert.equal(result.then, 1000);
  assert.ok(Math.abs(result.rate - 0.1) < 1e-12);
  assert.deepEqual(result.extra.map(Math.round), [100, 0]);
  assert.equal(list.inflationOf([], 0, small).rate, null);
});

test("someone who buys everything an average person does gets the official rate", () => {
  for (const area of [0, 1, 2]) {
    const lines = Object.keys(data.weights).map((code) => ({ code, amount: list.typicalSpend(code, area, data) }));
    const official = data.prices.all.now[area] / data.prices.all.then[area] - 1;
    assert.ok(Math.abs(list.inflationOf(lines, area, data).rate - official) < 0.0002);
  }
});

function docx(xml, method = 8) {
  const name = Buffer.from("word/document.xml");
  const body = method ? deflateRawSync(Buffer.from(xml)) : Buffer.from(xml);
  const local = Buffer.alloc(30);
  local.writeUInt32LE(0x04034b50, 0);
  local.writeUInt16LE(name.length, 26);
  const central = Buffer.alloc(46);
  central.writeUInt32LE(0x02014b50, 0);
  central.writeUInt16LE(method, 10);
  central.writeUInt32LE(body.length, 20);
  central.writeUInt16LE(name.length, 28);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(1, 10);
  end.writeUInt32LE(30 + name.length + body.length, 16);
  return new Uint8Array(Buffer.concat([local, name, body, central, name, end]));
}

test("a Word file is read: headings, paragraphs and tables", async () => {
  const p = (text, style = "") => `<w:p>${style}<w:r><w:t xml:space="preserve">${text}</w:t></w:r></w:p>`;
  const cell = (text) => `<w:tc>${p(text)}</w:tc>`;
  const xml =
    p("Weekly things", '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>') + p("Fruit &amp; nuts 210") +
    p("Monthly", '<w:pPr><w:pStyle w:val="Heading1"/></w:pPr>') +
    `<w:tbl><w:tr>${cell("Item")}${cell("Amount")}</w:tr><w:tr>${cell("Rice")}${cell("₹400")}</w:tr></w:tbl>`;
  for (const method of [0, 8]) {
    const text = await list.readFile("My list.DOCX", docx(xml, method));
    assert.deepEqual(amounts(text), [["Fruit & nuts", 913], ["Rice", 400]]);
  }
});

test("files that can't be read get a clear message", async () => {
  const bytes = new Uint8Array([1, 2, 3]);
  await assert.rejects(list.readFile("list.doc", bytes), /old Word file/);
  await assert.rejects(list.readFile("list.pdf", bytes), /can't be read/);
  await assert.rejects(list.readFile("list.docx", bytes), /can't be opened/);
  await assert.rejects(list.readFile("list.md", new Uint8Array(5e6 + 1)), /over 5 MB/);
});
