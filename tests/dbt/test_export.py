import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("export", Path(__file__).parents[2] / "dbt" / "export.py")
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)


def tables(**changed):
    same = {name: [{"curtailed_gwh": 5.0}] for name in export.SAME_TOTAL}
    return same | {"revisions": [{"previous_gwh": 1.0}]} | changed


def test_matching_totals_pass():
    export.check(tables())


def test_lost_energy_stops_the_export():
    with pytest.raises(ValueError, match="totals differ"):
        export.check(tables(states=[{"curtailed_gwh": 4.0}]))


def test_an_empty_table_stops_the_export():
    with pytest.raises(ValueError, match="empty tables"):
        export.check(tables(revisions=[]))
