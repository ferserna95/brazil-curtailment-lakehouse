"use strict";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
  "November", "December"];
const REASONS = {
  "Energy surplus": "More energy than demand could absorb",
  Reliability: "Kept the grid within its safe limits",
  "External outage": "Transmission equipment was unavailable",
  "Not informed": "ONS gave no reason",
};
const NAMES = { wind: "Wind", solar: "Solar" };
const $ = (id) => document.getElementById(id);
const sum = (rows, key) => rows.reduce((total, row) => total + row[key], 0);

// ---------- text ----------
const number = (value, digits = 0) =>
  value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const energy = (gwh) => (gwh >= 1000 ? `${number(gwh / 1000, 1)} TWh` : `${number(gwh, gwh < 10 ? 1 : 0)} GWh`);
const percent = (value) => `${number(100 * value, 1)}%`;
const share = (rows) => {
  const curtailed = sum(rows, "curtailed_gwh");
  return curtailed / (curtailed + sum(rows, "generation_gwh")) || 0;
};

// ---------- DOM. Names come from the data, so they are always set as text ----------
function html(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}
function svg(tag, attributes = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function groupBy(rows, key) {
  const groups = new Map();
  for (const row of rows) {
    const value = typeof key === "function" ? key(row) : row[key];
    if (!groups.has(value)) groups.set(value, []);
    groups.get(value).push(row);
  }
  return groups;
}

// ---------- tooltip ----------
function showTip(event, item) {
  const tip = $("tip");
  tip.textContent = [item.title, ...item.lines].join("\n");
  tip.hidden = false;
  const box = event.currentTarget.getBoundingClientRect();
  const x = event.clientX ?? box.x + box.width / 2;
  const y = event.clientY ?? box.y + 10;
  const left = x + 14 + tip.offsetWidth > innerWidth ? x - tip.offsetWidth - 14 : x + 14;
  tip.style.left = `${Math.max(4, left)}px`;
  tip.style.top = `${Math.max(4, Math.min(y + 14, innerHeight - tip.offsetHeight - 4))}px`;
}
function hoverable(mark, hit, item) {
  hit.setAttribute("tabindex", "0");
  hit.setAttribute("role", "img");
  hit.setAttribute("aria-label", `${item.title}: ${item.lines.join(", ")}`);
  for (const name of ["pointermove", "pointerdown", "focus"]) hit.addEventListener(name, (event) => showTip(event, item));
  for (const name of ["pointerleave", "blur"]) hit.addEventListener(name, () => ($("tip").hidden = true));
  mark.append(hit);
}

// ---------- charts ----------
function ticks(max) {
  const step = [1, 2, 2.5, 5, 10].map((m) => m * 10 ** Math.floor(Math.log10(max / 4))).find((s) => max / s <= 4.5);
  const values = [];
  for (let value = 0; value < max + step; value += step) values.push(value);
  return values;
}
const roundedTop = (x, y, w, h) => {
  const r = Math.min(2, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
};
const roundedRight = (x, y, w, h) => {
  const r = Math.min(2, w, h / 2);
  return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
};

// items: {label, title, lines: [text], parts: [{value, color}]}. Parts are stacked, or side by side if grouped.
function columns(width, items, { format, grouped = false }) {
  const height = 240, left = 48, top = 14, bottom = 26;
  const plot = height - top - bottom;
  const tops = items.map((i) => (grouped ? Math.max(...i.parts.map((p) => p.value)) : sum(i.parts, "value")));
  const scale = ticks(Math.max(...tops) || 1);
  const max = scale.at(-1);
  const y = (value) => top + plot * (1 - value / max);
  const chart = svg("svg", { viewBox: `0 0 ${width} ${height}`, height });
  for (const tick of scale) {
    chart.append(svg("line", { x1: left, x2: width, y1: y(tick), y2: y(tick), class: tick ? "gridline" : "baseline" }));
    chart.append(svg("text", { x: left - 8, y: y(tick) + 4, "text-anchor": "end" }, format(tick)));
  }
  const slot = (width - left) / items.length;
  const widest = Math.max(...items.map((i) => i.label.length)) * 7 + 10;
  const every = Math.ceil(widest / slot);
  items.forEach((item, index) => {
    const mark = svg("g", { class: "mark" });
    const start = left + slot * index;
    const parts = item.parts.length;
    const thick = Math.max(1, Math.min(24, grouped ? (slot * 0.76 - 2 * (parts - 1)) / parts : slot * 0.76));
    let base = y(0);
    item.parts.forEach((part, p) => {
      const tall = y(0) - y(part.value);
      const total = grouped ? thick * parts + 2 * (parts - 1) : thick;
      const x = start + (slot - total) / 2 + (grouped ? p * (thick + 2) : 0);
      if (tall > 0.5) {
        const last = grouped || p === parts - 1 || item.parts.slice(p + 1).every((q) => !q.value);
        const gap = !grouped && p > 0 ? Math.min(2, tall - 0.5) : 0;
        const d = last
          ? roundedTop(x, base - tall, thick, tall - gap)
          : `M${x},${base - gap}V${base - tall}H${x + thick}V${base - gap}Z`;
        mark.append(svg("path", { d, class: "bar", fill: part.color }));
      }
      if (!grouped) base -= tall;
    });
    if (index % every === 0) {
      mark.append(svg("text", { x: start + slot / 2, y: height - 8, "text-anchor": "middle" }, item.label));
    }
    hoverable(mark, svg("rect", { x: start, y: top, width: slot, height: plot, class: "hit" }), item);
    chart.append(mark);
  });
  return chart;
}

// items: {label, title, lines, value, text}
function bars(width, items, color) {
  const row = 30, names = Math.min(170, Math.max(125, width * 0.4)), end = 66;
  const max = Math.max(...items.map((i) => i.value)) || 1;
  const chart = svg("svg", { viewBox: `0 0 ${width} ${row * items.length}`, height: row * items.length });
  items.forEach((item, index) => {
    const mark = svg("g", { class: "mark" });
    const y = row * index;
    const long = Math.max(1, ((width - names - end) * item.value) / max);
    const fits = Math.floor((names - 10) / 7.4);
    const label = item.label.length > fits ? `${item.label.slice(0, fits - 1)}…` : item.label;
    mark.append(svg("text", { x: names - 10, y: y + 19, "text-anchor": "end", class: "strong" }, label));
    mark.append(svg("path", { d: roundedRight(names, y + 6, long, 18), class: "bar", fill: color }));
    mark.append(svg("text", { x: names + long + 8, y: y + 19, class: "strong" }, item.text));
    hoverable(mark, svg("rect", { x: 0, y, width, height: row, class: "hit" }), item);
    chart.append(mark);
  });
  chart.append(svg("line", { x1: names, x2: names, y1: 0, y2: row * items.length, class: "baseline" }));
  return chart;
}

// Darker means a larger share. The steps are fixed, so years can be compared.
const BLUES = ["#f5fafd", "#b3d6ec", "#74b3da", "#2f86bd", "#084f8c"];
const STEPS = [0.01, 0.05, 0.15, 0.2];
const LEVELS = ["Below 1%", "1 to 5%", "5 to 15%", "15 to 20%", "Above 20%"];
const NO_DATA = "#e3e9ec";
const level = (value) => STEPS.filter((step) => value >= step).length;

// states: Map of name -> {share, cut}
function brazilMap(width, states) {
  const scale = Math.min(width, 460) / brazil.width;
  const height = brazil.height * scale;
  const chart = svg("svg", { viewBox: `0 0 ${width} ${height}`, height });
  const group = svg("g", { transform: `translate(${(width - brazil.width * scale) / 2} 0) scale(${scale})` });
  const labels = [];
  for (const place of brazil.states) {
    const data = states.get(place.name);
    const mark = svg("g", { class: "mark" });
    const shape = svg("path", { d: place.path, class: "state bar", fill: data ? BLUES[level(data.share)] : NO_DATA });
    if (data) {
      hoverable(mark, shape, {
        title: place.name, lines: [`${percent(data.share)} of its available energy`, `${energy(data.cut)} cut`],
      });
      const light = level(data.share) >= 3;
      labels.push(svg("text", {
        x: place.x, y: place.y, "text-anchor": "middle", "dominant-baseline": "central",
        class: light ? "code light" : "code", style: `font-size:${11 / scale}px`,
      }, place.id));
    } else {
      mark.append(shape);
    }
    group.append(mark);
  }
  group.append(...labels);
  chart.append(group);
  return chart;
}

// ---------- page ----------
// Browsers keep the answer for an hour. Raise this when the shape of the data changes.
const DATA_VERSION = 2;
let summary;
let brazil;
let grid;
let shownPlants = [];
let live;
const chosen = { year: null, source: "" };
const drawings = [];

function download(name, head, rows) {
  const cell = (value) => (/[",\n]/.test(value) ? `"${String(value).replaceAll('"', '""')}"` : value);
  const text = [head, ...rows].map((row) => row.map(cell).join(",")).join("\r\n");
  const link = html("a", { href: URL.createObjectURL(new Blob(["\ufeff", text], { type: "text/csv" })), download: `${name}.csv` });
  link.click();
  URL.revokeObjectURL(link.href);
}

// rows hold plain values. Numbers go to the CSV as they are and to the table with thousands separators.
function section({ id, title, lead, legend = [], head, rows, draw, wide, below }) {
  const save = html("button", { type: "button", "aria-label": `Download CSV: ${title}` }, "Download CSV");
  save.addEventListener("click", () => download(`brazil-curtailment-${id}`, head, rows));
  const chart = html("figure", { class: "chart" });
  const node = html("section", wide ? { class: "wide" } : {},
    html("div", { class: "head" }, html("h2", {}, title), save), html("p", { class: "lead" }, lead), chart);
  if (legend.length > 1) {
    node.append(html("ul", { class: "legend" },
      ...legend.map(([name, color]) => html("li", {}, html("i", { style: `background:${color}` }), name))));
  }
  if (below) node.append(below);
  const text = (value) => (typeof value === "number" ? number(value, 1) : value);
  node.append(html("details", {}, html("summary", {}, "View as table"),
    html("div", { class: "scroll" }, html("table", {},
      html("thead", {}, html("tr", {}, ...head.map((name) => html("th", { scope: "col" }, name)))),
      html("tbody", {}, ...rows.map((row) => html("tr", {}, ...row.map((value) => html("td", {}, text(value))))))))));
  $("charts").append(node);
  drawings.push(() => chart.replaceChildren(draw(Math.max(280, chart.clientWidth))));
}

function kpi(label, value, unit, note) {
  $("kpis").append(html("div", {}, html("dt", {}, label),
    html("dd", { class: "value" }, value, ...(unit ? [" ", html("small", {}, unit)] : [])),
    html("dd", { class: "note" }, note)));
}

function ranking(rows, key) {
  return [...groupBy(rows, key)]
    .map(([name, group]) => ({ name, cut: sum(group, "curtailed_gwh"), share: share(group) }))
    .sort((a, b) => b.cut - a.cut);
}
const one = (value) => Math.round(value * 10) / 10;

function render() {
  const { year, source } = chosen;
  const bySource = (table) => summary.tables[table].filter((r) => !source || r.source === source);
  const pick = (table) => bySource(table).filter((r) => !year || r.year === year);
  for (const group of ["years", "sources"]) {
    for (const button of $(group).children) {
      const active = button.dataset.value === String((group === "years" ? year : source) ?? "");
      button.setAttribute("aria-pressed", active);
    }
  }
  $("kpis").replaceChildren();
  $("charts").replaceChildren();
  drawings.length = 0;

  const months = pick("months");
  const sources = ["wind", "solar"].filter((s) => months.some((r) => r.source === s));
  const what = sources.join(" and ") || source;
  $("content").hidden = !months.length;
  $("notice").hidden = months.length > 0;
  if (!months.length) {
    $("notice").textContent = `ONS has no ${what} data for ${year}. Solar data starts in April 2024.`;
    return;
  }

  const color = `var(--${source || "both"})`;
  const [lastYear, lastMonth, lastDay] = summary.data_through.split("-").map(Number);
  const through = `${lastDay} ${LONG[lastMonth - 1]}`;
  const cut = sum(months, "curtailed_gwh");
  const states = ranking(pick("states"), "state");
  const operators = ranking(pick("operators"), "operator");
  const reasons = [...groupBy(pick("reasons"), "reason")]
    .map(([name, group]) => ({ name, cut: sum(group, "curtailed_gwh") }))
    .sort((a, b) => b.cut - a.cut);
  const hours = [...groupBy(pick("hours"), "hour")].sort((a, b) => a[0] - b[0])
    .map(([hour, group]) => ({ hour, cut: sum(group, "curtailed_gwh"), share: share(group) }));
  const clock = (hour) => `${String(hour).padStart(2, "0")}:00`;
  const worst = hours.reduce((a, b) => (b.share > a.share ? b : a));

  // Headline
  const first = months[0];
  const when = !year
    ? `From ${LONG[first.month - 1]} ${first.year} to ${through} ${lastYear}`
    : year === lastYear ? `In ${year}, up to ${through}`
        : first.month > 1 ? `From ${LONG[first.month - 1]} to December ${year}` : `In ${year}`;
  $("share").textContent = percent(share(months));
  $("context").textContent = `${when}, the grid operator cut ${energy(cut)} that ${what} plants could have produced.`;
  // Compare only with a year that has twelve months of the same sources.
  const earlier = year ? bySource("months").filter((r) => r.year === year - 1) : [];
  const before = earlier.length === 12 * sources.length ? earlier : [];
  $("drivers").textContent = before.length
    ? `The year before, the share was ${percent(share(before))}.`
    : what === "wind" && !source
      ? "ONS has no solar data before April 2024."
      : "The share compares cut energy with everything the plants could have produced.";

  const [amount, unit] = energy(cut).split(" ");
  kpi("Energy cut", amount, unit, before.length ? `${energy(sum(before, "curtailed_gwh"))} in ${year - 1}` : when);
  kpi("Main reason", reasons[0].name, "", `${percent(reasons[0].cut / cut)} of the energy cut`);
  kpi("Most affected state", states[0].name, "", `${energy(states[0].cut)} cut`);
  kpi("Worst hour", clock(worst.hour), "", `${percent(worst.share)} cut, Brasília time`);

  // Plants
  const plants = pick("plants").map((r) => ({
    key: `${r.source}-${r.plant_id}`, id: r.plant_id, name: r.plant, operator: r.operator, state: r.state, source: r.source, rows: [r],
  }));
  shownPlants = [...groupBy(plants, "key").values()].map((group) => {
    const rows = group.flatMap((p) => p.rows);
    return { ...group.at(-1), rows, cut: sum(rows, "curtailed_gwh"), share: share(rows) };
  }).sort((a, b) => b.cut - a.cut);
  const located = shownPlants.filter((p) => grid.plants[p.id]);
  const half = shownPlants.findIndex((_, i) => sum(shownPlants.slice(0, i + 1), "cut") >= cut / 2) + 1;
  $("plants-text").textContent = `${half} of ${shownPlants.length} plants account for half of the energy cut. `
    + "The larger the circle, the more energy was cut; the darker, the larger the share of what the plant could have produced. Choose one to fly to it."
    + (located.length < shownPlants.length ? ` ${shownPlants.length - located.length} not located.` : "");
  live?.show(shownPlants);

  // Months
  const byMonth = [...groupBy(months, (r) => r.year * 100 + r.month)].map(([key, group]) => {
    const y = Math.floor(key / 100), m = key % 100;
    const parts = sources.map((s) => ({
      name: NAMES[s], value: sum(group.filter((r) => r.source === s), "curtailed_gwh"), color: `var(--${s})`,
    }));
    return {
      key, parts, total: sum(parts, "value"), share: share(group), title: `${LONG[m - 1]} ${y}`,
      label: year ? MONTHS[m - 1] : `${MONTHS[m - 1]} ${y}`,
      lines: [...parts.map((p) => `${p.name} ${energy(p.value)}`), `${percent(share(group))} of available energy`],
    };
  });
  const top = byMonth.reduce((a, b) => (b.total > a.total ? b : a));
  const partial = byMonth.at(-1).key === lastYear * 100 + lastMonth;
  section({
    id: "months", wide: true, title: "Month by month",
    lead: `The highest month was ${top.title}, with ${energy(top.total)} cut.${partial ? ` ${byMonth.at(-1).title} only has data up to day ${lastDay}.` : ""} In GWh.`,
    legend: sources.map((s) => [NAMES[s], `var(--${s})`]),
    draw: (width) => columns(width, byMonth, { format: (v) => number(v) }),
    head: ["Month", ...sources.map((s) => `${NAMES[s]} cut (GWh)`), "Share of available energy (%)"],
    rows: byMonth.map((m) => [m.title, ...m.parts.map((p) => one(p.value)), one(100 * m.share)]),
  });

  // Hours and reasons
  section({
    id: "hours", title: "When in the day",
    lead: `The worst hour starts at ${clock(worst.hour)}, when ${percent(worst.share)} is cut. Share of available energy, Brasília time.`,
    draw: (width) => columns(width, hours.map((h) => ({
      label: String(h.hour).padStart(2, "0"), title: `${clock(h.hour)} to ${clock(h.hour).slice(0, 3)}59`,
      parts: [{ value: 100 * h.share, color }], lines: [`${percent(h.share)} of available energy`, `${energy(h.cut)} cut`],
    })), { format: (v) => `${number(v)}%` }),
    head: ["Hour", "Share of available energy (%)", "Cut (GWh)"],
    rows: hours.map((h) => [clock(h.hour), one(100 * h.share), one(h.cut)]),
  });
  section({
    id: "reasons", title: "Why it was cut",
    lead: "Reason given by ONS, as a share of the energy cut.",
    draw: (width) => bars(width, reasons.map((r) => ({
      label: r.name, title: r.name, value: r.cut, text: percent(r.cut / cut), lines: [`${energy(r.cut)} cut`],
    })), color),
    below: html("dl", { class: "meanings" },
      ...reasons.flatMap((r) => [html("dt", {}, r.name), html("dd", {}, REASONS[r.name] ?? "")])),
    head: ["Reason", "Cut (GWh)", "Share of the energy cut (%)"],
    rows: reasons.map((r) => [r.name, one(r.cut), one((100 * r.cut) / cut)]),
  });

  // Places and operators
  const heaviest = states.reduce((a, b) => (b.share > a.share ? b : a));
  section({
    id: "map", title: "Where the share is highest",
    lead: `${heaviest.name} loses the largest part of its own energy: ${percent(heaviest.share)}. Gray states have no ONS data for this selection.${year ? "" : " States whose data starts later only count the recent years, when more was cut."}`,
    draw: (width) => brazilMap(width, new Map(states.map((r) => [r.name, r]))),
    legend: [...LEVELS.map((name, i) => [name, BLUES[i]]), ["No data", NO_DATA]],
    head: ["State", "Share of its available energy (%)", "Cut (GWh)"],
    rows: [...states].sort((a, b) => b.share - a.share).map((r) => [r.name, one(100 * r.share), one(r.cut)]),
  });
  for (const [id, title, list, many] of [
    ["states", "Where the most energy is cut", states, "states"],
    ["operators", "Which operators lose the most", operators, "operators"],
  ]) {
    const shown = list.slice(0, 10);
    const part = percent(sum(shown.slice(0, 2), "cut") / cut);
    section({
      id, title, wide: id === "operators",
      lead: `${shown.length > 1 ? `The first two add up to ${part} of the energy cut. ` : ""}${list.length > 10 ? `The 10 largest of ${list.length} ${many}, in GWh.` : "In GWh."}`,
      draw: (width) => bars(width, shown.map((r) => ({
        label: r.name, title: r.name, value: r.cut, text: number(r.cut),
        lines: [`${energy(r.cut)} cut`, `${percent(r.share)} of its available energy`],
      })), color),
      head: [id === "states" ? "State" : "Operator", "Cut (GWh)", "Share of its available energy (%)"],
      rows: list.map((r) => [r.name, one(r.cut), one(100 * r.share)]),
    });
  }

  // Revisions
  const revised = [...groupBy(pick("revisions"), year ? "month" : "year")].sort((a, b) => a[0] - b[0])
    .map(([key, group]) => ({
      title: year ? `${LONG[key - 1]} ${year}` : String(key), label: year ? MONTHS[key - 1] : String(key),
      old: sum(group, "previous_gwh"), now: sum(group, "current_gwh"),
    }));
  if (revised.length) {
    const old = sum(revised, "old"), now = sum(revised, "now");
    const change = (a, b) => (a ? `${b > a ? "+" : ""}${number((100 * (b - a)) / a, 1)}%` : "no earlier value");
    section({
      id: "revisions", wide: true, title: "How ONS changed its own history",
      lead: `ONS republished every file on 23 December 2026. The total here went from ${energy(old)} to ${energy(now)} (${change(old, now)}). In GWh, up to November 2026.`,
      legend: [["Published on 22 December 2026", "var(--before)"], ["Published now", color]],
      draw: (width) => columns(width, revised.map((r) => ({
        ...r, parts: [{ value: r.old, color: "var(--before)" }, { value: r.now, color }],
        lines: [`22 December: ${energy(r.old)}`, `Now: ${energy(r.now)}`, `Change: ${change(r.old, r.now)}`],
      })), { format: (v) => number(v), grouped: true }),
      head: [year ? "Month" : "Year", "22 December 2026 (GWh)", "Now (GWh)"],
      rows: revised.map((r) => [r.title, one(r.old), one(r.now)]),
    });
  }
  drawings.forEach((draw) => draw());
}

function options(id, items, choose) {
  $(id).append(...items.map(([value, label]) => {
    const button = html("button", { type: "button", "data-value": value }, label);
    button.addEventListener("click", () => {
      choose(value);
      render();
    });
    return button;
  }));
}

const mapTools = {
  tip: (event, item) => showTip({ clientX: event.clientX, clientY: event.clientY, currentTarget: $("live") }, item),
  hideTip: () => ($("tip").hidden = true),
  describe: (row) => [`${energy(row.cut)} cut`, `${percent(row.share)} of its available energy`],
  total: (list) => ({ cut: sum(list, "cut"), share: share(list.flatMap((p) => p.rows)) }),
  color: (value) => BLUES[level(value)],
  ring: { wind: "#0072b2", solar: "#c44f00" },
  groupBy,
};

function watchMap() {
  const seen = new IntersectionObserver(async (entries) => {
    if (!entries.some((entry) => entry.isIntersecting)) return;
    seen.disconnect();
    try {
      live = await plantMap($("live"), grid, mapTools);
      live.show(shownPlants);
      $("map-tools").hidden = false;
      $("map-status").hidden = true;
    } catch (error) {
      console.warn("Interactive map not available:", error);
      $("live").remove();
      $("map-status").textContent = "The interactive map is not available in this browser right now. The state map below shows the same data by state.";
    }
  }, { rootMargin: "600px" });
  seen.observe($("map-area"));
}

async function load(address) {
  const answer = await fetch(address);
  if (!answer.ok) throw new Error(`${address}: status ${answer.status}`);
  return answer.json();
}

async function start() {
  let saved = false;
  // The API closes itself if it gets too much traffic. Then the page shows the copy published with it.
  const data = load(`${window.API_URL}/v1/summary?v=${DATA_VERSION}`).catch((error) => {
    console.warn("API not available:", error);
    saved = true;
    return load("snapshot.json");
  });
  try {
    [summary, brazil, grid] = await Promise.all([data, load("brazil.json"), load("grid.json")]);
  } catch (error) {
    console.error(error);
    $("notice").textContent = "The data is not available right now. Try again later.";
    return;
  }
  const years = [...new Set(summary.tables.months.map((r) => r.year))].sort((a, b) => a - b);
  chosen.year = years.at(-1);
  options("years", [...years.map((y) => [y, String(y)]), ["", "All"]], (value) => (chosen.year = value || null));
  options("sources", [["", "Wind and solar"], ["wind", "Wind"], ["solar", "Solar"]], (value) => (chosen.source = value));
  $("filters").hidden = false;
  $("map-shades").append(...LEVELS.map((name, i) => html("li", {}, html("i", { style: `background:${BLUES[i]}` }), name)));
  $("save-plants").addEventListener("click", () => download("brazil-curtailment-plants",
    ["Plant", "Operator", "State", "Source", "Cut (GWh)", "Share of its available energy (%)", "Longitude", "Latitude"],
    shownPlants.map((p) => [p.name, p.operator, p.state, NAMES[p.source], one(p.cut), one(100 * p.share), ...(grid.plants[p.id] ?? ["", ""])])));
  $("through").textContent = `Data up to ${summary.data_through}.`;
  if (saved) {
    $("saved").textContent = `Live data is not available right now. This is a saved copy, up to ${summary.data_through}.`;
    $("saved").hidden = false;
  }
  let frame;
  addEventListener("resize", () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => drawings.forEach((draw) => draw()));
  });
  render();
  watchMap();
}
start();
