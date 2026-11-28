"""Static charts for the PDF (matplotlib -> inline SVG). Every number comes from data/output (SQL)."""
from __future__ import annotations

import re

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import OUT, SOURCES
from pdf_kit import setup_matplotlib, svg

BLUE, GREY, RED, ORANGE, GREEN, INK, MUTED, LINE = "#2A78D6", "#A3A19A", "#D03B3B", "#EB6834", "#1BAF7A", "#0B0B0B", "#52514E", "#E1E0D9"
setup_matplotlib()


def rd(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / f"{name}.csv")


def _fig(w=5.2, h=2.6):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.grid(axis="y", color=LINE, lw=.6)
    ax.set_axisbelow(True)
    return fig, ax


def rows_by_source() -> str:
    c = rd("checks")
    c["kind"] = np.where(c.RowCheck == "OK", "Kept", np.where(c.RowCheck.str.startswith("Kept"), "Kept, flagged", "Removed"))
    p = c.pivot_table(index="Source", columns="kind", values="Rows", aggfunc="sum").fillna(0)
    p = p.reindex(["AMS tracker", "LON tracker", "BCN tracker", "NYC tracker", "SharePoint list"])
    fig, ax = plt.subplots(figsize=(5.2, 2.5))
    left = np.zeros(len(p))
    for k, col in [("Kept", BLUE), ("Removed", RED)]:
        ax.barh(p.index, p[k], left=left, color=col, label=k, height=.6)
        left += p[k].to_numpy()
    for i, (kept, rem) in enumerate(zip(p.Kept, p.Removed)):
        ax.text(kept + rem + 80, i, f"{rem:,.0f} removed" if rem else "", va="center", fontsize=7.5, color=MUTED)
    ax.invert_yaxis()
    ax.set_xlabel("rows")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(.5, 1.15), ncol=2, fontsize=7.5)
    ax.set_xlim(0, p.sum(axis=1).max() * 1.32)
    return svg(fig)


def ams_dates() -> str:
    a = rd("ams_dates")
    a["month"] = pd.to_datetime(a.month)
    fig, ax = _fig(5.2, 2.5)
    x = np.arange(len(a))
    ax.bar(x, a.read_correctly_in_legacy, color=BLUE, label="read correctly")
    ax.bar(x, a.day_month_swapped_in_legacy, bottom=a.read_correctly_in_legacy, color=ORANGE, label="day and month swapped")
    ax.bar(x, a.unreadable_in_legacy, bottom=a.read_correctly_in_legacy + a.day_month_swapped_in_legacy, color=RED, label="unreadable, dropped")
    ax.set_xticks(x[::3], a.month.dt.strftime("%b %y")[::3])
    ax.axvline(5.5, color=INK, lw=.8, ls="--")
    ax.text(5.7, ax.get_ylim()[1] * .92, "July 2025: format\nswitches to mm/dd", fontsize=7, color=INK, va="top")
    ax.set_ylabel("Amsterdam requests")
    ax.legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(.5, 1.2), ncol=3)
    return svg(fig)


def label_forms() -> str:
    raw = pd.read_csv(SOURCES / "platform" / "localisation_jobs_export.csv", usecols=["target_lang"]).target_lang
    def form(s: str) -> str:
        if re.fullmatch(r"[a-z]{2}-[A-Z]{2}", s): return "fr-FR (CLDR)"       # noqa: E701
        if re.fullmatch(r"[a-z]{2}_[A-Z]{2}", s): return "fr_FR"              # noqa: E701
        if re.fullmatch(r"[A-Z]{2}-[a-z]{2}", s): return "FR-fr"              # noqa: E701
        if re.fullmatch(r"[a-z]{2}-[a-z]{2}", s): return "fr-fr"              # noqa: E701
        if re.fullmatch(r"[A-Za-z]+ \([A-Z]{2}\)", s): return "French (FR)"   # noqa: E701
        if re.fullmatch(r"[A-Za-z]+", s): return "French"                     # noqa: E701
        return "other"
    f = raw.map(form).value_counts()
    alias = pd.read_excel(SOURCES / "reference" / "mappings.xlsx", sheet_name="language_alias")
    unk = (~raw.str.upper().str.replace("_", "-").isin(alias.Alias)).sum()
    f = f.rename({"French (FR)": "French (FR)", "French": "French"})
    fig, ax = plt.subplots(figsize=(5.2, 2.4))
    ax.barh(f.index, f.values, color=[BLUE if i == "fr-FR (CLDR)" else GREY for i in f.index], height=.6)
    for i, v in enumerate(f.values):
        ax.text(v + 300, i, f"{v:,.0f}", va="center", fontsize=7.5, color=MUTED)
    ax.invert_yaxis()
    ax.set_xlim(0, f.max() * 1.2)
    ax.set_xlabel(f"jobs · {unk} labels with a typo kept as 'und'")
    return svg(fig)


def sla_bridge() -> str:
    b = rd("sla_bridge")
    labels = ["Legacy\nreport", "Amsterdam\ndates fixed", "Duplicates\nremoved", "Cancellations\nexcluded", "Working days\n+ holidays"]
    fig, ax = _fig(5.2, 2.6)
    cols = [GREY, BLUE, BLUE, BLUE, GREEN]
    ax.bar(labels, b.sla_met_pct * 100, color=cols, width=.6)
    for i, v in enumerate(b.sla_met_pct * 100):
        ax.text(i, v + 1.5, f"{v:.1f} %", ha="center", fontsize=8, color=INK, weight="bold" if i in (0, 4) else "normal")
    ax.set_ylim(0, 100)
    ax.set_ylabel("SLA met (%)")
    ax.tick_params(axis="x", labelsize=7.2)
    return svg(fig)


def simpson() -> str:
    t = rd("kpi_type_year")
    order = ["Social post", "Product copy", "Banner set", "Email", "Video edit", "Campaign kit", "All types"]
    p = t.pivot_table(index="request_type", columns="year", values="sla_met_pct").reindex(order) * 100
    n = t.pivot_table(index="request_type", columns="year", values="delivered").reindex(order)
    fig, ax = _fig(5.2, 2.6)
    x = np.arange(len(order))
    ax.bar(x - .18, p[2025], .36, color=GREY, label="2025")
    ax.bar(x + .18, p[2026], .36, color=BLUE, label="2026 (to 27 Nov)")
    ax.set_xticks(x, [o.replace(" ", "\n") for o in order], fontsize=7.2)
    ax.set_ylim(50, 100)
    ax.set_ylabel("SLA met (%)")
    for i in range(len(order)):
        d = p[2026].iat[i] - p[2025].iat[i]
        ax.text(i, max(p[2025].iat[i], p[2026].iat[i]) + 1.5, f"{d:+.1f}", ha="center", fontsize=7, color=GREEN if d > 0 else RED)
    ax.legend(frameon=False, fontsize=7.5, loc="lower left")
    share = (n[2026] / n[2026].iloc[:-1].sum()).iloc[:2].sum()
    ax.text(5.6, 52, f"simple types: {share:.0%}\nof 2026 deliveries", fontsize=6.8, color=MUTED, ha="right")
    return svg(fig)


def bottleneck() -> str:
    q = rd("capacity_quarter")
    loc = q[q.team == "Localisation"].pivot_table(index="quarter", columns="hub", values="utilisation") * 100
    lq = rd("loc_language_quarter")
    bcn = lq[lq.hub == "BCN"].groupby("quarter").on_time_pct.mean() * 100
    fig, ax = _fig(5.2, 2.6)
    x = np.arange(len(loc))
    for h, c in [("AMS", GREY), ("LON", "#C9C7C0"), ("NYC", "#7E7C76"), ("BCN", RED)]:
        ax.plot(x, loc[h], color=c, lw=2.2 if h == "BCN" else 1.2, marker="o" if h == "BCN" else None, ms=3, label=f"{h} Localisation")
    ax.axhline(100, color=INK, lw=.7, ls=":")
    ax.axhline(115, color=RED, lw=.7, ls=":")
    ax.text(len(x) - .6, 116.5, "115 %", fontsize=7, color=RED, ha="right")
    ax.set_xticks(x, loc.index, fontsize=7)
    ax.set_ylabel("utilisation (%)")
    ax2 = ax.twinx()
    ax2.bar(x, bcn.reindex(loc.index), color=RED, alpha=.12, width=.6)
    ax2.set_ylim(0, 160)
    ax2.set_ylabel("BCN languages on time (%, bars)", fontsize=7, color=MUTED)
    ax2.spines["top"].set_visible(False)
    ax.set_zorder(ax2.get_zorder() + 1)
    ax.patch.set_visible(False)
    ax.legend(frameon=False, fontsize=6.8, loc="upper center", bbox_to_anchor=(.5, 1.17), ncol=4)
    ax.set_ylim(40, 150)
    return svg(fig)


def december() -> str:
    d = rd("december_check")
    d["week"] = pd.to_datetime(d.week)
    fig, ax = _fig(5.2, 2.6)
    x = np.arange(len(d))
    ax.bar(x - .2, d.created, .4, color=GREY, label="logged")
    ax.bar(x + .2, d.delivered, .4, color=BLUE, label="delivered")
    hol = d.week.isin(pd.to_datetime(["2025-12-22", "2025-12-29"])).to_numpy()
    for i in np.where(hol)[0]:
        ax.axvspan(i - .5, i + .5, color=ORANGE, alpha=.12)
    ax.set_xticks(x[::2], d.week.dt.strftime("%d %b")[::2], fontsize=7)
    ax.set_ylabel("requests per week")
    ax2 = ax.twinx()
    ax2.plot(x, d.utilisation_production * 100, color=INK, lw=1.2, marker="o", ms=2.5, label="production utilisation (%)")
    ax2.set_ylim(0, 160)
    ax2.spines["top"].set_visible(False)
    ax2.tick_params(labelsize=7)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, fontsize=6.8, loc="upper center", bbox_to_anchor=(.5, 1.17), ncol=3)
    ax.text(int(np.where(hol)[0][0]) - .4, ax.get_ylim()[1] * .55, "holidays +\nlaunch freeze", fontsize=7, color=ORANGE)
    return svg(fig)


def star() -> str:
    """Star schema: 3 facts, 6 dimensions, one-to-many single-direction relationships."""
    fig, ax = plt.subplots(figsize=(5.4, 3.0))
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.6, 6)
    ax.axis("off")
    facts = {"fact_request": (5, 3.6), "fact_loc_job": (7.6, 1.6), "fact_capacity": (2.4, 1.6)}
    dims = {"dim_date": (5, 1.1), "dim_hub": (5, 5.5), "dim_team": (1.1, 4.0), "dim_request_type": (2.4, 5.4),
            "dim_status": (8.4, 4.3), "dim_language": (8.9, 0.6)}
    rel = [("fact_request", d) for d in ["dim_date", "dim_hub", "dim_team", "dim_request_type", "dim_status"]] + \
          [("fact_loc_job", d) for d in ["dim_date", "dim_hub", "dim_language", "dim_status"]] + \
          [("fact_capacity", d) for d in ["dim_date", "dim_hub", "dim_team"]]
    for f, d in rel:
        (x1, y1), (x2, y2) = facts[f], dims[d]
        ax.plot([x1, x2], [y1, y2], color="#C9C7C0", lw=.9, zorder=1)
    for n, (x, y) in facts.items():
        ax.text(x, y, n, ha="center", va="center", fontsize=8, weight="bold", color="white",
                bbox=dict(boxstyle="round,pad=0.45", fc=BLUE, ec=BLUE), zorder=3)
    for n, (x, y) in dims.items():
        ax.text(x, y, n, ha="center", va="center", fontsize=7.5, color=INK, bbox=dict(boxstyle="round,pad=0.4", fc="white", ec=GREY), zorder=3)
    ax.text(0, -0.5, "all relationships 1 -> many, single direction · CreatedDate -> dim_date is inactive (USERELATIONSHIP)",
            fontsize=6.5, color=MUTED)
    return svg(fig)


def build_all() -> dict[str, str]:
    return {"rows": rows_by_source(), "ams": ams_dates(), "labels": label_forms(), "bridge": sla_bridge(),
            "simpson": simpson(), "bottleneck": bottleneck(), "december": december(), "star": star()}
