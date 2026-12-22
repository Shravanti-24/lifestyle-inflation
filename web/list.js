// Reads a list, matches it to official items and works out the inflation on it.
// Nothing here touches the page or the network, so it can be tested on its own.

const DAYS = 365 / 12;
const PERIODS = [
  // [pattern, how many times it happens in a month]
  [/\bhalf[ -]?yearly\b|\b(?:every|per) (?:6|six) months\b/i, 1 / 6],
  [/\bquarterly\b|\b(?:per|a|every) quarter\b|\b(?:every|per) (?:3|three) months\b/i, 1 / 3],
  [/\bfortnightly\b|\b(?:per|a|every) fortnight\b|\b(?:every )?(?:2|two) weeks\b/i, DAYS / 14],
  [/\bdaily\b|(?:\bper|\ba|\bevery|\beach|\/) ?day\b/i, DAYS],
  [/\bweekly\b|(?:\bper|\ba|\bevery|\beach|\/) ?(?:week|wk)\b/i, DAYS / 7],
  [/\bmonthly\b|(?:\bper|\ba|\bevery|\beach|\/) ?(?:month|mo|mth)\b|\bp\.?m\b\.?/i, 1],
  [/\byearly\b|\bannual(?:ly)?\b|(?:\bper|\ba|\bevery|\beach|\/) ?(?:year|yr|annum)\b/i, 1 / 12],
];
const UNIT =
  "kgs?|kilos?|g|gms?|grams?|l|lt|ltrs?|litres?|liters?|ml|pcs?|pieces?|packs?|packets?|pkts?|" +
  "dozens?|units?|bottles?|cans?|boxes|box|tubes?|times?|x|gb|mb|mbps|bhk|cups?|plates?|people|persons?|%";
const NUMBER = "\\d+(?:,\\d+)*(?:\\.\\d+)?";
const PER_UNIT = new RegExp(`^\\s*(?:/|per\\b|a\\b|each\\b)\\s*(?:${UNIT}|each)(?![a-z])`, "i");
const QUANTITY = new RegExp(`(?:\\bx ?)?${NUMBER}\\s*(?:${UNIT})(?![a-z])`, "gi");
const MONEY = [
  new RegExp(`(?:₹|\\brs\\.?|\\binr\\b)\\s*(${NUMBER})\\s*(k\\b)?`, "i"),
  new RegExp(`(${NUMBER})\\s*(k\\b)?\\s*(?:₹|/-|rs\\b|rupees\\b|inr\\b|bucks\\b)`, "i"),
];
const TOTAL = /^(?:grand |sub ?|monthly |overall )?(?:total|sum)\b/i;
const TABLE_WORDS =
  /^(?:|#|s\.? ?no\.?|sl\.? ?no\.?|no\.?|items?|names?|things?|products?|category|expenses?|what|description|particulars|notes?|qty|quantity|frequency|(?:(?:monthly|weekly|daily|yearly|approx\.?|avg\.?|average) )?(?:amount|cost|price|spend|spending|budget|total)?)(?: (?:per|a|\/) ?(?:month|week|day|year))?(?: ?\(.*\))?(?: ?\/ ?(?:month|week|day|year))?$/i;

/** Text of a list -> [{name, amount}], amount in rupees a month, or null when not given. */
function readList(text) {
  const items = [];
  let period = null; // from a heading such as "Every week"
  let rowNumbers = false; // the table's first column only counts the rows
  text = text
    .replace(/^\uFEFF?---\r?\n[\s\S]*?\r?\n---(?:\r?\n|$)/, "")
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/<br\s*\/?>/gi, " ");

  for (const raw of text.split(/\r?\n/)) {
    if (/^\s*#{1,6}\s/.test(raw)) {
      period = findPeriod(raw);
      continue;
    }
    let line = plain(raw);
    if (!/\p{L}/u.test(line)) continue;

    if (/\|/.test(line)) {
      let cells = line.replace(/^\s*\||\|\s*$/g, "").split("|").map((cell) => cell.trim());
      if (cells.every((cell) => TABLE_WORDS.test(cell))) {
        period = findPeriod(line);
        rowNumbers = /^(?:#|.*no\.?)$/i.test(cells[0]);
        continue;
      }
      if (rowNumbers) cells = cells.slice(1);
      line = cells.filter(Boolean).join(" | ");
    }
    if (TOTAL.test(line)) continue;
    if (/:$/.test(line)) {
      period = findPeriod(line);
      continue;
    }
    for (const part of splitLine(line)) {
      const item = readItem(part, period);
      if (item) items.push(item);
    }
  }
  return items;
}

/** Remove bullets, tick boxes, numbering and Markdown marks. */
function plain(line) {
  return line
    .replace(/^[\s>]*(?:[-*+•·▪◦‣–]\s*)?(?:\[[ xX]?\]\s*)?(?:\(?\d{1,3}[.)]\s+)?/, "")
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/[*_~`]{1,3}(?=\S)|(?<=\S)[*_~`]{1,3}/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** "rice, dal and milk" is three things. "Milk, 2 litres, ₹60" is one. */
function splitLine(line) {
  const list = line.replace(/^[^:,]+:\s*(?=[^:]*\p{L}[^:]*,[^:]*\p{L})/u, ""); // "Food: rice, dal"
  let parts = list.split(/\s*[,;](?!\d)\s*/).filter(Boolean);
  if (parts.length > 1) {
    parts.push(...parts.pop().split(/\s+(?:and|&)\s+|^and\s+/i).filter(Boolean));
  }
  const named = (part) => /\p{L}{2}/u.test(readItem(part, null)?.name ?? "");
  return parts.length > 1 && parts.every(named) ? parts : [line];
}

function readItem(text, headingPeriod) {
  const times = findPeriod(text) ?? headingPeriod ?? 1;
  let rest = PERIODS.reduce((left, [pattern]) => left.replace(pattern, " "), text);
  let amount = null;
  let perUnit = false;

  for (const pattern of MONEY) {
    const found = pattern.exec(rest);
    if (!found) continue;
    const after = rest.slice(found.index + found[0].length);
    perUnit = PER_UNIT.test(after); // "₹60 per litre" doesn't say how much a month
    if (!perUnit) amount = toNumber(found[1], found[2]);
    rest = rest.slice(0, found.index) + " " + after.replace(perUnit ? PER_UNIT : /^/, "");
    break;
  }
  rest = rest.replace(QUANTITY, " ");
  if (amount === null && !perUnit) {
    const found = new RegExp(`(^|[\\s:=|(~-])(${NUMBER})\\s*(k)?[\\s).|]*$`, "i").exec(rest);
    if (found) {
      const value = toNumber(found[2], found[3]);
      const separated = /[:=|(~-]\s*$/.test(rest.slice(0, found.index) + found[1]);
      // Without a separator, a small number is more likely a count: "Eggs 12".
      if (separated || value >= 50) amount = value;
      rest = rest.slice(0, found.index);
    }
  }
  const name = rest
    .replace(/\(\s*\)|\|/g, " ")
    .replace(/\s+/g, " ")
    .replace(/^\s*(?:for|on)\s+/i, "")
    .replace(/^[\s:=~,.(–—-]+|[\s:=~,.(–—/@-]+$/g, "");
  if (!/\p{L}/u.test(name)) return null;
  return { name, amount: amount === null ? null : Math.round(amount * times) };
}

function findPeriod(text) {
  return PERIODS.find(([pattern]) => pattern.test(text))?.[1] ?? null;
}

function toNumber(digits, thousand) {
  return Number(digits.replace(/,/g, "")) * (thousand ? 1000 : 1);
}

// ---------------------------------------------------------------- matching

// Money that isn't spent on a priced item, or that the official data has no item for.
const NOT_PRICED = new Set(
  ("insurance loan emi sip investment invest saving tax donation charity premium policy fine " +
    "challan toll parking gift repair servicing service deposit salary income pocket credit " +
    "charger case cover accessory cat dog pet").split(" "),
);
const FILLER = new Set(
  ("my our the a an of and or in on to with some any new monthly bill bills charge fee fees cost expense " +
    "expenses use buy buying i we get plan subscription pack packet daily regular home " +
    "local fresh organic brand good amul nandini heritage mother britannia nestle tata fortune " +
    "india gate daawat aavin small big large extra other misc online family personal").split(" "),
);

function words(text) {
  return text
    .toLowerCase()
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .replace(/['’]/g, "")
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean)
    .map(singular);
}

function singular(word) {
  if (word.length < 4 || /(?:ss|us|is)$/.test(word)) return word;
  if (/ies$/.test(word)) return word.slice(0, -3) + "y";
  if (/(?:sh|ch|x|ss|o)es$/.test(word)) return word.slice(0, -2);
  return word.replace(/s$/, "");
}

/** names: {code: "comma, separated, names"}. Returns a function that finds the official item. */
function makeMatcher(names, prices) {
  const phrases = new Map();
  const add = (phrase, code) => {
    const key = words(phrase).join(" ");
    if (key && !phrases.has(key)) phrases.set(key, code);
  };
  for (const [code, list] of Object.entries(names)) {
    for (const phrase of list.split(",")) add(phrase, code);
  }
  for (const [code, price] of Object.entries(prices)) add(price.name, code);
  const longest = Math.max(...[...phrases.keys()].map((key) => key.split(" ").length));

  /** The longest known phrase. On a tie the later one wins: "milk chocolate" is chocolate. */
  function find(list) {
    for (let size = Math.min(longest, list.length); size > 0; size--) {
      for (let start = list.length - size; start >= 0; start--) {
        const code = phrases.get(list.slice(start, start + size).join(" "));
        if (code) return { code, rest: [...list.slice(0, start), ...list.slice(start + size)] };
      }
    }
    return null;
  }

  /** The other words say nothing different: "Jio" in "Jio recharge" is also a phone bill. */
  function explained(rest, code) {
    const others = rest.filter((word) => !FILLER.has(word));
    return others.length === 0 || phrases.get(others.join(" ")) === code;
  }

  function findTypo(list) {
    let best = null;
    for (const [index, word] of list.entries()) {
      if (word.length < 5 || FILLER.has(word)) continue;
      const allowed = word.length < 8 ? 1 : 2;
      for (const [phrase, code] of phrases) {
        if (phrase.includes(" ") || phrase.length < 5) continue;
        const distance = editDistance(word, phrase, allowed);
        if (distance <= allowed && (!best || distance < best.distance)) {
          best = { code, distance, rest: list.filter((_, other) => other !== index) };
        }
      }
    }
    return best;
  }

  /** {code, sure}, or null when there is no official item for it. */
  return function match(name) {
    // "Rent for my flat" is about rent, so what comes before "for" is tried first.
    const head = name.split(/\s+(?:for|from|at|with|near|to)\s+|\s*[(|]\s*/i)[0];
    for (const text of new Set([name, head])) {
      const key = words(text);
      if (phrases.has(key.join(" "))) return { code: phrases.get(key.join(" ")), sure: true };
    }
    if (words(name).some((word) => NOT_PRICED.has(word))) return null;
    for (const text of new Set([head, name])) {
      const found = find(words(text));
      if (found) return { code: found.code, sure: explained(found.rest, found.code) };
    }
    const typo = findTypo(words(head));
    return typo && { code: typo.code, sure: false };
  };
}

/** Letters to add, drop, change or swap to get from a to b. Stops caring above `limit`. */
function editDistance(a, b, limit) {
  if (Math.abs(a.length - b.length) > limit) return limit + 1;
  const rows = [Array.from({ length: b.length + 1 }, (_, i) => i)];
  for (let i = 1; i <= a.length; i++) {
    rows[i] = [i];
    for (let j = 1; j <= b.length; j++) {
      const change = a[i - 1] === b[j - 1] ? 0 : 1;
      rows[i][j] = Math.min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + change);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        rows[i][j] = Math.min(rows[i][j], rows[i - 2][j - 2] + 1);
      }
    }
  }
  return rows[a.length][b.length];
}

// ------------------------------------------------------------------- maths

/** How prices of an official item, or a group of them, moved. Base: 2024 = 100. */
function priceOf(code, area, data) {
  const single = data.prices[code];
  if (single) return { now: single.now[area], then: single.then[area] };
  const sum = { now: 0, then: 0 };
  let total = 0;
  for (const part of code.split("+")) {
    const weight = weightOf(part, area, data);
    total += weight;
    sum.now += weight * data.prices[part].now[area];
    sum.then += weight * data.prices[part].then[area];
  }
  return { now: sum.now / total, then: sum.then / total };
}

function weightOf(code, area, data) {
  let weight = 0;
  for (const part of code.split("+")) {
    for (const [item, weights] of Object.entries(data.weights)) {
      if (item === part || item.startsWith(part + ".")) weight += weights[area];
    }
  }
  return weight;
}

/** What an average person in India spends on it in a month, at today's prices. */
function typicalSpend(code, area, data) {
  return data.typical[area] * weightOf(code, area, data) * (priceOf(code, area, data).now / 100);
}

/** lines: [{code, amount}] with rupees a month now -> the same things a year ago. */
function inflationOf(lines, area, data) {
  let now = 0;
  let then = 0;
  const extra = lines.map(({ code, amount }) => {
    const price = priceOf(code, area, data);
    const before = (amount * price.then) / price.now;
    now += amount;
    then += before;
    return amount - before;
  });
  return { now, then, extra, rate: then > 0 ? now / then - 1 : null };
}

// ------------------------------------------------------------------- files

const MAX_FILE = 5e6;
const MAX_UNZIPPED = 20e6;

/** File name and bytes -> text. Throws an Error with a message for the reader. */
async function readFile(name, bytes) {
  if (bytes.length > MAX_FILE) throw new Error("That file is over 5 MB. Try one with just the list.");
  if (/\.docx$/i.test(name)) return wordText(await unzip(bytes, "word/document.xml"));
  if (/\.(?:md|markdown|txt)$/i.test(name)) return new TextDecoder().decode(bytes);
  if (/\.doc$/i.test(name)) {
    throw new Error("That is an old Word file. In Word, use Save As and pick .docx, then try again.");
  }
  throw new Error("That file type can't be read. Use a Word (.docx), .md or .txt file.");
}

/** Take one file out of a zip, which is what a .docx is. */
async function unzip(bytes, wanted) {
  const broken = new Error("That Word file can't be opened. It may be damaged or have a password.");
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  try {
    let end = bytes.length - 22;
    while (view.getUint32(end, true) !== 0x06054b50) end--;
    let at = view.getUint32(end + 16, true);
    for (let left = view.getUint16(end + 10, true); left > 0; left--) {
      const method = view.getUint16(at + 10, true);
      const size = view.getUint32(at + 20, true);
      const nameLength = view.getUint16(at + 28, true);
      const name = new TextDecoder().decode(bytes.subarray(at + 46, at + 46 + nameLength));
      if (name === wanted) {
        const local = view.getUint32(at + 42, true);
        const start = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
        const packed = bytes.subarray(start, start + size);
        return new TextDecoder().decode(method === 0 ? packed : await inflate(packed));
      }
      at += 46 + nameLength + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
    }
  } catch {
    throw broken;
  }
  throw broken;
}

async function inflate(packed) {
  const stream = new Blob([packed]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  const chunks = [];
  let size = 0;
  for (const reader = stream.getReader(); ; ) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > MAX_UNZIPPED) throw new Error("Too big");
    chunks.push(value);
  }
  return new Uint8Array(await new Blob(chunks).arrayBuffer());
}

/** The words of a Word document: a line per paragraph, "a | b" per table row, # for headings. */
function wordText(xml) {
  const lines = [];
  let line = "";
  let row = null;
  for (const [, tag, text] of xml.matchAll(/<(\/?[\w:]+(?:\s[^<>]*)?\/?)>([^<]*)/g)) {
    const name = tag.match(/^\/?[\w:]+/)[0];
    if (name === "w:t") line += decode(text);
    else if (name === "w:tab") line += /w:pos=/.test(tag) ? "" : " ";
    else if (name === "w:br") line += "\n";
    else if (name === "w:pStyle" && /"(?:Heading|Title)/i.test(tag)) line = "# " + line;
    else if (name === "w:tr") row = [];
    else if (name === "/w:p") {
      if (row) row.push(line.replace(/\n|^# /g, " "));
      else lines.push(line);
      line = "";
    } else if (name === "/w:tc" && row) row.push("|");
    else if (name === "/w:tr" && row) {
      lines.push("| " + row.join(" "));
      row = null;
    }
  }
  return lines.join("\n");
}

function decode(text) {
  const named = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };
  return text.replace(/&(?:#(\d+)|#x([\da-f]+)|(\w+));/gi, (all, decimal, hex, name) =>
    name ? (named[name] ?? all) : String.fromCodePoint(decimal ?? parseInt(hex, 16)),
  );
}

if (typeof module !== "undefined") {
  module.exports = { readList, makeMatcher, priceOf, weightOf, typicalSpend, inflationOf, readFile };
}
