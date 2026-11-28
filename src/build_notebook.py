"""Build and execute notebooks/content_ops_case_study.ipynb (short outputs). Run: python src/build_notebook.py"""
from __future__ import annotations

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

from common import ROOT

C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))  # noqa: E731
code = lambda s: C.append(nbf.v4.new_code_cell(s))  # noqa: E731

md("""# One version of the truth for content operations
Case study: a maintainable Power BI model built from messy Excel, SharePoint and platform exports.
**Data: SIMULATED** (a fictional global retailer's in-house content operations team, seed 42) · **PUBLIC DATA**: public holidays (Nager.Date), language codes (Unicode CLDR).
This notebook reads the SQL outputs (`python run_all.py`) and re-checks a few numbers with pandas, straight from the raw files.""")
code("""import sys, pandas as pd, matplotlib.pyplot as plt
sys.path.insert(0, '../src')
from common import OUT, SOURCES
pd.set_option('display.width', 140); pd.set_option('display.max_colwidth', 60)
rd = lambda n: pd.read_csv(OUT / f'{n}.csv')
R = rd('reference_values').set_index(['kpi_id', 'scope']).value""")
md("## 1. Profiling the sources (before any rule)")
code("""p = rd('profile')
p[p.check.isin(['rows below the header', 'rows', 'distinct target_lang labels'])][['source', 'check', 'rows']]""")
code("""p[(p.check == 'date pattern')].pivot_table(index='source', columns='value', values='rows', aggfunc='sum').fillna(0).astype(int)""")
md("## 2. What happened to every row")
code("""rd('checks').pivot_table(index='Source', columns='RowCheck', values='Rows', aggfunc='sum').fillna(0).astype(int)""")
md("## 3. Data issues found")
code("""rd('data_issues')[['id', 'source', 'issue', 'rows_affected']]""")
md("## 4. KPIs (whole period, agreed definitions)")
code("""ids = ['REQ_DELIVERED', 'SLA_MET_PCT', 'SLA_TARGET_PCT', 'SLA_GAP_PTS', 'CYCLE_MEDIAN_WD', 'CYCLE_P85_WD', 'WIP', 'UTILISATION_PCT', 'LOC_ON_TIME_PCT']
pd.Series({k: round(R[(k, 'Total')], 4) for k in ids})""")
md("""## 5. The 8 simulated events
### E1-E4: from the old report to the agreed SLA (one fix at a time)""")
code("""rd('sla_bridge')""")
code("""a = rd('ams_dates'); a[['unreadable_in_legacy', 'day_month_swapped_in_legacy']].sum()""")
code("""lm = rd('london_months'); lm['month'] = pd.to_datetime(lm.month)
lm.assign(easter_xmas=lm.month.dt.month.isin([4, 12])).groupby('easter_xmas').gap.mean().round(3)""")
md("### E5: Simpson's paradox")
code("""t = rd('kpi_type_year').pivot_table(index='request_type', columns='year', values='sla_met_pct').round(3)
t['change_pts'] = ((t[2026] - t[2025]) * 100).round(1); t""")
md("### E6: leakage excluded (NYC `late_flag`)")
code("""rd('leakage_check')""")
md("""The flag equals the outcome for every delivered request and is empty for every open one: it is written after delivery.
A model using it would look perfect and predict nothing. The column is not loaded (it is not in `column_map`).""")
md("### E7: the real bottleneck")
code("""q = rd('capacity_quarter')
q[q.team == 'Localisation'].pivot_table(index='hub', columns='quarter', values='utilisation').round(2)""")
code("""lq = rd('loc_language_quarter')
lq[lq.quarter.isin(['2025-Q3', '2025-Q4', '2026-Q1'])].assign(bcn=lambda d: d.hub == 'BCN').groupby(['bcn', 'quarter']).on_time_pct.mean().unstack().round(3)""")
md("### E8: a false signal, not reported as a problem")
code("""d = rd('december_check'); d['week'] = pd.to_datetime(d.week)
fig, ax = plt.subplots(figsize=(8, 2.6))
ax.bar(d.week - pd.Timedelta(days=1), d.created, width=2, color='#A3A19A', label='logged')
ax.bar(d.week + pd.Timedelta(days=1), d.delivered, width=2, color='#2A78D6', label='delivered')
ax.legend(frameon=False); ax.set_title('Requests per week: delivery falls with intake (holidays + launch freeze)'); plt.show()
d[['week', 'delivered', 'created', 'utilisation_production']].round(2).iloc[4:10]""")
md("## 6. Independent pandas re-checks from the raw files")
code("""import re
sp = pd.read_csv(SOURCES / 'sharepoint' / 'requests_list_export.csv', dtype=str)
key = lambda s: re.sub(r'\\s+', ' ', str(s)).strip().lower()
from openpyxl import load_workbook
titles = set()
for hub, title_col, skip in [('AMS', 'Title', 0), ('LON', 'Title', 1), ('BCN', 'Título', 0), ('NYC', 'Title', 1)]:
    rows = list(load_workbook(SOURCES / 'trackers' / f'{hub}_tracker.xlsx', read_only=True)['Tracker'].iter_rows(values_only=True))
    hdr = rows[skip]; i = hdr.index(title_col)
    titles |= {key(r[i]) for r in rows[skip + 1:] if r[i]}
dupes = sp[~sp.Title.str.upper().str.startswith('TEST')].Title.map(key).isin(titles).sum()
print('duplicates (pandas):', dupes, '| SQL:', int(R[('DUPLICATES_REMOVED', 'Total')]))""")
code("""pj = pd.read_csv(SOURCES / 'platform' / 'localisation_jobs_export.csv', dtype=str)
done = pj[pj.status.isin(['Completed', 'Delivered'])]
on_time = (done.completed_at.str[:10] <= done.due_at.str[:10]).mean()
print(f'loc on time (pandas): {on_time:.6f} | SQL: {R[("LOC_ON_TIME_PCT", "Total")]:.6f}')""")
md("## 7. Tests")
code("""tt = rd('tests'); print(f"{tt.passed.sum()}/{len(tt)} passed"); tt[['test', 'passed']]""")
md("""## Limits
Fictional company and simulated data; the 8 events were planted, then found by rules. Standard hours are assumptions, not timesheets.
Causes of delays are not in the data. DAX values are confirmed by opening `powerbi/ContentOps.pbip` in Power BI Desktop (`tests/dax_validation.dax`).""")

nb = nbf.v4.new_notebook(cells=C, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}})
path = ROOT / "notebooks" / "content_ops_case_study.ipynb"
path.parent.mkdir(exist_ok=True)
ExecutePreprocessor(timeout=300, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(path.parent)}})
nbf.write(nb, path)
print(f"written {path.relative_to(ROOT)} ({len(C)} cells, executed)")
