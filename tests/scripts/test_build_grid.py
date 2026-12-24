import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "build_grid", Path(__file__).parents[2] / "scripts" / "build_grid.py"
)
build_grid = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_grid)

STATE = [[(-40, -10), (-36, -10), (-36, -6), (-40, -6), (-40, -10)]]


def test_a_place_outside_the_state_gives_way_to_the_connection_point():
    assert build_grid.locate([(-42.5, -13.8), (-37.0, -7.0)], STATE) == [-37.0, -7.0]


def test_a_place_on_the_border_is_accepted():
    assert build_grid.locate([(-35.9, -7.0)], STATE) == [-35.9, -7.0]


def test_without_a_valid_place_the_plant_is_left_out():
    assert build_grid.locate([(None, None), (0.0, 0.0)], STATE) is None


def test_quarterly_files_plus_the_two_newest():
    months = ("2025_12", "2026_01", "2026_02", "2026_03", "2026_04", "2026_05")
    listing = "".join(f"<Key>x/F_{month}.parquet</Key>" for month in months)
    chosen = [key[-15:-8] for key in build_grid.capacity_files(listing)]
    assert chosen == ["2025_12", "2026_03", "2026_04", "2026_05"]
