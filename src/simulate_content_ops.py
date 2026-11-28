"""SIMULATED data for a fictional global retailer's in-house content operations team (seed 42).

4 hubs (AMS, LON, BCN, NYC), 5 teams, 120 people (P001-P120, never shown alone), about 25,000 requests and
120,000 localisation jobs, January 2025 to 27 November 2026. Writes 7 deliberately inconsistent source files:
  data/sources/trackers/{AMS,LON,BCN,NYC}_tracker.xlsx   same information, different layouts
  data/sources/sharepoint/requests_list_export.csv       SharePoint list export (intake form)
  data/sources/platform/localisation_jobs_export.csv     translation platform export
  data/sources/capacity/capacity_plan.xlsx               FTE and leave per team and week (wide), SLA targets, standards
plus the business-owned mapping workbook data/sources/reference/mappings.xlsx and data/_hidden_truth.csv (never pushed).
Assumptions: docs/assumptions.md. Run: python src/simulate_content_ops.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font

from common import DATA, END, HUBS, REF, SNAPSHOT, SOURCES, START

rng = np.random.default_rng(42)
SNAP = pd.Timestamp(SNAPSHOT)
D0 = pd.Timestamp(START)
DATES = pd.date_range(START, END)
HUB_NAME = {"AMS": "Amsterdam", "LON": "London", "BCN": "Barcelona", "NYC": "New York"}
HUB_SHARE = {"AMS": .29, "LON": .26, "BCN": .23, "NYC": .22}
HEADCOUNT = {"AMS": {"Design": 10, "Copy": 6, "Video": 6, "Localisation": 8, "QA": 5},
             "LON": {"Design": 9, "Copy": 6, "Video": 5, "Localisation": 6, "QA": 5},
             "BCN": {"Design": 7, "Copy": 5, "Video": 5, "Localisation": 6, "QA": 5},
             "NYC": {"Design": 6, "Copy": 5, "Video": 5, "Localisation": 5, "QA": 5}}
# type, team, SLA working days, on-time target, raw hours, mix 2025, mix 2026, P(on time) 2025, P(localised), words, revisions mean
TYPES = pd.DataFrame([
    ("Social post", "Design", 2, .92, 3.0, .22, .35, .97, .50, (20, 60), .4),
    ("Banner set", "Design", 3, .90, 6.0, .22, .19, .89, .75, (20, 80), .8),
    ("Campaign kit", "Design", 10, .85, 26.0, .12, .07, .62, .95, (800, 3000), 1.6),
    ("Product copy", "Copy", 2, .92, 2.0, .16, .23, .97, .70, (120, 400), .5),
    ("Email", "Copy", 4, .90, 5.0, .14, .09, .86, .80, (250, 700), .9),
    ("Video edit", "Video", 8, .85, 16.0, .14, .07, .64, .50, (300, 1000), 1.4),
], columns=["type", "team", "sla", "target", "raw_hours", "mix25", "mix26", "p25", "p_loc", "words", "rev"])
SIMPSON_DROP = 0.03            # every type is 3 pts less on time in 2026 (event 5)
LANGS = {"AMS": ["nl-NL", "de-DE", "sv-SE", "pl-PL"], "LON": ["fr-FR", "ja-JP"],
         "BCN": ["es-ES", "ca-ES", "it-IT", "pt-PT", "pt-BR"], "NYC": ["en-US", "es-MX", "fr-CA"]}
P_LANG = {"AMS": .615, "LON": .92, "BCN": .37, "NYC": .51}
LANG_HUB = {l: h for h, ls in LANGS.items() for l in ls}
NAMES = {"nl": "Dutch", "de": "German", "sv": "Swedish", "pl": "Polish", "fr": "French", "ja": "Japanese", "es": "Spanish",
         "ca": "Catalan", "it": "Italian", "pt": "Portuguese", "en": "English"}
UNIQUE_LANG = {"nl", "de", "sv", "pl", "ja", "ca", "it"}       # a bare name is unambiguous only for these
TARGET_UTIL = 0.80


# ------------------------------------------------------------------ calendars (PUBLIC DATA holidays)
def calendars() -> dict:
    hol = pd.read_csv(REF / "public_holidays.csv", parse_dates=["Date"])
    cal = {}
    for h in HUBS:
        hs = set(hol[hol.Hub == h].Date)
        wd = np.array([d.weekday() < 5 and d not in hs for d in DATES])
        cal[h] = {"wd": wd, "idx": np.cumsum(wd), "workdates": DATES[wd]}
    return cal


CAL = calendars()


def idx(hub: str, d: pd.Series) -> np.ndarray:
    return CAL[hub]["idx"][(pd.to_datetime(d) - D0).dt.days.to_numpy()]


def add_wd(hub: str, start: pd.Series, n: np.ndarray) -> pd.Series:
    """date of working day number idx(start) + n (n >= 0); NaT if past the calendar."""
    k = idx(hub, start) + n - 1
    wds = CAL[hub]["workdates"]
    out = np.where(k < len(wds), k, 0)
    res = pd.Series(wds[out], index=start.index)
    res[k >= len(wds)] = pd.NaT
    return res


def season(d: pd.Timestamp) -> float:
    m = {1: .85, 2: .95, 3: 1.15, 4: 1.0, 5: 1.0, 6: .95, 7: .85, 8: 1.1, 9: 1.05, 10: 1.2, 11: 1.25, 12: .8}[d.month]
    if (d.month == 12 and d.day >= 19) or (d.month == 1 and d.day <= 2):
        m *= .3                 # holidays + launch freeze (event 8, a false signal)
    return m * (1.35 if d.year == 2026 else 1.0)    # 2026: many more small requests


# ------------------------------------------------------------------ requests
def requests() -> pd.DataFrame:
    target_total, rows = 25_000, []
    for h in HUBS:
        days = CAL[h]["workdates"][CAL[h]["workdates"] <= SNAP]
        w = np.array([season(d) for d in days])
        n = rng.poisson(w / w.sum() * target_total * HUB_SHARE[h])
        rows.append(pd.DataFrame({"hub": h, "created": np.repeat(days, n)}))
    r = pd.concat(rows, ignore_index=True).sort_values(["created", "hub"]).reset_index(drop=True)
    y26 = (r.created.dt.year == 2026).to_numpy()
    t = np.where(y26, rng.choice(len(TYPES), len(r), p=TYPES.mix26 / TYPES.mix26.sum()),
                 rng.choice(len(TYPES), len(r), p=TYPES.mix25 / TYPES.mix25.sum()))
    T = TYPES.iloc[t].reset_index(drop=True)
    r["type"], r["team"], r["sla"] = T.type, T.team, T.sla
    r["brand"] = "Brand " + pd.Series(rng.choice(list("ABCDEFGH"), len(r)))
    r["req_id"] = [f"REQ-{i:06d}" for i in range(1, len(r) + 1)]
    r["title"] = r.brand + " - " + r.type + " - " + pd.Series(rng.permutation(len(r)) + 10001).astype(str)
    p_on = T.p25.to_numpy() - np.where(y26, SIMPSON_DROP, 0)
    on = rng.random(len(r)) < p_on
    sla = r.sla.to_numpy()
    lo = np.where(sla <= 2, 0, np.maximum(1, sla // 2))
    elapsed = np.where(on, rng.integers(lo, sla + 1), sla + rng.geometric(.4, len(r)))
    cancelled = rng.random(len(r)) < .06
    elapsed = np.where(cancelled, rng.integers(0, sla + 1), elapsed)
    stuck = (rng.random(len(r)) < .012) & (r.created < "2026-09-01").to_numpy()
    r["due"] = pd.concat([add_wd(h, g.created, g.sla.to_numpy()) for h, g in r.groupby("hub")]).sort_index()
    r["closed"] = pd.concat([add_wd(h, g.created, elapsed[g.index]) for h, g in r.groupby("hub")]).sort_index()
    r.loc[stuck | (r.closed > SNAP).to_numpy(), "closed"] = pd.NaT
    open_ = r.closed.isna().to_numpy()
    r["state"] = np.select([open_ & stuck, open_ & (rng.random(len(r)) < .25), open_, cancelled], ["On hold", "Not started", "In progress", "Cancelled"], "Delivered")
    r["revisions"] = rng.poisson(T.rev.to_numpy())
    r["elapsed_wd"] = np.where(open_, np.nan, elapsed)
    sys_ = rng.choice(["tracker", "sharepoint", "both"], len(r), p=[.74, .18, .08])
    r["system"] = sys_
    # owners: an id inside the hub-team (never shown or aggregated per person)
    pid, owners = 1, {}
    for h in HUBS:
        for tm, n in HEADCOUNT[h].items():
            owners[(h, tm)] = [f"P{pid + i:03d}" for i in range(n)]
            pid += n
    r["owner"] = [owners[(h, tm)][rng.integers(len(owners[(h, tm)]))] for h, tm in zip(r.hub, r.team)]
    r.attrs["owners"] = owners
    return r


# ------------------------------------------------------------------ localisation jobs
def loc_jobs(r: pd.DataFrame) -> pd.DataFrame:
    T = TYPES.set_index("type")
    done = r[(r.state == "Delivered")].copy()
    done = done[rng.random(len(done)) < T.loc[done.type, "p_loc"].to_numpy()]
    surge = ((done.closed >= "2025-10-01") & (done.closed <= "2025-12-12")).to_numpy()
    parts = []
    for lang, hub in LANG_HUB.items():
        p = np.where(surge & (hub == "BCN"), P_LANG[hub] * 1.6, P_LANG[hub])
        sel = done[rng.random(len(done)) < p]
        parts.append(pd.DataFrame({"req_id": sel.req_id, "title": sel.title, "type": sel.type, "lang": lang, "hub": hub,
                                   "created": sel.closed.values}))
    j = pd.concat(parts, ignore_index=True).sort_values(["created", "req_id", "lang"]).reset_index(drop=True)
    lo = T.loc[j.type, "words"].map(lambda x: x[0]).to_numpy()
    hi = T.loc[j.type, "words"].map(lambda x: x[1]).to_numpy()
    j["words"] = (lo + rng.random(len(j)) * (hi - lo)).round().astype(int)
    j["due"] = pd.concat([add_wd(h, g.created, np.full(len(g), 5)) for h, g in j.groupby("hub")]).sort_index()
    return j


def capacity_and_delays(r: pd.DataFrame, j: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Plan (leave, then FTE sized on demand), calibrated standards, then localisation delays driven by weekly utilisation.
    Standards are calibrated on 2025; FTE per hub x team x year is what a planner would have booked for a
    TARGET_UTIL load, within 55-100 % of headcount. Barcelona Localisation is sized on its demand before the Q4 2025 surge."""
    weeks = pd.date_range("2024-12-30", "2026-12-28", freq="7D")
    plan = []
    for h in HUBS:
        wd = pd.Series(CAL[h]["wd"].astype(int), index=DATES)
        wk_wd = wd.groupby(DATES - pd.to_timedelta(DATES.weekday, unit="D")).sum().reindex(weeks, fill_value=0)
        for tm, n in HEADCOUNT[h].items():
            for w in weeks:
                summer = w.month in (7, 8)
                xmas = (w.month == 12 and w.day >= 20)
                leave = rng.poisson(n * (.9 if summer else 1.0 if xmas else .25))
                plan.append((h, tm, w, n, min(leave, int(n * wk_wd[w] * .9)), wk_wd[w]))
    plan = pd.DataFrame(plan, columns=["hub", "team", "week", "n", "leave", "wdays"])
    plan["year"] = np.where(plan.week < "2025-01-01", 2025, plan.week.dt.year)
    live = plan[plan.week <= SNAP]
    T = TYPES.set_index("type")
    deliv = r[r.state == "Delivered"].copy()
    deliv["week"] = deliv.closed - pd.to_timedelta(deliv.closed.dt.weekday, unit="D")
    deliv["year"] = deliv.closed.dt.year
    # 1. standards, calibrated on 2025 with a nominal 93 % FTE
    nominal = live.team.map({"Copy": .6, "QA": .5}).fillna(.93)   # Copy and QA staff are part-time on this work
    nom = live.assign(av=(live.n * nominal * live.wdays - live.leave) * 7.5)[live.year == 2025]
    std = {}
    for tm in ["Design", "Copy", "Video"]:
        sub = deliv[(deliv.team == tm) & (deliv.year == 2025)]
        f = TARGET_UTIL * nom[nom.team == tm].av.sum() / sub.type.map(T.raw_hours).sum()
        for t in TYPES[TYPES.team == tm].itertuples():
            std[t.type] = round(t.raw_hours * f * 4) / 4
    qa = round(TARGET_UTIL * nom[nom.team == "QA"].av.sum() / (deliv.year == 2025).sum() * 20) / 20
    base = 0.25
    j["week"] = j.created - pd.to_timedelta(j.created.dt.weekday, unit="D")
    j["year"] = j.created.dt.year
    j25 = j[(j.year == 2025) & (j.created < "2025-10-01")]
    av_loc = nom[(nom.team == "Localisation") & (nom.week < "2025-10-01")].av.sum()
    rate = round(j25.words.sum() / (TARGET_UTIL * av_loc - base * len(j25)) / 10) * 10
    j["hours"] = base + j.words / rate
    # 2. demand hours per hub x team x year (week of delivery), then FTE
    deliv["hours"] = deliv.type.map(std)
    dem = [deliv.groupby(["hub", "team", "year"]).hours.sum(),
           deliv.groupby(["hub", "year"]).size().mul(qa).rename("hours").reset_index().assign(team="QA").set_index(["hub", "team", "year"]).hours]
    jn = j[~((j.hub == "BCN") & (j.created >= "2025-10-01") & (j.created < "2026-01-01"))]
    loc_dem = jn.groupby(["hub", "year"]).hours.sum()
    share = {h: (live[(live.hub == h) & (live.team == "Localisation") & (live.year == 2025)].wdays.sum()
                 / live[(live.hub == h) & (live.team == "Localisation") & (live.year == 2025) & (live.week < "2025-10-01")].wdays.sum()) for h in HUBS}
    loc_dem = pd.Series({(h, "Localisation", y): v * (share[h] if (h == "BCN" and y == 2025) else 1) for (h, y), v in loc_dem.items()})
    demand = pd.concat(dem + [loc_dem])
    g = live.groupby(["hub", "team", "year"]).agg(W=("wdays", "sum"), L=("leave", "sum"), n=("n", "first"))
    g["fte"] = ((demand.reindex(g.index).fillna(0) / (TARGET_UTIL * 7.5) + g.L) / g.W).clip(lower=.55 * g.n, upper=g.n).round(1)
    plan = plan.merge(g.fte.reset_index(), on=["hub", "team", "year"], how="left")
    plan["fte"] = plan.fte.fillna(plan.groupby(["hub", "team"]).fte.transform("last"))
    plan["avail"] = (plan.fte * plan.wdays - plan.leave) * 7.5
    plan = plan.drop(columns=["n", "year"])
    # 3. weekly utilisation of each hub's localisation team (approx. on job creation week) -> delays
    u = j.groupby(["hub", "week"]).hours.sum() / plan[plan.team == "Localisation"].set_index(["hub", "week"]).avail
    util = u.replace([np.inf, -np.inf], np.nan).reindex(pd.MultiIndex.from_frame(j[["hub", "week"]])).fillna(.8).clip(0, 2).to_numpy()
    over = np.clip(util - 1.0, 0, None)
    p_late = np.clip(.06 + over * 3.0, .06, .85)
    late = rng.random(len(j)) < p_late
    tat = np.where(late, 5 + rng.geometric(.45, len(j)) + np.round(over * 12).astype(int), rng.integers(1, 6, len(j)))
    j["done"] = pd.concat([add_wd(h, gg.created, tat[gg.index]) for h, gg in j.groupby("hub")]).sort_index()
    j["turnaround_wd"] = tat
    j.loc[j.done > SNAP, "done"] = pd.NaT
    canc = rng.random(len(j)) < .02
    j["state"] = np.where(canc, "Cancelled", np.where(j.done.isna(), np.where(rng.random(len(j)) < .5, "In translation", "In review"), "Delivered"))
    j.loc[canc, "done"] = pd.NaT
    j = j.drop(columns=["week", "year"])
    std_tbl = {"std_hours": std, "qa_hours": qa, "loc_base": base, "loc_rate": rate}
    return plan, j, std_tbl


# ------------------------------------------------------------------ writers
def _wb() -> Workbook:
    wb = Workbook()
    p = wb.properties
    p.creator, p.lastModifiedBy, p.title, p.subject, p.description, p.keywords = "", "", "", "", "", ""
    return wb


def _save(wb: Workbook, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def fmt_dmy(d, sep="-"):
    return None if pd.isna(d) else d.strftime(f"%d{sep}%m{sep}%Y")


def fmt_mdy(d):
    return None if pd.isna(d) else d.strftime("%m/%d/%Y")


STATUS_WORDS = {
    "AMS": {"Delivered": ["Done", "Delivered", "done", "Completed"], "Cancelled": ["Closed - cancelled"], "In progress": ["In progress"],
            "On hold": ["On hold"], "Not started": ["Not started"]},
    "LON": {"Delivered": ["Completed", "Complete", "Delivered"], "Cancelled": ["Closed - cancelled"], "In progress": ["WIP"],
            "On hold": ["Parked"], "Not started": ["To do"]},
    "BCN": {"Delivered": ["Entregado", "Entregado", "Done"], "Cancelled": ["Cancelado"], "In progress": ["En curso"],
            "On hold": ["En espera"], "Not started": ["Pendiente"]},
    "NYC": {"Delivered": ["Shipped", "Done", "Shipped "], "Cancelled": ["Killed"], "In progress": ["WIP"], "On hold": ["Blocked"],
            "Not started": ["Backlog"]},
}


def status_word(hub: str, s: pd.Series) -> list[str]:
    return [STATUS_WORDS[hub][x][rng.integers(len(STATUS_WORDS[hub][x]))] for x in s]


def write_trackers(r: pd.DataFrame) -> None:
    out = SOURCES / "trackers"
    tr = r[r.system != "sharepoint"]
    for h in HUBS:
        g = tr[tr.hub == h].copy().reset_index(drop=True)
        g["sid"] = range(1, len(g) + 1)
        g["status"] = status_word(h, g.state)
        wb = _wb()
        ws = wb.active
        ws.title = "Tracker"
        if h == "AMS":     # dd-mm-yyyy until June 2025, then mm/dd/yyyy (event 1); month section rows
            ws.append(["Request ID", "Title", "Type", "Brand", "Date logged", "Due", "Delivered on", "Status", "Revisions", "Owner"])
            f = lambda d: None if pd.isna(d) else (fmt_dmy(d) if d < pd.Timestamp("2025-07-01") else fmt_mdy(d))  # noqa: E731
            month = None
            for x in g.itertuples():
                if x.created.strftime("%Y-%m") != month:
                    month = x.created.strftime("%Y-%m")
                    ws.append([x.created.strftime("%B %Y").upper()])
                ws.append([f"AMS-{x.sid:05d}", x.title, x.type, x.brand, f(x.created), f(x.due), f(x.closed), x.status,
                           int(x.revisions), x.owner])
        elif h == "LON":   # two header rows with merged groups, real Excel dates, a TOTAL row
            ws.append(["Request", None, None, None, "Dates", None, None, "Work", None, None])
            ws.merge_cells("A1:D1"); ws.merge_cells("E1:G1"); ws.merge_cells("H1:J1")  # noqa: E702
            ws.append(["Ref", "Brand", "Work type", "Title", "Received", "Deadline", "Completed", "State", "Rounds", "Assignee"])
            for x in g.itertuples():
                ws.append([f"LON/{x.created:%y}/{x.sid:05d}", x.brand, x.type, x.title, x.created.date(), x.due.date(),
                           None if pd.isna(x.closed) else x.closed.date(), x.status, int(x.revisions), x.owner])
                for c in (5, 6, 7):
                    ws.cell(ws.max_row, c).number_format = "dd/mm/yyyy"
            ws.append(["TOTAL", None, None, None, None, None, None, f"{len(g)} items", int(g.revisions.sum()), None])
        elif h == "BCN":   # Spanish headers, dd/mm/yyyy text, numbers as text, brand merged by block
            ws.append(["ID solicitud", "Marca", "Tipo", "Título", "Fecha entrada", "Fecha límite", "Fecha entrega", "Estado",
                       "Revisiones", "Responsable"])
            g = g.sort_values(["brand", "created"]).reset_index(drop=True)
            g["block"] = g.brand + g.created.dt.strftime("%Y-%m")
            start = 2
            for i, x in enumerate(g.itertuples()):
                rev = "n/a" if rng.random() < .01 else (f" {x.revisions}" if rng.random() < .3 else str(x.revisions))
                ws.append([f"BCN_{x.sid:05d}", x.brand, x.type, x.title, fmt_dmy(x.created, "/"), fmt_dmy(x.due, "/"),
                           fmt_dmy(x.closed, "/"), x.status, rev, x.owner])
                last = i == len(g) - 1 or g.block.iat[i + 1] != x.block
                if last:
                    if ws.max_row > start:
                        ws.merge_cells(start_row=start, start_column=2, end_row=ws.max_row, end_column=2)
                    start = ws.max_row + 1
        else:              # NYC: title row merged, US text dates, late_flag computed AFTER delivery (event 6)
            ws.append([f"NYC Content Tracker - export {SNAPSHOT}"] + [None] * 10)
            ws.merge_cells("A1:K1")
            ws.append(["Ticket #", "Created", "Request Type", "Title", "Brand", "Due Date", "Shipped", "Status", "Revision Count",
                       "Owner", "late_flag"])
            for x in g.itertuples():
                rtype = x.type.title() if rng.random() < .3 else (x.type.lower() if rng.random() < .2 else x.type)
                late = None if pd.isna(x.closed) or x.state != "Delivered" else ("Y" if x.closed > x.due else "N")
                ws.append([f"#{10000 + x.sid}", fmt_mdy(x.created), rtype, x.title, x.brand, fmt_mdy(x.due), fmt_mdy(x.closed),
                           x.status, int(x.revisions), x.owner, late])
        ws["A1"].font = Font(bold=True)
        _save(wb, out / f"{h}_tracker.xlsx")


def write_sharepoint(r: pd.DataFrame) -> pd.DataFrame:
    sp = r[r.system != "tracker"].copy()
    both = sp.system == "both"
    # duplicates: the same request typed again in the form, title case/spacing differs (event 2)
    var = rng.random(len(sp))
    sp.loc[both & (var < .3), "title"] = sp.loc[both & (var < .3), "title"].str.lower()
    sp.loc[both & (var > .7), "title"] = sp.loc[both & (var > .7), "title"].str.replace(" - ", "  -  ", n=1) + " "
    st = {"Delivered": "Completed", "Cancelled": "Cancelled", "In progress": "In progress", "On hold": "On hold", "Not started": "Submitted"}
    utc_start = {"AMS": 7, "LON": 8, "BCN": 7, "NYC": 13}
    secs = rng.integers(0, 8 * 3600, len(sp))
    created = sp.created + pd.to_timedelta(sp.hub.map(utc_start), unit="h") + pd.to_timedelta(secs, unit="s")
    test = pd.DataFrame({"title": "TEST - please ignore", "type": rng.choice(TYPES.type, 20), "hub": rng.choice(HUBS, 20),
                         "brand": "Brand A", "state": "Not started", "closed": pd.NaT, "revisions": 0,
                         "due": pd.Timestamp("2025-02-03")}, index=range(20))
    tcreated = pd.Series(pd.date_range("2025-01-20 10:00", periods=20, freq="31D"))
    df = pd.DataFrame({
        "Title": list(sp.title) + list(test.title),
        "Request type": list(sp.type) + list(test.type),
        "Hub": [HUB_NAME[h] for h in list(sp.hub) + list(test.hub)],
        "Brand": list(sp.brand) + list(test.brand),
        "Priority": rng.choice(["Normal", "High", "Low", "Urgent"], len(sp) + 20, p=[.6, .25, .1, .05]),
        "Desired date": [d.strftime("%Y-%m-%d") for d in list(sp.due + pd.to_timedelta(rng.integers(0, 4, len(sp)), unit="D")) + list(test.due)],
        "Status": [st[s] for s in list(sp.state) + list(test.state)],
        "Completed": ["" if pd.isna(d) else d.strftime("%Y-%m-%d") for d in list(sp.closed) + list(test.closed)],
        "Revision rounds": list(sp.revisions) + list(test.revisions),
        "Created": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in list(created) + list(tcreated)],
    })
    df["Modified"] = df.Created
    df["Author"] = [f"U{x:04d}" for x in rng.integers(1, 400, len(df))]
    df = df.sort_values("Created").reset_index(drop=True)
    df.insert(0, "ID", range(1, len(df) + 1))
    (SOURCES / "sharepoint").mkdir(parents=True, exist_ok=True)
    df.to_csv(SOURCES / "sharepoint" / "requests_list_export.csv", index=False, encoding="utf-8")
    return df


def label(code: str) -> str:
    lang, reg = code.split("-")
    opts = [code, f"{lang}_{reg}", f"{reg}-{lang}", f"{NAMES[lang]} ({reg})", code.lower()]
    if lang in UNIQUE_LANG:
        opts.append(NAMES[lang])
    return opts[rng.integers(len(opts))]


def write_platform(j: pd.DataFrame) -> None:
    lab = [label(c) for c in j.lang]
    typo = rng.random(len(j)) < .0004
    lab = [("Portugese (BR)" if c.startswith("pt") else "Fench (FR)" if c.startswith("fr") else "Deutsh") if t else l
           for l, c, t in zip(lab, j.lang, typo)]
    words = [f"{w:,}" if w >= 1000 and rng.random() < .4 else str(w) for w in j.words]
    ts = lambda d, h: "" if pd.isna(d) else (d + pd.Timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S")  # noqa: E731
    done_word = np.where(j.done >= "2026-03-01", "Delivered", "Completed")      # platform upgrade renamed the status
    status = np.where(j.state == "Delivered", done_word, j.state)
    df = pd.DataFrame({"job_id": [f"JOB-{i:07d}" for i in range(1, len(j) + 1)], "project": j.title, "source_lang": "en-GB",
                       "target_lang": lab, "word_count": words,
                       "created_at": [ts(d, 9 + (i % 7)) for i, d in enumerate(j.created)],
                       "due_at": [ts(d, 17) for d in j.due], "completed_at": [ts(d, 11 + (i % 5)) for i, d in enumerate(j.done)],
                       "status": status})
    (SOURCES / "platform").mkdir(parents=True, exist_ok=True)
    df.to_csv(SOURCES / "platform" / "localisation_jobs_export.csv", index=False, encoding="utf-8")


def write_capacity(plan: pd.DataFrame, std: dict) -> None:
    wb = _wb()
    for i, (sheet, col) in enumerate([("FTE", "fte"), ("Leave days", "leave")]):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = sheet
        wide = plan.pivot_table(index=["hub", "team"], columns="week", values=col, aggfunc="first")
        ws.append(["Hub", "Team"] + [w.strftime("%Y-%m-%d") for w in wide.columns])
        for (h, tm), row in wide.iterrows():
            ws.append([h, tm] + [float(v) if col == "fte" else int(v) for v in row])
    ws = wb.create_sheet("SLA targets")
    ws.append(["Request type", "Team", "SLA (working days)", "On-time target", "Standard hours"])
    for t in TYPES.itertuples():
        ws.append([t.type, t.team, int(t.sla), float(t.target), float(std["std_hours"][t.type])])
    ws = wb.create_sheet("Standards")
    ws.append(["Parameter", "Value", "Meaning"])
    for row in [("HoursPerFteDay", 7.5, "Contracted hours per FTE per working day"),
                ("QaHoursPerRequest", std["qa_hours"], "QA review hours per delivered request"),
                ("LocBaseHours", std["loc_base"], "Fixed in-house review hours per localisation job"),
                ("LocWordsPerHour", std["loc_rate"], "Words reviewed per hour"),
                ("LocSlaWorkingDays", 5, "Localisation job SLA (set by the platform as the due date)"),
                ("LocOnTimeTarget", 0.90, "Target share of localisation jobs on time")]:
        ws.append(list(row))
    _save(wb, SOURCES / "capacity" / "capacity_plan.xlsx")


def write_mappings() -> None:
    """Business-owned mapping workbook: the only file a non-technical owner edits when a source changes."""
    wb = _wb()
    ws = wb.active
    ws.title = "column_map"
    ws.append(["Hub", "SourceColumn", "StandardColumn"])
    cmap = {
        "AMS": ["Request ID", "Title", "Type", "Brand", "Date logged", "Due", "Delivered on", "Status", "Revisions"],
        "LON": ["Ref", "Title", "Work type", "Brand", "Received", "Deadline", "Completed", "State", "Rounds"],
        "BCN": ["ID solicitud", "Título", "Tipo", "Marca", "Fecha entrada", "Fecha límite", "Fecha entrega", "Estado", "Revisiones"],
        "NYC": ["Ticket #", "Title", "Request Type", "Brand", "Created", "Due Date", "Shipped", "Status", "Revision Count"],
    }
    std = ["SourceId", "Title", "RequestType", "Brand", "CreatedDate", "DueDate", "DeliveredDate", "StatusRaw", "Revisions"]
    for h, cols in cmap.items():
        for s, t in zip(cols, std):
            ws.append([h, s, t])
    ws = wb.create_sheet("tracker_layout")
    ws.append(["Hub", "HeaderRowsToSkip", "DashDateFormat", "SlashDateFormat", "Notes"])
    ws.append(["AMS", 0, "dd-MM-yyyy", "MM/dd/yyyy", "Switched from dd-mm-yyyy to mm/dd/yyyy in July 2025; month title rows"])
    ws.append(["LON", 1, None, None, "Two header rows (merged groups); real Excel dates; TOTAL row at the bottom"])
    ws.append(["BCN", 0, None, "dd/MM/yyyy", "Spanish headers; brand cells merged by block; revisions typed as text"])
    ws.append(["NYC", 1, None, "MM/dd/yyyy", "Title row; US dates; late_flag column is filled after delivery (not used)"])
    ws = wb.create_sheet("status_map")
    ws.append(["StatusKey", "Status"])
    words = {w.strip().upper(): s for hub in STATUS_WORDS.values() for s, ws_ in hub.items() for w in ws_}
    words.update({"COMPLETED": "Delivered", "CANCELLED": "Cancelled", "IN PROGRESS": "In progress", "ON HOLD": "On hold",
                  "SUBMITTED": "Not started", "DELIVERED": "Delivered", "IN TRANSLATION": "In progress", "IN REVIEW": "In progress"})
    for k, v in sorted(words.items()):
        ws.append([k, v])
    ws = wb.create_sheet("language_alias")
    ws.append(["Alias", "LocaleCode"])
    al = {}
    for code in LANG_HUB:
        lang, reg = code.split("-")
        for a in [code, f"{reg}-{lang}", f"{NAMES[lang]} ({reg})"] + ([NAMES[lang]] if lang in UNIQUE_LANG else []):
            al[a.upper()] = code
    for k, v in sorted(al.items()):
        ws.append([k, v])
    ws = wb.create_sheet("languages")
    ws.append(["LocaleCode", "HandlingHub"])
    for code, hub in LANG_HUB.items():
        ws.append([code, hub])
    ws = wb.create_sheet("hubs")
    ws.append(["HubCode", "HubName", "Country", "HolidayRegion", "Sort"])
    for i, (h, reg) in enumerate([("AMS", "NL (national)"), ("LON", "GB-ENG"), ("BCN", "ES-CT"), ("NYC", "US-NY")]):
        ws.append([h, HUB_NAME[h], {"AMS": "Netherlands", "LON": "United Kingdom", "BCN": "Spain", "NYC": "United States"}[h], reg, i + 1])
    _save(wb, REF / "mappings.xlsx")


def hidden_truth(r, j, plan, std, sp) -> None:
    deliv = r[r.state == "Delivered"]
    rows = [
        ("E1", "AMS tracker switches from dd-mm-yyyy to mm/dd/yyyy in July 2025", "rows_after_switch",
         int(((r.hub == "AMS") & (r.system != "sharepoint") & (r.created >= "2025-07-01")).sum())),
        ("E2", "8% of requests are in the SharePoint list AND a tracker (different ids)", "duplicate_requests", int((r.system == "both").sum())),
        ("E3", "Cancelled requests carry a close date (legacy counts them as delivered)", "cancelled", int((r.state == "Cancelled").sum())),
        ("E4", "Legacy SLA in calendar days; working days with holidays is the rule", "sla_rule", 0),
        ("E5", "Simpson: total on-time up in 2026, every type down", "drop_pts_per_type", SIMPSON_DROP * 100),
        ("E6", "NYC late_flag is computed after delivery (leakage)", "nyc_rows_with_flag", 0),
        ("E7", "BCN Localisation > 115% of capacity in Q4 2025", "surge_factor", 1.6),
        ("E8", "Late-December throughput drop = holidays + launch freeze (false signal)", "freeze_factor", 0.3),
    ]
    pd.DataFrame(rows, columns=["event", "description", "metric", "value"]).to_csv(DATA / "_hidden_truth.csv", index=False)
    print(f"requests {len(r):,} (delivered {len(deliv):,}, both-systems {int((r.system == 'both').sum()):,}); "
          f"loc jobs {len(j):,}; SharePoint rows {len(sp):,}; std {std}")


def main() -> None:
    r = requests()
    j = loc_jobs(r)
    plan, j, std = capacity_and_delays(r, j)
    write_trackers(r)
    sp = write_sharepoint(r)
    write_platform(j)
    write_capacity(plan, std)
    write_mappings()
    hidden_truth(r, j, plan, std, sp)


if __name__ == "__main__":
    main()
