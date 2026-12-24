import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).parents[2]
spec = importlib.util.spec_from_file_location("build_map", ROOT / "scripts" / "build_map.py")
build_map = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_map)


def square(left, top, size):
    right, bottom = left + size, top - size
    return [[[left, top], [right, top], [right, bottom], [left, bottom], [left, top]]]


def test_shapes_fill_the_size_and_leave_out_ocean_islands():
    shapes = {
        "features": [
            {
                "properties": {"codarea": "1"},
                "geometry": {"type": "MultiPolygon", "coordinates": [square(-50, 0, 10), square(-30, 0, 1)]},
            }
        ]
    }
    drawn = build_map.build(shapes, [{"id": 1, "sigla": "AA", "nome": "Aa"}])
    state = drawn["states"][0]
    assert (drawn["width"], drawn["height"]) == (970, 1000)
    assert state["path"].count("M") == 1
    assert (state["x"], state["y"]) == (485, 500)


def test_the_map_has_every_state_of_the_model():
    drawn = json.loads((ROOT / "site" / "brazil.json").read_text(encoding="utf-8"))["states"]
    with open(ROOT / "dbt" / "seeds" / "brazilian_states.csv", encoding="utf-8") as file:
        model = {row["state_name"] for row in csv.DictReader(file)}
    assert {state["name"] for state in drawn} == model
