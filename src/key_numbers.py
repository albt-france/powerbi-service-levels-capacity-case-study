"""Key numbers shared by the PDF, the dashboard and the README (one source: data/output, written by the SQL)."""
from __future__ import annotations

import pandas as pd

from common import OUT, save_json


def rd(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / f"{name}.csv")


def compute() -> dict:
    R = rd("reference_values").set_index(["kpi_id", "scope"]).value
    b = rd("sla_bridge").set_index("step")
    ty = rd("kpi_type_year")
    cq = rd("capacity_quarter")
    lq = rd("loc_language_quarter")
    bl = rd("backlog_hub")
    dc = rd("december_check").assign(week=lambda d: pd.to_datetime(d.week))
    lm = rd("london_months").assign(month=lambda d: pd.to_datetime(d.month))
    am = rd("ams_dates")
    di = rd("data_issues")
    lk = rd("leakage_check")
    tests = rd("tests")
    ck = rd("checks")
    allt = ty[ty.request_type == "All types"].set_index("year").sla_met_pct
    per = ty[ty.request_type != "All types"].pivot_table(index="request_type", columns="year", values="sla_met_pct")
    bcn = cq[(cq.hub == "BCN") & (cq.team == "Localisation") & (cq.quarter == "2025-Q4")].utilisation.iat[0]
    others = cq[~((cq.hub == "BCN") & (cq.team == "Localisation"))].utilisation.max()
    bq = lq[(lq.hub == "BCN")].groupby("quarter").on_time_pct.mean()
    oq = lq[(lq.hub != "BCN")].groupby("quarter").on_time_pct.mean()
    hol = dc.week.isin(pd.to_datetime(["2025-12-22", "2025-12-29"]))
    nov = (dc.week >= "2025-11-03") & (dc.week <= "2025-12-08")
    easter_xmas = lm.month.isin(pd.to_datetime(["2025-04-01", "2025-12-01", "2026-04-01"]))
    k = {
        "sla": R[("SLA_MET_PCT", "Total")], "sla_cal": R[("SLA_MET_CAL_PCT", "Total")], "sla_legacy": b.sla_met_pct[0],
        "sla_target": R[("SLA_TARGET_PCT", "Total")], "sla_gap": R[("SLA_GAP_PTS", "Total")],
        "sla25": allt[2025], "sla26": allt[2026], "types_down": int((per[2026] < per[2025]).sum()), "n_types": len(per),
        "max_type_drop": float((per[2025] - per[2026]).max()), "min_type_drop": float((per[2025] - per[2026]).min()),
        "util": R[("UTILISATION_PCT", "Total")], "bcn_q4": bcn, "util_max_other": others,
        "bcn_on_time_q4": bq["2025-Q4"], "other_on_time_q4": oq["2025-Q4"],
        "requests": int(R[("REQ_CREATED", "Total")]), "delivered": int(R[("REQ_DELIVERED", "Total")]),
        "loc_jobs": int(ck[ck.Source == "Localisation platform"].Rows.sum()), "loc_delivered": int(R[("LOC_JOBS_DELIVERED", "Total")]),
        "loc_on_time": R[("LOC_ON_TIME_PCT", "Total")], "words": R[("WORDS_LOCALISED", "Total")],
        "dupes": int(R[("DUPLICATES_REMOVED", "Total")]), "rows_removed": int(R[("ROWS_REMOVED", "Total")]),
        "unmapped": int(R[("UNMAPPED_LABELS", "Total")]), "rows_read": int(ck.Rows.sum()),
        "issues": len(di), "tests_passed": int(tests.passed.sum()), "tests": len(tests),
        "wip": int(R[("WIP", "Total")]), "wip_over60": int(bl.age_over_60.sum()), "backlog_median": R[("BACKLOG_AGE_MEDIAN_WD", "Total")],
        "cycle_median": R[("CYCLE_MEDIAN_WD", "Total")], "cycle_p85": R[("CYCLE_P85_WD", "Total")], "rework": R[("REWORK_PCT", "Total")],
        "tput_4w": R[("THROUGHPUT_4W_AVG", "Nov 2026")],
        "dec_delivered": dc[hol].delivered.mean(), "nov_delivered": dc[nov].delivered.mean(),
        "dec_created": dc[hol].created.mean(), "nov_created": dc[nov].created.mean(), "dec_util": dc[hol].utilisation_production.max(),
        "lon_gap_hol": lm[easter_xmas].gap.mean(), "lon_gap_other": lm[~easter_xmas].gap.mean(),
        "ams_unreadable": int(am.unreadable_in_legacy.sum()), "ams_swapped": int(am.day_month_swapped_in_legacy.sum()),
        "legacy_negative": int(b.negative_cycle_rows[0]), "legacy_rows": int(b.delivered[0]),
        "cancel": int(di.set_index("id").rows_affected["DQ03"]),
        "leak_rows": int(lk[lk.late_flag != "(empty)"].rows.sum()), "leak_open": int(lk[lk.state == "Open"].rows.sum()),
        "simple_share": float(ty[(ty.year == 2026) & ty.request_type.isin(["Social post", "Product copy"])].delivered.sum() / ty[(ty.year == 2026) & (ty.request_type == "All types")].delivered.sum()),
        "simple_share_25": float(ty[(ty.year == 2025) & ty.request_type.isin(["Social post", "Product copy"])].delivered.sum() / ty[(ty.year == 2025) & (ty.request_type == "All types")].delivered.sum()),
        "available": R[("AVAILABLE_HOURS", "Total")], "workload": R[("WORKLOAD_HOURS", "Total")],
    }
    save_json("key_numbers.json", {a: (float(v) if not isinstance(v, int) else v) for a, v in k.items()})
    return k


if __name__ == "__main__":
    print(compute())
