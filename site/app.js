"use strict";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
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
function showTooltip(event, item) {
  const tooltip = $("tooltip");
  tooltip.replaceChildren(html("div", { class: "title" }, item.title));
  for (const line of item.lines) {
    const row = html("div", { class: "row" });
    if (line.color) row.append(html("i", { style: `background:${line.color}` }));
    row.append(html("strong", {}, line.value), html("span", {}, line.label));
    tooltip.append(row);
  }
  tooltip.hidden = false;
  const box = event.currentTarget.getBoundingClientRect();
  const x = event.clientX ?? box.x + box.width / 2;
  const y = event.clientY ?? box.y + 10;
  const left = x + 14 + tooltip.offsetWidth > innerWidth ? x - tooltip.offsetWidth - 14 : x + 14;
  tooltip.style.left = `${Math.max(4, left)}px`;
  tooltip.style.top = `${Math.max(4, Math.min(y + 14, innerHeight - tooltip.offsetHeight - 4))}px`;
}
function hoverable(mark, hit, item) {
  hit.setAttribute("tabindex", "0");
  hit.setAttribute("role", "img");
  hit.setAttribute("aria-label", `${item.title}: ${item.lines.map((l) => `${l.value} ${l.label}`).join(", ")}`);
  hit.addEventListener("pointermove", (event) => showTooltip(event, item));
  hit.addEventListener("focus", (event) => showTooltip(event, item));
  for (const name of ["pointerleave", "blur"]) hit.addEventListener(name, () => ($("tooltip").hidden = true));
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
  const r = Math.min(4, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
};
const roundedRight = (x, y, w, h) => {
  const r = Math.min(4, w, h / 2);
  return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
};

// items: {label, title, lines, parts: [{value, color}]}. Parts are stacked, or side by side if grouped.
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
    mark.append(svg("text", { x: names - 10, y: y + 19, "text-anchor": "end", class: "name" }, label));
    mark.append(svg("path", { d: roundedRight(names, y + 6, long, 18), class: "bar", fill: color }));
    mark.append(svg("text", { x: names + long + 8, y: y + 19, class: "number" }, item.text));
    hoverable(mark, svg("rect", { x: 0, y, width, height: row, class: "hit" }), item);
    chart.append(mark);
  });
  chart.append(svg("line", { x1: names, x2: names, y1: 0, y2: row * items.length, class: "baseline" }));
  return chart;
}

// ---------- page ----------
let summary;
const drawings = [];

function card({ title, note, legend = [], head, rows, draw, wide, below }) {
  const plot = html("div");
  const node = html("section", { class: wide ? "card wide" : "card" }, html("h2", {}, title), html("p", {}, note));
  if (legend.length > 1) {
    const keys = legend.map(([name, color]) => html("span", {}, html("i", { style: `background:${color}` }), name));
    node.append(html("div", { class: "legend" }, ...keys));
  }
  const body = rows.map((row) => html("tr", {}, ...row.map((cell) => html("td", {}, cell))));
  const table = html("table", {},
    html("thead", {}, html("tr", {}, ...head.map((name) => html("th", { scope: "col" }, name)))),
    html("tbody", {}, ...body));
  node.append(plot);
  if (below) node.append(below);
  node.append(html("details", {}, html("summary", {}, "View as table"), html("div", { class: "scroll" }, table)));
  $("charts").append(node);
  drawings.push(() => plot.replaceChildren(draw(Math.max(280, plot.clientWidth))));
}

function tile(label, value, note) {
  $("tiles").append(html("div", { class: "tile" },
    html("div", { class: "label" }, label), html("div", { class: "value" }, value), html("div", { class: "note" }, note)));
}

function ranking(rows, key) {
  return [...groupBy(rows, key)]
    .map(([name, group]) => ({ name, curtailed: sum(group, "curtailed_gwh"), share: share(group) }))
    .sort((a, b) => b.curtailed - a.curtailed);
}

function render() {
  const year = Number($("year").value) || null;
  const source = $("source").value;
  const pick = (table) =>
    summary.tables[table].filter((r) => (!year || r.year === year) && (!source || r.source === source));
  const color = source ? `var(--${source})` : "var(--total)";
  $("tiles").replaceChildren();
  $("charts").replaceChildren();
  drawings.length = 0;

  const months = pick("months");
  const [lastYear, lastMonth] = summary.data_through.split("-").map(Number);
  $("content").hidden = false;
  if (!months.length) {
    $("status").hidden = false;
    $("status").textContent = "There is no data for this source and year.";
    $("content").hidden = true;
    return;
  }
  $("status").hidden = true;

  const curtailed = sum(months, "curtailed_gwh");
  const states = ranking(pick("states"), "state");
  const operators = ranking(pick("operators"), "operator");
  const reasons = [...groupBy(pick("reasons"), "reason")]
    .map(([name, group]) => ({ name, curtailed: sum(group, "curtailed_gwh") }))
    .sort((a, b) => b.curtailed - a.curtailed);

  tile("Curtailed energy", energy(curtailed), year ? `in ${year}` : `since ${MONTHS[months[0].month - 1]} ${months[0].year}`);
  tile("Share of available energy", percent(share(months)), "curtailed ÷ (actual + curtailed)");
  tile("Main reason", reasons[0].name, `${percent(reasons[0].curtailed / curtailed)} of curtailed energy`);
  tile("Most affected state", states[0].name, `${energy(states[0].curtailed)} curtailed`);

  const sources = source ? [source] : ["wind", "solar"];
  const byMonth = [...groupBy(months, (r) => r.year * 100 + r.month)].map(([key, group]) => {
    const name = MONTHS[(key % 100) - 1];
    const full = `${name} ${Math.floor(key / 100)}`;
    const parts = sources.map((s) => ({
      name: NAMES[s], value: sum(group.filter((r) => r.source === s), "curtailed_gwh"), color: `var(--${s})`,
    }));
    return {
      label: year ? name : full, title: full, parts,
      lines: [
        ...parts.map((p) => ({ value: energy(p.value), label: p.name, color: p.color })),
        { value: percent(share(group)), label: "of available energy" },
      ],
    };
  });
  card({
    wide: true,
    title: "Curtailed energy by month",
    note: months.at(-1).month === lastMonth && months.at(-1).year === lastYear
      ? `GWh. ${MONTHS[lastMonth - 1]} ${lastYear} is incomplete.` : "GWh",
    legend: sources.map((s) => [NAMES[s], `var(--${s})`]),
    draw: (width) => columns(width, byMonth, { format: (v) => number(v) }),
    head: ["Month", ...sources.map((s) => `${NAMES[s]} (GWh)`), "Share"],
    rows: byMonth.map((m) => [m.title, ...m.parts.map((p) => number(p.value)), m.lines.at(-1).value]),
  });

  const byHour = [...groupBy(pick("hours"), "hour")].sort((a, b) => a[0] - b[0]).map(([hour, group]) => {
    const label = String(hour).padStart(2, "0");
    return {
      label, title: `${label}:00 to ${label}:59`, parts: [{ value: 100 * share(group), color }],
      lines: [
        { value: percent(share(group)), label: "of available energy", color },
        { value: energy(sum(group, "curtailed_gwh")), label: "curtailed" },
      ],
    };
  });
  card({
    title: "Share curtailed by hour of the day",
    note: "% of available energy, Brasília time",
    draw: (width) => columns(width, byHour, { format: (v) => `${number(v)}%` }),
    head: ["Hour", "Share", "Curtailed"],
    rows: byHour.map((h) => [h.title, ...h.lines.map((l) => l.value)]),
  });

  card({
    title: "Why it was curtailed",
    note: "Reason given by ONS, % of curtailed energy",
    draw: (width) => bars(width, reasons.map((r) => ({
      label: r.name, title: r.name, value: r.curtailed, text: percent(r.curtailed / curtailed),
      lines: [{ value: energy(r.curtailed), label: "curtailed", color }],
    })), color),
    below: html("dl", {}, ...reasons.flatMap((r) => [html("dt", {}, r.name), html("dd", {}, REASONS[r.name] ?? "")])),
    head: ["Reason", "Meaning", "Curtailed", "Share"],
    rows: reasons.map((r) => [r.name, REASONS[r.name] ?? "", energy(r.curtailed), percent(r.curtailed / curtailed)]),
  });

  for (const [title, list, name] of [
    ["Curtailed energy by state", states, "State"],
    ["Curtailed energy by operator", operators, "Operator"],
  ]) {
    const shown = list.slice(0, 10);
    card({
      title,
      note: list.length > shown.length ? `GWh, 10 largest of ${list.length}` : "GWh",
      draw: (width) => bars(width, shown.map((r) => ({
        label: r.name, title: r.name, value: r.curtailed, text: number(r.curtailed),
        lines: [{ value: energy(r.curtailed), label: "curtailed", color }, { value: percent(r.share), label: "of its available energy" }],
      })), color),
      head: [name, "Curtailed (GWh)", "Share of its energy"],
      rows: list.map((r) => [r.name, number(r.curtailed), percent(r.share)]),
    });
  }

  const revised = [...groupBy(pick("revisions"), year ? "month" : "year")].sort((a, b) => a[0] - b[0])
    .map(([key, group]) => {
      const before = sum(group, "previous_gwh"), now = sum(group, "current_gwh");
      return {
        label: year ? MONTHS[key - 1] : String(key), title: year ? `${MONTHS[key - 1]} ${year}` : String(key),
        parts: [{ value: before, color: "var(--before)" }, { value: now, color }],
        lines: [
          { value: energy(before), label: "on 22 December", color: "var(--before)" },
          { value: energy(now), label: "now", color },
          { value: before ? `${now > before ? "+" : ""}${number((100 * (now - before)) / before, 1)}%` : "–", label: "change" },
        ],
      };
    });
  if (revised.length) {
    card({
      wide: true,
      title: "How ONS revised its own history",
      note: "Curtailed GWh as published on 22 December 2026 and now. ONS republished every file on 23 December.",
      legend: [["On 22 December", "var(--before)"], ["Now", color]],
      draw: (width) => columns(width, revised, { format: (v) => number(v), grouped: true }),
      head: [year ? "Month" : "Year", "On 22 December", "Now", "Change"],
      rows: revised.map((r) => [r.title, ...r.lines.map((l) => l.value)]),
    });
  }
  drawings.forEach((draw) => draw());
}

async function start() {
  try {
    const answer = await fetch(`${window.API_URL}/v1/summary`);
    if (!answer.ok) throw new Error(`status ${answer.status}`);
    summary = await answer.json();
  } catch (error) {
    console.error(error);
    $("status").textContent = "The data is not available right now. The API closes itself if it gets too much traffic. Try again later.";
    return;
  }
  const years = [...new Set(summary.tables.months.map((r) => r.year))].sort((a, b) => b - a);
  $("year").append(...years.map((y) => html("option", { value: y }, String(y))), html("option", { value: "" }, "All years"));
  $("through").textContent = `Data through ${summary.data_through}`;
  for (const id of ["year", "source"]) $(id).addEventListener("change", render);
  let frame;
  addEventListener("resize", () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => drawings.forEach((draw) => draw()));
  });
  render();
}
start();
