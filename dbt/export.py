"""Write the small JSON file that the API serves. Runs after `dbt build`.

Local:  python export.py --duckdb local.duckdb --out ../site/data/summary.json
AWS:    python export.py --athena
"""

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path

MEASURES = "sum(f.curtailed_mwh) / 1000.0 as curtailed_gwh, sum(f.generation_mwh) / 1000.0 as generation_gwh"

QUERIES = {
    "months": f"""
        select d.year, d.month, f.source, {MEASURES}
        from {{schema}}.fact_curtailment_daily f
        join {{schema}}.dim_date d on d.date_key = f.date_key
        group by 1, 2, 3 order by 1, 2, 3""",
    "states": f"""
        select d.year, f.source, l.state_name as state, {MEASURES}
        from {{schema}}.fact_curtailment_daily f
        join {{schema}}.dim_date d on d.date_key = f.date_key
        join {{schema}}.dim_location l on l.location_key = f.location_key
        group by 1, 2, 3 order by 1, 2, 3""",
    "operators": f"""
        select d.year, f.source, p.operator_name as operator, {MEASURES}
        from {{schema}}.fact_curtailment_daily f
        join {{schema}}.dim_date d on d.date_key = f.date_key
        join {{schema}}.dim_plant p on p.plant_key = f.plant_key
        group by 1, 2, 3 order by 1, 2, 3""",
    "plants": f"""
        select d.year, f.source, p.plant_id, latest.plant_name as plant, latest.operator_name as operator,
            max(l.state_name) as state, {MEASURES}
        from {{schema}}.fact_curtailment_daily f
        join {{schema}}.dim_date d on d.date_key = f.date_key
        join {{schema}}.dim_location l on l.location_key = f.location_key
        join {{schema}}.dim_plant p on p.plant_key = f.plant_key
        join {{schema}}.dim_plant latest
            on latest.plant_id = p.plant_id and latest.source = p.source and latest.is_current
        group by 1, 2, 3, 4, 5 order by 1, 2, 3""",
    "hours": f"""
        select d.year, f.source, t.hour, {MEASURES}
        from {{schema}}.fact_curtailment_halfhour f
        join {{schema}}.dim_date d on d.date_key = f.date_key
        join {{schema}}.dim_time t on t.time_key = f.time_key
        group by 1, 2, 3 order by 1, 2, 3""",
    "reasons": """
        select d.year, f.source, r.reason_name as reason, sum(f.curtailed_mwh) / 1000.0 as curtailed_gwh
        from {schema}.fact_curtailment_halfhour f
        join {schema}.dim_date d on d.date_key = f.date_key
        join {schema}.dim_restriction_reason r on r.reason_key = f.reason_key
        where f.curtailed_mwh > 0
        group by 1, 2, 3 order by 1, 2, 3""",
    "revisions": """
        select year(f.reference_month) as year, month(f.reference_month) as month, f.source,
            sum(f.previous_curtailed_mwh) / 1000.0 as previous_gwh,
            sum(f.current_curtailed_mwh) / 1000.0 as current_gwh
        from {schema}.fact_data_revision f
        group by 1, 2, 3 order by 1, 2, 3""",
}
DATA_THROUGH = "select max(date_key) as data_through from {schema}.fact_curtailment_daily"

# Every one of these splits the same total.
SAME_TOTAL = ("months", "states", "operators", "plants", "hours", "reasons")


def rows(cursor, sql: str) -> list[dict]:
    cursor.execute(sql)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def check(tables: dict[str, list[dict]]) -> None:
    """Refuse to publish if a table is empty or a join lost or repeated energy."""
    empty = [name for name, table in tables.items() if not table]
    if empty:
        raise ValueError(f"empty tables: {empty}")
    totals = {name: sum(row["curtailed_gwh"] for row in tables[name]) for name in SAME_TOTAL}
    if max(totals.values()) - min(totals.values()) > 0.01:
        raise ValueError(f"totals differ: {totals}")


def summarize(cursor, schema: str, now: datetime) -> dict:
    tables = {name: rows(cursor, sql.format(schema=schema)) for name, sql in QUERIES.items()}
    check(tables)
    for table in tables.values():
        for row in table:
            row.update({k: round(float(v), 3) for k, v in row.items() if k.endswith("_gwh")})
    day = str(rows(cursor, DATA_THROUGH.format(schema=schema))[0]["data_through"])
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "data_through": f"{day[:4]}-{day[4:6]}-{day[6:]}",
        "source": "ONS open data, CC BY",
        "tables": tables,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--duckdb")
    target.add_argument("--athena", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    now = datetime.now(UTC)

    if args.duckdb:
        import duckdb

        cursor = duckdb.connect(args.duckdb, read_only=True).cursor()
        body = json.dumps(summarize(cursor, "gold", now), ensure_ascii=False, separators=(",", ":"))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(body, encoding="utf-8")
    else:
        import boto3
        from pyathena import connect

        cursor = connect(work_group="br-curtailment", region_name="us-east-1").cursor()
        body = json.dumps(
            summarize(cursor, "br_curtailment_gold", now), ensure_ascii=False, separators=(",", ":")
        )
        boto3.client("s3").put_object(
            Bucket=os.environ["LAKE_BUCKET"],
            Key="api/summary.json",
            Body=body.encode(),
            ContentType="application/json",
        )
    print(f"{len(body.encode())} bytes")


if __name__ == "__main__":
    main()
