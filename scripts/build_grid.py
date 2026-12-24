"""Collect where every plant is and the main transmission lines, for the dashboard map.

All of it comes from ONS open data. Run it again when plants are missing from the map:
python scripts/build_grid.py
"""

import json
import re
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ONS = "https://ons-aws-prod-opendata.s3.amazonaws.com"
CAPACITY = "dataset/fator_capacidade_2_di/"
SITE = Path(__file__).parents[1] / "site"
MIN_KV = 230
TOLERANCE = 0.25  # degrees, about 28 km: the state shapes are simplified


def download(key: str, folder: Path) -> Path:
    path = folder / key.rsplit("/", 1)[1]
    urllib.request.urlretrieve(f"{ONS}/{key}", path)
    return path


def capacity_files(listing: str) -> list[str]:
    """One monthly file per quarter and the two newest. Old plant codes only appear in old files."""
    keys = sorted(re.findall(r"<Key>([^<]+_\d{4}_\d{2}\.parquet)</Key>", listing))
    return [key for key in keys if int(key[-10:-8]) % 3 == 0 or key in keys[-2:]]


def inside(lon: float, lat: float, rings: list) -> bool:
    found = False
    for ring in rings:
        for (x0, y0), (x1, y1) in zip(ring, ring[1:], strict=False):
            if (y0 > lat) != (y1 > lat) and lon < (x1 - x0) * (lat - y0) / (y1 - y0) + x0:
                found = not found
    return found


def near(lon: float, lat: float, rings: list) -> bool:
    steps = (0, -TOLERANCE, TOLERANCE)
    return any(inside(lon + dx, lat + dy, rings) for dx in steps for dy in steps)


def locate(candidates: list, rings: list) -> list | None:
    """First pair of coordinates that falls in the plant's own state. ONS has a few wrong ones."""
    for lon, lat in candidates:
        if lon is not None and lat is not None and near(lon, lat, rings):
            return [round(lon, 3), round(lat, 3)]
    return None


def outline(country: dict) -> list:
    """The country's border, to fade the rest of the map. Islands too small to see are left out."""
    rings = []
    for feature in country["features"]:
        shape = feature["geometry"]
        polygons = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
        for polygon in polygons:
            ring = [[round(x, 2), round(y, 2)] for x, y in polygon[0]]
            ring = [point for i, point in enumerate(ring) if i == 0 or point != ring[i - 1]]
            if len(ring) > 8:
                rings.append(ring)
    return rings


def main() -> None:
    import duckdb
    from build_map import COUNTRY, SHAPES, STATES, read

    codes = {str(state["id"]): state["sigla"] for state in read(STATES)}
    rings = {}
    for feature in read(SHAPES)["features"]:
        shape = feature["geometry"]
        polygons = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
        rings[codes[feature["properties"]["codarea"]]] = [polygon[0] for polygon in polygons]

    with urllib.request.urlopen(f"{ONS}/?list-type=2&prefix={CAPACITY}", timeout=60) as answer:
        keys = capacity_files(answer.read().decode())
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        with ThreadPoolExecutor(6) as pool:
            files = [str(path) for path in pool.map(lambda key: download(key, folder), keys)]
        lines = str(download("dataset/linha_transmissao/LINHA_TRANSMISSAO.parquet", folder))
        stations = str(download("dataset/subestacao/SUBESTACAO.parquet", folder))
        db = duckdb.connect()
        # The newest file wins.
        plants = db.execute(
            """
            select id_ons, id_estado,
                arg_max(try_cast(val_longitudesecoletora as double), din_instante),
                arg_max(try_cast(val_latitudesecoletora as double), din_instante),
                arg_max(try_cast(val_longitudepontoconexao as double), din_instante),
                arg_max(try_cast(val_latitudepontoconexao as double), din_instante)
            from read_parquet(?, union_by_name = true)
            group by 1, 2 order by 1, 2
            """,
            [files],
        ).fetchall()
        # Parallel circuits are drawn once.
        circuits = db.execute(
            """
            with places as (
                select trim(nom_subestacao) as name, id_estado as state,
                    avg(try_cast(val_longitude as double)) as lon,
                    avg(try_cast(val_latitude as double)) as lat
                from read_parquet(?) group by 1, 2
            )
            select distinct cast(val_niveltensao_kv as integer) as kv,
                round(a.lon, 3), round(a.lat, 3), round(b.lon, 3), round(b.lat, 3)
            from read_parquet(?) as line
            join places a on a.name = trim(nom_subestacao_de) and a.state = id_estado_terminalde
            join places b on b.name = trim(nom_subestacao_para) and b.state = id_estado_terminalpara
            where dat_desativacao is null and val_niveltensao_kv >= ?
                and a.lon is not null and b.lon is not null and (a.lon, a.lat) <> (b.lon, b.lat)
            order by all
            """,
            [stations, lines, MIN_KV],
        ).fetchall()
        db.close()

    located, lost = {}, []
    for plant, state, *numbers in plants:
        place = locate([numbers[:2], numbers[2:]], rings.get(state, []))
        if place:
            located[plant] = place
        else:
            lost.append(plant)
    grid = {
        "source": "ONS, IBGE",
        "plants": located,
        "lines": circuits,
        "country": outline(read(COUNTRY)),
    }
    body = json.dumps(grid, separators=(",", ":"))
    (SITE / "grid.json").write_text(body, encoding="utf-8")
    print(
        f"{len(located)} plants, {len(lost)} without a valid place, {len(circuits)} lines, {len(body)} bytes"
    )


if __name__ == "__main__":
    main()
