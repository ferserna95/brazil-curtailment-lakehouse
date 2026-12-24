"""Turn the IBGE state boundaries into small SVG paths for the dashboard. Run it only if they change.

python scripts/build_map.py
"""

import json
import math
import urllib.request
from pathlib import Path

IBGE = "https://servicodados.ibge.gov.br/api"
SHAPES = f"{IBGE}/v3/malhas/paises/BR?intrarregiao=UF&formato=application/vnd.geo%2Bjson&qualidade=minima"
COUNTRY = f"{IBGE}/v3/malhas/paises/BR?formato=application/vnd.geo%2Bjson&qualidade=minima"
STATES = f"{IBGE}/v1/localidades/estados"
OUT = Path(__file__).parents[1] / "site" / "brazil.json"
SIZE = 1000
MAINLAND_EAST = -34.7  # leaves out the ocean islands, which would shrink the rest


def read(url: str):
    with urllib.request.urlopen(url, timeout=60) as answer:
        return json.load(answer)


def center(ring: list) -> tuple[float, float, float]:
    """Area and centroid of a closed ring."""
    area = x = y = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:], strict=False):
        cross = x0 * y1 - x1 * y0
        area += cross / 2
        x += (x0 + x1) * cross / 6
        y += (y0 + y1) * cross / 6
    return abs(area), x / area, y / area


def build(shapes: dict, states: list[dict]) -> dict:
    names = {str(state["id"]): (state["sigla"], state["nome"]) for state in states}
    squeeze = math.cos(math.radians(14))  # Brazil's middle latitude
    rings = {}
    for feature in shapes["features"]:
        shape = feature["geometry"]
        polygons = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
        kept = [p[0] for p in polygons if min(x for x, _ in p[0]) < MAINLAND_EAST]
        rings[feature["properties"]["codarea"]] = [[(x * squeeze, -y) for x, y in ring] for ring in kept]

    points = [point for group in rings.values() for ring in group for point in ring]
    left, top = min(x for x, _ in points), min(y for _, y in points)
    scale = SIZE / max(max(x for x, _ in points) - left, max(y for _, y in points) - top)

    result = []
    for code, group in rings.items():
        paths, biggest = [], (0.0, 0.0, 0.0)
        for ring in group:
            scaled = [((x - left) * scale, (y - top) * scale) for x, y in ring]
            biggest = max(biggest, center(scaled))
            rounded = [f"{x:.0f},{y:.0f}" for x, y in scaled]
            line = [p for i, p in enumerate(rounded) if i == 0 or p != rounded[i - 1]]
            if len(line) > 3:
                paths.append(f"M{'L'.join(line)}Z")
        abbreviation, name = names[code]
        _, x, y = biggest
        result.append(
            {"id": abbreviation, "name": name, "x": round(x), "y": round(y), "path": "".join(paths)}
        )
    width = round((max(x for x, _ in points) - left) * scale)
    height = round((max(y for _, y in points) - top) * scale)
    return {
        "source": "IBGE",
        "width": width,
        "height": height,
        "states": sorted(result, key=lambda s: s["id"]),
    }


if __name__ == "__main__":
    body = json.dumps(build(read(SHAPES), read(STATES)), ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(body, encoding="utf-8")
    print(f"{OUT.name}: {len(body.encode())} bytes")
