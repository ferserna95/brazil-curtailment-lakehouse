"use strict";
// Interactive plant map: relief, rivers, the transmission grid and one circle per plant.
// Loaded only when the reader gets near it. If anything fails, the state map further down still tells the story.
const LIB = "https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.2/dist/maplibre-gl";
const LIB_JS = "sha384-X6kbdejl82fAIaiA17OIV7LfhWyT6rQvwuUjE6h1+vcrMM+DMjVkzy6lgHDrNksF";
const LIB_CSS = "sha384-uTttxo/aOKbdE5RlD/SPzSDoDmNvGlUYPjONi2MN/b7c9HPSvW07OIuyP7uL6jxK";
const RELIEF = {
  type: "raster-dem", encoding: "terrarium", tileSize: 256, maxzoom: 12,
  tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"],
  attribution: 'Relief: <a href="https://registry.opendata.aws/terrain-tiles/">Terrain Tiles</a>, SRTM courtesy of USGS',
};
// Opens on the Northeast and the north of Minas Gerais, where most of the energy is cut.
const START = [[-49.5, -18.2], [-34.8, -2.6]];
const EMPTY = { type: "FeatureCollection", features: [] };

function addAsset(tag, attributes) {
  return new Promise((resolve, reject) => {
    document.head.append(Object.assign(document.createElement(tag), attributes,
      { crossOrigin: "anonymous", onload: resolve, onerror: () => reject(new Error(`could not load ${tag}`)) }));
  });
}

function mapStyle(country) {
  const brazil = { type: "MultiPolygon", coordinates: country.map((ring) => [ring]) };
  const world = [[-179, -85], [179, -85], [179, 85], [-179, 85], [-179, -85]];
  const abroad = { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [world, ...country] } };
  const here = ["within", brazil];
  const base = (id, type, layer, paint, more = {}) => ({ id, type, source: "base", "source-layer": layer, paint, ...more });
  const onLand = (level) => ["all", ["==", ["get", "admin_level"], level], ["!=", ["get", "maritime"], 1]];
  const font = { "text-font": ["Noto Sans Regular"], "text-field": ["coalesce", ["get", "name:pt"], ["get", "name"]] };
  const halo = { "text-color": "#3d6480", "text-halo-color": "#ffffff", "text-halo-width": 1.4 };
  const grid = (id, filter, color, thin, thick) => ({
    id, type: "line", source: "grid", filter, layout: { "line-cap": "round" },
    paint: { "line-color": color, "line-opacity": 0.75, "line-width": ["interpolate", ["linear"], ["zoom"], 4, thin, 9, thick] },
  });
  // Circles grow with the zoom, and names stay just outside them.
  const grow = (make) => ["interpolate", ["linear"], ["zoom"], ...[[3.5, 0.75], [7, 1.5], [11, 2.2]].flatMap(([zoom, by]) => [zoom, make(["*", ["get", "radius"], by])])];
  const plantName = {
    "text-font": ["Noto Sans Regular"], "text-field": ["get", "label"], "text-size": 12.5, "text-anchor": "left",
    "text-radial-offset": grow((radius) => ["/", ["+", radius, 5], 12.5]), "text-variable-anchor": ["left", "right", "top", "bottom"], "text-justify": "auto",
    "symbol-sort-key": ["-", 0, ["get", "cut"]],
  };
  const plantInk = { "text-color": "#14242f", "text-halo-color": "#ffffff", "text-halo-width": 1.8 };
  return {
    version: 8,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: {
      base: { type: "vector", url: "https://tiles.openfreemap.org/planet" }, relief: RELIEF, ground: RELIEF,
      abroad: { type: "geojson", data: abroad }, grid: { type: "geojson", data: EMPTY }, plants: { type: "geojson", data: EMPTY, promoteId: "key", attribution: "Plants and grid: ONS" },
    },
    layers: [
      { id: "land", type: "background", paint: { "background-color": "#e4eff7" } },
      { id: "relief", type: "hillshade", source: "relief", paint: {
        "hillshade-shadow-color": "#3f7ba6", "hillshade-highlight-color": "#ffffff", "hillshade-accent-color": "#7fb0d2", "hillshade-exaggeration": 0.5 } },
      { id: "abroad", type: "fill", source: "abroad", paint: { "fill-color": "#eef2f4", "fill-antialias": false,
        "fill-opacity": ["interpolate", ["linear"], ["zoom"], 7, 0.82, 10, 0] } },
      base("sea", "fill", "water", { "fill-color": "#8fbfde" }, { filter: ["==", ["get", "class"], "ocean"] }),
      base("rivers", "line", "waterway", { "line-color": "#3f94c6", "line-opacity": 0.6,
        "line-width": ["interpolate", ["linear"], ["zoom"], 5, 0.5, 9, 1.4, 13, 3] }, { filter: ["==", ["get", "class"], "river"] }),
      base("lakes", "fill", "water", { "fill-color": "#5fa5cf" }, { filter: ["!=", ["get", "class"], "ocean"] }),
      base("states", "line", "boundary", { "line-color": "#5f8fae", "line-width": 0.9, "line-dasharray": [3, 2] }, { filter: onLand(4) }),
      base("countries", "line", "boundary", { "line-color": "#2d5f80", "line-width": 1.6 }, { filter: onLand(2) }),
      base("roads", "line", "transportation", { "line-color": "#ffffff", "line-width": 1.2, "line-opacity": 0.8 },
        { minzoom: 9, filter: ["match", ["get", "class"], ["motorway", "trunk", "primary"], true, false] }),
      grid("grid-230", ["<", ["get", "kv"], 345], "#8a9aa5", 0.4, 1.4),
      grid("grid-500", ["all", [">=", ["get", "kv"], 345], ["<", ["get", "kv"], 600]], "#4d6475", 0.8, 2.4),
      grid("grid-800", [">=", ["get", "kv"], 600], "#14242f", 1.5, 3.6),
      base("cities", "symbol", "place", halo, { filter: ["all", ["==", ["get", "class"], "city"], ["<=", ["get", "rank"], 5], here], layout: { ...font, "text-size": 11.5 } }),
      base("towns", "symbol", "place", halo, { minzoom: 9.5, filter: ["all", ["==", ["get", "class"], "town"], here], layout: { ...font, "text-size": 11.5 } }),
      base("state-names", "symbol", "place", { ...halo, "text-color": "#2d5f80" }, { maxzoom: 7.5, filter: ["all", ["==", ["get", "class"], "state"], here],
        layout: { ...font, "text-size": 12.5, "text-transform": "uppercase", "text-letter-spacing": 0.12, "text-max-width": 7 } }),
      { id: "plants", type: "circle", source: "plants", layout: { "circle-sort-key": ["-", 0, ["get", "radius"]] }, paint: {
        "circle-radius": grow((radius) => radius), "circle-color": ["get", "color"], "circle-opacity": 0.9,
        "circle-stroke-color": ["get", "ring"],
        "circle-stroke-width": ["case", ["boolean", ["feature-state", "active"], false], 4, 1.8],
      } },
      { id: "plant-names-main", type: "symbol", source: "plants", maxzoom: 6.5, filter: ["get", "main"], layout: plantName, paint: plantInk },
      { id: "plant-names", type: "symbol", source: "plants", minzoom: 6.5, layout: plantName, paint: plantInk },
    ],
  };
}

const points = (features) => ({ type: "FeatureCollection", features });

// tools: { tip(event, item), hideTip(), text helpers, colors }. Returns { show(rows) }, called on every filter change.
async function plantMap(box, grid, tools) {
  await Promise.all([
    addAsset("link", { rel: "stylesheet", href: `${LIB}.css`, integrity: LIB_CSS }),
    addAsset("script", { src: `${LIB}.js`, integrity: LIB_JS }),
  ]);
  const small = box.clientWidth < 500;
  const around = (places) => places.reduce((b, at) => b.extend(at), new maplibregl.LngLatBounds(places[0], places[0]));
  const country = around(Object.values(grid.plants));
  const home = { padding: small ? 24 : { top: 40, bottom: 40, left: 60, right: 60 }, pitch: 0, bearing: 0 };
  const map = new maplibregl.Map({
    container: box, style: mapStyle(grid.country), bounds: START, fitBoundsOptions: { padding: small ? 10 : 24 }, minZoom: 2.8, maxZoom: 14, maxPitch: 65,
    maxBounds: [[-95, -45], [-15, 17]], cooperativeGestures: true, attributionControl: { compact: true },
  });
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
  map.addControl(new maplibregl.FullscreenControl(), "top-right");
  map.addControl(new maplibregl.ScaleControl(), "bottom-left");
  await new Promise((resolve, reject) => {
    // Browsers pause drawing in hidden tabs, so only the time in view counts.
    let seconds = 0;
    const clock = setInterval(() => {
      if (!document.hidden) seconds += 1;
      if (seconds < 25) return;
      clearInterval(clock);
      reject(new Error("map timed out"));
    }, 1000);
    map.once("load", () => { clearInterval(clock); resolve(); });
  }).catch((error) => { map.remove(); throw error; });
  map.setTerrain({ source: "ground", exaggeration: 1.3 });
  map.getSource("grid").setData(points(grid.lines.map(([kv, ...at]) => ({
    type: "Feature", properties: { kv }, geometry: { type: "LineString", coordinates: [at.slice(0, 2), at.slice(2)] },
  }))));
  box.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show"); // still one tap away, and in the footer

  const $ = (id) => document.getElementById(id);
  const pick = $("pick"), chosen = $("chosen"), lines = $("lines");
  let rows = new Map();
  let active = null;
  const mark = (key) => {
    if (active !== null) map.setFeatureState({ source: "plants", id: active }, { active: false });
    active = key;
    if (active !== null) map.setFeatureState({ source: "plants", id: active }, { active: true });
  };

  function card(title, details) {
    chosen.hidden = false;
    const strong = Object.assign(document.createElement("strong"), { textContent: title });
    chosen.replaceChildren(strong, ...details.map((text) => Object.assign(document.createElement("span"), { textContent: text })));
  }
  function openPlant(key) {
    const row = rows.get(key);
    pick.value = `plant:${key}`;
    mark(key);
    card(row.name, [`${row.operator}, ${row.state}`, ...tools.describe(row)]);
    map.flyTo({ center: row.at, zoom: 10.5, pitch: 50, bearing: -15, duration: 2600 });
  }
  function openState(name) {
    const inside = [...rows.values()].filter((row) => row.state === name);
    mark(null);
    card(name, [`${inside.length} ${inside.length === 1 ? "plant" : "plants"}`, ...tools.describe(tools.total(inside))]);
    map.fitBounds(around(inside.map((row) => row.at)), { padding: 70, maxZoom: 9, pitch: 0, bearing: 0, duration: 1800 });
  }
  function back() {
    pick.value = "";
    chosen.hidden = true;
    mark(null);
    map.fitBounds(country, { ...home, duration: 1800 });
  }

  pick.addEventListener("change", () => {
    const [kind, ...name] = pick.value.split(":");
    if (kind === "plant") openPlant(name.join(":"));
    else if (kind === "state") openState(name.join(":"));
    else back();
  });
  $("home").addEventListener("click", back);
  lines.addEventListener("click", () => {
    const on = lines.getAttribute("aria-pressed") !== "true";
    lines.setAttribute("aria-pressed", on);
    for (const id of ["grid-230", "grid-500", "grid-800"]) map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
  });
  map.on("click", "plants", (event) => openPlant(event.features[0].properties.key));
  map.on("mousemove", "plants", (event) => {
    map.getCanvas().style.cursor = "pointer";
    const row = rows.get(event.features[0].properties.key);
    if (row) tools.tip(event.originalEvent, { title: row.name, lines: [`${row.operator}, ${row.state}`, ...tools.describe(row)] });
  });
  map.on("mouseleave", "plants", () => { map.getCanvas().style.cursor = ""; tools.hideTip(); });

  function show(list) {
    const placed = list.filter((row) => grid.plants[row.id]).map((row) => ({ ...row, at: grid.plants[row.id] }));
    rows = new Map(placed.map((row) => [row.key, row]));
    const largest = Math.max(...placed.map((row) => row.cut), 1e-9);
    const main = new Set([...placed].sort((a, b) => b.cut - a.cut).slice(0, small ? 3 : 6).map((row) => row.key));
    mark(null);
    map.getSource("plants").setData(points(placed.map((row) => ({
      type: "Feature", geometry: { type: "Point", coordinates: row.at },
      properties: {
        key: row.key, cut: row.cut, main: main.has(row.key), label: row.name.replace(/^Conj\. /, ""),
        radius: 3 + (small ? 15 : 19) * Math.sqrt(row.cut / largest), color: tools.color(row.share), ring: tools.ring[row.source],
      },
    }))));

    const before = pick.value;
    const names = placed.map((row) => row.name);
    const listed = (row) => (names.indexOf(row.name) === names.lastIndexOf(row.name) ? row.name : `${row.name} (${row.source})`);
    const states = Map.groupBy ? Map.groupBy(placed, (row) => row.state) : tools.groupBy(placed, "state");
    pick.replaceChildren(new Option("Go to a plant or state", ""), ...[...states].sort((a, b) => a[0].localeCompare(b[0])).map(([state, inside]) => {
      const group = Object.assign(document.createElement("optgroup"), { label: state });
      group.append(new Option(`All of ${state}`, `state:${state}`),
        ...inside.sort((a, b) => a.name.localeCompare(b.name)).map((row) => new Option(listed(row), `plant:${row.key}`)));
      return group;
    }));
    // Keep the reader's choice if it still exists after a filter change.
    pick.value = before;
    const [kind, ...name] = before.split(":");
    if (kind === "plant" && rows.has(name.join(":"))) {
      const row = rows.get(name.join(":"));
      mark(row.key);
      card(row.name, [`${row.operator}, ${row.state}`, ...tools.describe(row)]);
    } else if (kind === "state" && states.has(name.join(":"))) {
      const inside = states.get(name.join(":"));
      card(name.join(":"), [`${inside.length} ${inside.length === 1 ? "plant" : "plants"}`, ...tools.describe(tools.total(inside))]);
    } else {
      pick.value = "";
      chosen.hidden = true;
    }
  }
  return { show, map };
}
