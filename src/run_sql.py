"""Independent recalculation of every KPI in SQL (DuckDB), from the SAME raw files Power BI reads.

Excel files are loaded cell by cell (every cell as text, merged cells empty, real Excel dates as ISO text) into
raw_cells, and the mapping / capacity sheets as text tables; CSV files are read by sql/01_load.sql. All cleaning is
in SQL (sql/03_clean_combine.sql), with the same rules as Power Query. Outputs go to data/output/.
Run: python src/run_sql.py
"""
from __future__ import annotations

import datetime as dt
import sys

import duckdb
import pandas as pd
from openpyxl import load_workbook

from common import HUBS, OUT, ROOT, SNAPSHOT, SOURCES

sys.stdout.reconfigure(encoding="utf-8")
SQL = ROOT / "sql"
EXPORTS = ["reference_values", "tests", "checks", "profile", "sla_bridge", "kpi_monthly", "kpi_type_year", "capacity_weekly",
           "capacity_quarter", "loc_language_quarter", "loc_language", "backlog_hub", "london_months", "december_check",
           "data_issues", "leakage_check", "hub_year", "ams_dates", "intake_monthly"]


def cell_text(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def load_excel(con: duckdb.DuckDBPyConnection) -> None:
    cells = []
    for h in HUBS:
        ws = load_workbook(SOURCES / "trackers" / f"{h}_tracker.xlsx", read_only=True)["Tracker"]
        for r, row in enumerate(ws.iter_rows(values_only=True), 1):
            for c, v in enumerate(row, 1):
                cells.append((h, r, c, cell_text(v)))
    con.register("_cells", pd.DataFrame(cells, columns=["hub", "row_num", "col_num", "value"]))
    con.execute("CREATE OR REPLACE TABLE raw_cells AS SELECT * FROM _cells")

    def sheet(path, name) -> pd.DataFrame:
        ws = load_workbook(path, read_only=True)[name]
        rows = [[cell_text(v) for v in r] for r in ws.iter_rows(values_only=True)]
        return pd.DataFrame(rows[1:], columns=rows[0])

    m = SOURCES / "reference" / "mappings.xlsx"
    for s in ["column_map", "tracker_layout", "status_map", "language_alias", "languages", "hubs"]:
        con.register("_t", sheet(m, s))
        con.execute(f"CREATE OR REPLACE TABLE map_{s} AS SELECT * FROM _t")
    c = SOURCES / "capacity" / "capacity_plan.xlsx"
    for s, t in [("FTE", "cap_fte_wide"), ("Leave days", "cap_leave_wide"), ("SLA targets", "cap_sla"), ("Standards", "cap_standards")]:
        con.register("_t", sheet(c, s))
        con.execute(f"CREATE OR REPLACE TABLE {t} AS SELECT * FROM _t")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    load_excel(con)
    for f in sorted(SQL.glob("*.sql")):
        con.execute(f.read_text(encoding="utf-8").replace("{SRC}", SOURCES.as_posix() + "/").replace("{REPORT_DATE}", SNAPSHOT))
    for t in EXPORTS:
        con.execute(f"SELECT * FROM {t}").df().to_csv(OUT / f"{t}.csv", index=False)
    # copy for the Power BI Checks page (independent SQL values the report compares itself with)
    con.execute("SELECT * FROM reference_values").df().to_csv(SOURCES / "reference" / "expected_values.csv", index=False, float_format="%.10f")
    tests = con.execute("SELECT * FROM tests").df()
    ok = int(tests.passed.sum())
    print(f"SQL: {len(con.execute('SELECT * FROM fact_request').df()):,} requests, "
          f"{con.execute('SELECT count(*) FROM fact_loc_job').fetchone()[0]:,} loc jobs; tests {ok}/{len(tests)} passed")
    for r in tests[~tests.passed].itertuples():
        print("  FAIL", r.test, r.detail)
    sys.exit(0 if ok == len(tests) else 1)


if __name__ == "__main__":
    main()
