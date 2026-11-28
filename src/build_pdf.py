"""Build site/report/content-ops-powerbi-case-study.pdf: 7 pages (0 to 6), same look as the earlier case studies
(1600 x 900, #F4F4F2 background, white cards, title = conclusion, SIMULATED / PUBLIC DATA tags), via Edge headless.
The build fails if a card overflows or if the page count is not 7. Run: python src/build_pdf.py
"""
from __future__ import annotations

import base64

import pandas as pd

import charts
from common import AI, COMPANY, OUT, SUBTITLE, TITLE
from key_numbers import compute
from pdf_kit import card, page, render, table, tile

K = compute()
CH = charts.build_all()
SIM, PUB, MIX = "SIMULATED", "PUBLIC DATA", "SIMULATED + PUBLIC DATA"
SRC = "Simulated sources (seed 42) · Nager.Date and Unicode CLDR (PUBLIC DATA, accessed 28 Nov 2026)"
_BR = pd.read_csv(OUT / "sla_bridge.csv").sla_met_pct
CANCEL_PTS = abs(_BR[2] - _BR[3]) * 100
pct = lambda v, d=1: f"{v * 100:.{d}f} %"  # noqa: E731


def fig(key: str, tag: str, title: str, cap: str = "") -> str:
    uri = "data:image/svg+xml;base64," + base64.b64encode(CH[key].encode("utf-8")).decode()
    c = f"<figcaption>{cap}</figcaption>" if cap else ""
    return card(f'<h2>{title}</h2><figure><img src="{uri}"/>{c}</figure>', "fig", tag)


pages = []
# ---------------------------------------------------------------- 0 overview
body = f"""<div class="grid4">
{tile("SLA MET, CORRECTED", pct(K["sla"]), f"working days with public holidays; the legacy report showed {pct(K['sla_legacy'])}; target {pct(K['sla_target'])}", SIM)}
{tile("CAPACITY UTILISATION", pct(K["util"], 0), f"Jan 2025 to Nov 2026; Barcelona Localisation hit {pct(K['bcn_q4'], 0)} in Q4 2025, the only team above 115 %", SIM)}
{tile("DATA ISSUES FIXED", str(K["issues"]), "logged, explained in plain English and fixed in Power Query or at the source", SIM)}
{tile("SOURCES COMBINED", "7", "4 Excel trackers, a SharePoint list, a platform export and a capacity plan, in one model", MIX)}
</div>
<div class="grid3">
{card('''<h2>Five questions</h2><ol class="qs">
<li>How do messy Excel, SharePoint and export files become one model?</li>
<li>Which KPI definitions does the business agree on, and why?</li>
<li>What are the real service levels and where is capacity short?</li>
<li>How does the model refresh and who sees what?</li>
<li>Can a non-technical owner keep it running after the handover?</li></ol>''')}
{card(f'''<h2>Recommendations</h2><ol class="reco">
<li><b>Adopt the working-day SLA</b> agreed in the workshop: {pct(K["sla"])} on time, {abs(K["sla_gap"]) * 100:.1f} pts under target, not the {pct(K["sla_legacy"])} the old report showed.</li>
<li><b>Add localisation capacity in Barcelona before Q4:</b> at {pct(K["bcn_q4"], 0)} load, only {pct(K["bcn_on_time_q4"], 0)} of its 5 languages' jobs were on time.</li>
<li><b>Read SLA by request type:</b> the 2026 rise in the total hides a fall in every type (more simple requests).</li>
<li><b>Fix at the source:</b> one intake route (form or tracker), one date format, a cancelled status that is not "closed".</li>
<li><b>Clean the backlog:</b> {K["wip_over60"]} of {K["wip"]} open requests are older than 60 working days.</li></ol>''')}
<div class="stack">{card(f'''<h2>Method in three steps</h2>
<p>1. Profile 7 simulated, deliberately inconsistent sources and clean them in Power Query (M) with a mapping workbook the business owns.</p>
<p>2. Agree KPI definitions in a workshop, build a star model and 34 DAX measures (PBIP: TMDL + PBIR).</p>
<p>3. Recalculate every KPI independently in SQL, compare on a Checks page, write the refresh runbook and the handover guide.</p>
<p class="note">The company is fictional ({COMPANY}); its data are simulated and labelled. The client of the assignment is not named and not guessed.</p>''')}
{card(f'''<h2>Also found</h2><ul class="kn"><li>{K["dupes"]:,} requests counted twice (form + tracker).</li>
<li>{K["ams_unreadable"]:,} Amsterdam rows dropped by the old report after a date-format switch.</li>
<li>A "late" flag filled after delivery: excluded, it would fake a perfect prediction.</li>
<li>The late-December dip is holidays and a launch freeze, not a performance drop.</li></ul>''', tag=SIM)}</div>
</div>"""
pages.append(page(0, f"Requests meet their SLA {pct(K['sla'], 0)} of the time, not {pct(K['sla_legacy'], 0)}: one maintainable Power BI model gives the content team a single version of the truth",
                  f"Case study for a Power BI Data Analyst assignment · {TITLE}: {SUBTITLE[0].lower() + SUBTITLE[1:]}", ["OVERVIEW"], body.replace('class="grid3"', 'class="grid3 p0"', 1), SRC))

# ---------------------------------------------------------------- 1 assignment and sources
missions = [["M1", "Bring Excel, SharePoint and exported files into one Power BI solution", "7 sources, 1 model, 5 report pages (p. 2, 4)"],
            ["M2", "Profile, clean, standardise and combine inconsistent sources in Power Query", "fnCleanTracker, mapping workbook (p. 2)"],
            ["M3", "Reliable, maintainable model; KPIs in DAX with targets and time intelligence", "star schema, 34 measures (p. 3)"],
            ["M4", "Define KPIs with the business; explain data quality simply", "workshop kit, plain-English notes (p. 3)"],
            ["M5", "Power BI Service: workspaces, refresh, access", "runbook, RLS by hub (p. 5)"],
            ["M6", "Document for non-technical owners", "handover guide (p. 5)"]]
src_rows = [["4 hub trackers (Excel)", "same fields, 4 layouts: 36 column names in English and Spanish, title and TOTAL rows, merged cells, text dates in 3 formats"],
            ["SharePoint list export (CSV)", "intake form; 8 % of requests also typed in a tracker with another id; test items"],
            ["Translation platform export (CSV)", f"{K['loc_jobs']:,} jobs; languages written 6 ways; status renamed in March 2026; numbers with separators"],
            ["Capacity plan (Excel)", "FTE and leave in wide weekly sheets; SLA targets and standard hours per request type"],
            ["Reference (PUBLIC DATA)", "public holidays by hub (Nager.Date); locale codes and names (Unicode CLDR)"]]
body = f"""<div class="grid-2-1">
{card("<h2>What the assignment asks, and where it is answered</h2>" + table(["", "Assignment", "In this study"], missions, cls="ai"))}
<div class="stack">{card('''<h2>The fictional team</h2><p>Four hubs (Amsterdam, London, Barcelona, New York), five teams (Design, Copy, Video,
Localisation, QA), 120 people known only by codes, never shown alone (smallest group: 5). Jan 2025 to 27 Nov 2026.</p>''', tag=SIM)}
{card('''<h2>What is real, what is simulated</h2><p><b>Real (PUBLIC DATA):</b> public holiday calendars per hub and region, CLDR language codes,
Power BI Service rules read on Microsoft Learn.</p><p><b>Simulated:</b> every request, job, plan and defect; 8 events planted (seed 42), then found by rules and tests.</p>''')}</div>
</div>
<div class="grid3 p6" style="grid-template-columns:1.75fr 1fr">
{card("<h2>The 7 sources and their defects</h2>" + table(["Source", "What is wrong with it"], src_rows), tag=MIX)}
{card(f'''<h2>Scale</h2><ul class="facts"><li>{K["rows_read"]:,} source rows read at each refresh.</li><li>{K["requests"]:,} requests after cleaning,
{K["delivered"]:,} delivered.</li><li>{K["loc_delivered"]:,} localisation jobs delivered, {K["words"] / 1e6:.1f} million words.</li>
<li>{K["rows_removed"]:,} rows removed with a stated reason, {K["unmapped"]} kept and flagged.</li></ul>''', tag=SIM)}
</div>"""
pages.append(page(1, "The assignment: seven files that describe the same work in different ways must become one model that teams trust",
                  "Missions M1 to M6 of the assignment, the fictional team and the sources", [SIM, PUB], body, SRC))

# ---------------------------------------------------------------- 2 clean and combine
code = """<pre style="font-size:11.5px;margin:4px 0;white-space:pre-wrap">Trackers = fnGetFiles("trackers")   // local folder or SharePoint
Cleaned  = each fnCleanTracker([Content], [Hub])
  1 skip title rows        (tracker_layout)
  2 rename columns         (column_map: 36 -> 9)
  3 fill merged brand cells down
  4 dates by separator     (dd-MM-yyyy | MM/dd/yyyy)
  5 RowCheck: OK or the reason it is removed</pre>"""
body = f"""<div class="grid3">
{fig("rows", SIM, "Every row is kept or removed with a reason", f"{K['dupes']:,} SharePoint duplicates, 20 test items, {K['rows_removed'] - K['dupes'] - 20} title and TOTAL rows.")}
{fig("ams", SIM, "Amsterdam switched date format in July 2025", f"The old day-first reading dropped {K['ams_unreadable']:,} rows and swapped day and month in {K['ams_swapped']:,}.")}
{fig("labels", SIM, "One language, six spellings", "All mapped to CLDR codes (fr-FR) through a language_alias sheet the business can edit.")}
</div>
<div class="grid3">
{card("<h2>One function for every tracker</h2>" + code + '<p class="small">A new hub is a new file plus rows in the mapping workbook: no change to the M code.</p>')}
{card(f'''<h2>Profiling first (sql/02_profile.sql)</h2><ul class="small"><li>Header names, date patterns and status spellings per file, before any rule.</li>
<li>20 status spellings in English and Spanish mapped to 5 statuses; "Closed - cancelled" is a cancellation, not a delivery.</li>
<li>Duplicates found on the normalised title: ids differ between systems, so an id join finds none.</li>
<li>The NYC "late_flag" column is filled after delivery ({K["leak_rows"]:,} rows, empty for all {K["leak_open"]} open ones): not loaded.</li></ul>''', tag=SIM)}
{card('''<h2>Built to be maintained</h2><ul class="small"><li>Parameters: SourceMode (Local or SharePoint), DataFolder, SharePointSiteUrl (example: contoso), ReportDate.</li>
<li>Staging queries are not loaded and sit in folders: Parameters, Functions, Reference, Staging, Model.</li>
<li>Step names in plain English, a comment on every query, owners and personal columns dropped.</li>
<li>The same rules are re-implemented in SQL (sql/03_clean_combine.sql) to prove the result.</li></ul>''')}
</div>"""
pages.append(page(2, f"Clean and combine in Power Query: {K['rows_read']:,} rows from 7 sources, every one kept or removed with a reason, the rules held in a workbook the business owns",
                  "Mission M2: profiling, column mapping, dates, statuses, languages and duplicates", [SIM], body, SRC))

# ---------------------------------------------------------------- 3 model
decisions = [["SLA clock", "working days of the hub, public holidays excluded", "calendar days"],
             ["Delivered", "status Delivered only", "anything with a close date"],
             ["Duplicates", "form + tracker = one request (tracker kept)", "counted twice"],
             ["Target", "on-time target per request type, weighted", "one 90 % for all"],
             ["Late flag", "computed by the model from dates", "NYC column filled after delivery"],
             ["Capacity", "standard hours / available hours, groups of 5+", "per person (rejected)"]]
dax = """<pre style="font-size:11px;margin:4px 0;white-space:pre-wrap">SLA Met % = DIVIDE ( [Requests Met SLA], [Requests Delivered] )
SLA Gap to Target = [SLA Met %] - [SLA Target %]
Cycle Time P85 (wd) = CALCULATE ( PERCENTILE.INC (
    fact_request[CycleWorkingDays], 0.85 ), fact_request[IsDelivered] = TRUE () )
Throughput 4-week avg = ... DATESINPERIOD ( dim_date[Date], LastDay, -28, DAY ) / 4
Requests Created = CALCULATE ( COUNTROWS ( fact_request ),
    USERELATIONSHIP ( fact_request[CreatedDate], dim_date[Date] ) )</pre>"""
body = f"""<div class="grid3 tall">
{fig("star", SIM, "Star schema: 3 facts, 6 dimensions")}
{card("<h2>KPI workshop: what was decided</h2>" + table(["Topic", "Agreed rule", "Before"], decisions)
      + '<p class="note">Kit: docs/kpi_workshop_kit.md (60-minute agenda, KPI card, decision log). Simulated workshop: the decisions are proposals by the author.</p>')}
{card("<h2>DAX: explicit, documented measures</h2>" + dax + '''<p class="small">Display folders, formats and a description on every measure;
implicit measures switched off; time intelligence on a marked date table.</p>''')}
</div>
<div class="grid3">
{card(f'''<h2>A Checks page inside the report</h2><p>Control totals per source (rows read, kept, removed and why) and, for 22 KPIs, the Power BI value next to an
independent SQL recalculation with a match flag. {K["tests_passed"]}/{K["tests"]} automated SQL tests pass, including the 8 planted events.</p>''', tag=SIM)}
{card('''<h2>Row-level security</h2><p>Four static roles, "Hub Lead AMS" to "Hub Lead NYC", filter dim_hub; the filter flows to requests, capacity and
localisation jobs. No personal data in the model: owners are dropped in Power Query.</p>''')}
{card('''<h2>Validation status</h2><p>The SQL reference values are computed and tested. The PBIP project is generated as text (TMDL + PBIR):
the DAX values are confirmed by opening it in Power BI Desktop and running tests/dax_validation.dax (step 1 of the handover).</p>''')}
</div>"""
pages.append(page(3, "A model the business can trust: definitions agreed in a workshop, a star schema, 34 documented DAX measures and a page that checks itself",
                  "Missions M3 and M4: model, KPI definitions, DAX, validation", [SIM], body, SRC + " · powerbi/ContentOps.SemanticModel"))

# ---------------------------------------------------------------- 4 service levels and capacity
body = f"""<div class="grid3 tall">
{fig("bridge", SIM, f"SLA met: {pct(K['sla_legacy'])} in the old report, {pct(K['sla'])} on the agreed rule", "Each bar adds one fix to the previous one (whole period).")}
{fig("simpson", SIM, f"2026 looks better in total ({pct(K['sla25'])} to {pct(K['sla26'])}) but every type is worse", f"Simpson's paradox: social posts and product copy rose to {K['simple_share']:.0%} of 2026 deliveries.")}
{fig("bottleneck", SIM, f"The real bottleneck: Barcelona Localisation at {pct(K['bcn_q4'], 0)} in Q4 2025", f"Its 5 languages fell to {pct(K['bcn_on_time_q4'], 0)} on time (other hubs {pct(K['other_on_time_q4'], 0)}).")}
</div>
<div class="grid3">
{fig("december", SIM, "Not a signal: the late-December dip", f"Delivered {K['dec_delivered']:.0f}/week vs {K['nov_delivered']:.0f} in Nov, but intake fell to {K['dec_created']:.0f}; utilisation peaked at {pct(K['dec_util'], 0)}.")}
{card(f'''<h2>What the numbers say</h2><ul class="small"><li>Calendar days made every request crossing a weekend look late; in London the gap was widest
in Easter and Christmas months ({K["lon_gap_hol"] * 100:.0f} pts vs {K["lon_gap_other"] * 100:.0f} pts).</li>
<li>Cancellations closed quickly; counting them as delivered moved the SLA by {CANCEL_PTS:.1f} pt.</li>
<li>Median cycle time {K["cycle_median"]:.0f} working days, 85th percentile {K["cycle_p85"]:.0f}; {pct(K["rework"], 0)} of deliveries needed 2+ revision rounds.</li>
<li>No other team averaged above {pct(K["util_max_other"], 0)} in any quarter.</li></ul>''', tag=SIM)}
{card('''<h2>What to do</h2><ul class="small"><li>Plan Barcelona localisation for the Q4 peak (temporary vendor capacity or moving a language to another hub), and watch the Capacity page weekly.</li>
<li>Report SLA by request type next to the total, with the mix shown.</li>
<li>Do not escalate the December dip: compare with intake and working days first.</li>
<li>Causes of delays are not in the data: confirm them with the hub leads before acting.</li></ul>''')}
</div>"""
pages.append(page(4, f"Service levels and capacity: {pct(K['sla'], 0)} on time, below the {pct(K['sla_target'], 0)} target, and one real bottleneck in Barcelona localisation",
                  "Mission M1: service levels in working days, the Simpson trap, the bottleneck and a false signal", [SIM, PUB], body, SRC))

# ---------------------------------------------------------------- 5 refresh, access, handover
learn = "Microsoft Learn, read 28 Nov 2026"
body = f"""<div class="grid3 p6">
{card('''<h2>Workspaces and publishing</h2><ul><li>Two workspaces: Content Ops [Dev] and Content Ops (production); publish from Desktop to Dev, check, then to production.</li>
<li>The PBIP folder is in Git: every change to a query, measure or visual is a readable diff.</li>
<li>Viewers get a Power BI app, not workspace access.</li>
<li>Option: move the cleaning into a dataflow or Microsoft Fabric when other models need the same tables (half a page in the runbook).</li></ul>''')}
{card(f'''<h2>Scheduled refresh ({learn})</h2><ul><li>Up to 8 scheduled refreshes a day with Pro (shared capacity), 48 with Premium per user or a Premium / Fabric capacity.</li>
<li>Time slots follow the time zone chosen in the semantic model settings.</li>
<li>The schedule is switched off after 4 consecutive failures; failure e-mails go to the owner and listed contacts.</li>
<li>Refresh pauses after two months without report visits.</li>
<li>Switch SourceMode to SharePoint, enter the site URL, sign in with an organisational account once.</li></ul>''', tag=PUB)}
{card(f'''<h2>Access ({learn})</h2><ul><li>Roles: Admin, Member, Contributor, Viewer.</li><li>RLS applies to Viewers only: Admin, Member and Contributor can edit the model and see all rows.</li>
<li>Role members are set in the Service (semantic model > Security), by e-mail or security group; "Test as role" checks them.</li>
<li>Hub leads = Viewers in the app + their "Hub Lead" role.</li></ul>''', tag=PUB)}
</div>
<div class="grid3 p6">
{card('''<h2>Handover guide for non-technical owners</h2><ul><li>Where the files are and who owns each one.</li>
<li>Add a hub or a column: add rows to mappings.xlsx, refresh. No code.</li><li>A new status or language spelling: one row in status_map or language_alias.</li>
<li>Next year: add the public holidays to public_holidays.csv.</li><li>When the refresh fails: the 5 usual causes and what to do.</li></ul>''')}
{card('''<h2>Checking the numbers</h2><ul><li>Open the Checks page after each refresh: rows read = kept + removed, per source.</li>
<li>A new row "Removed: unreadable created date" or "Kept: language label not mapped" means a source changed: fix the mapping, not the report.</li>
<li>Data-quality notes in plain English for every issue (docs/data_quality_plain_english.md).</li></ul>''')}
{card('''<h2>Honest status</h2><p>The Service part is a runbook: nothing was published to Power BI Service in this study and no Microsoft account was used.
A gateway is needed only for sources Power BI cannot reach directly; for SharePoint Online files this is to be confirmed in the tenant.
Power Automate ("file added -> refresh the model") is described, not built.</p>''')}
</div>"""
pages.append(page(5, "Refresh, access and handover: a runbook for the Service, RLS by hub and a guide that lets a non-technical owner keep the model running",
                  "Missions M5 and M6: workspaces, scheduled refresh, access, maintenance after the handover", [PUB], body,
                  "Microsoft Learn: refresh-scheduled-refresh, refresh-data, service-admin-row-level-security, service-roles-new-workspaces, sharepoint-folder (read 28 Nov 2026)"))

# ---------------------------------------------------------------- 6 methods, limits, AI
body = f"""<div class="grid3 p6">
{card("<h2>Sources and licences (accessed 28 Nov 2026)</h2>" + table(["Source", "Licence", "Label"], [
    ["Nager.Date public holidays API, NL / GB / ES / US, 2025-2026", "MIT", "PUBLIC DATA"],
    ["Unicode CLDR (cldr-json): available locales, English names", "Unicode License v3", "PUBLIC DATA"],
    ["Microsoft Learn: refresh, RLS, workspace roles, SharePoint folder", "documentation, read only", "PUBLIC DATA"],
    ["Requests, jobs, plans, trackers, the 8 events", "-", "SIMULATED"]]) +
    '<p class="note">Collection: official APIs and files, one request per second at most, cached locally, neutral User-Agent; no account, no form.</p>', tag=PUB)}
{card('''<h2>Methods</h2><ul><li>Python simulates the 7 sources (seed 42) and fetches the reference data.</li>
<li>Power Query (M) cleans and combines; DuckDB SQL re-implements the same rules and computes the reference values and 18 tests.</li>
<li>The PBIP project (TMDL + PBIR) is generated as text and versioned; the HTML dashboard and this PDF read the SQL outputs.</li>
<li>Rerun: pip install -r requirements.txt, python run_all.py, then open powerbi/ContentOps.pbip and set DataFolder.</li></ul>''')}
{card(f'''<h2>Limits</h2><ul><li>Fictional company, simulated data: nothing here describes a real retailer or the client of the assignment.</li>
<li>The 8 events were planted, then found; real data would hold surprises they do not.</li>
<li>Standard hours are assumptions, not timesheets; causes of delays are not in the data.</li>
<li>DAX values to be confirmed in Power BI Desktop; nothing was published to the Service.</li></ul>
<h2>AI note</h2><p class="small">{AI}</p>''', tag=SIM)}
</div>
<div class="grid-2-1">
{card('''<h2>Microsoft Learn pages read (28 Nov 2026)</h2><ul class="small">
<li>learn.microsoft.com/en-us/power-bi/connect-data/refresh-scheduled-refresh</li>
<li>learn.microsoft.com/en-us/power-bi/connect-data/refresh-data</li>
<li>learn.microsoft.com/en-us/fabric/security/service-admin-row-level-security</li>
<li>learn.microsoft.com/en-us/power-bi/collaborate-share/service-roles-new-workspaces</li>
<li>learn.microsoft.com/en-us/power-query/connectors/sharepoint-folder</li></ul>
<p class="note">Only rules read on these pages are quoted; anything else in the runbook is marked "to confirm".</p>''', tag=PUB)}
{card(f'''<h2>The simulation in brief</h2><p class="small">Seasonal intake (spring, back-to-school and November peaks, a holiday freeze), real public holidays per hub,
SLA of 2 to 10 working days by request type, standard hours calibrated on 2025 and FTE sized for about 80 % load.
Details and every assumption: docs/assumptions.md.</p>''', tag=SIM)}
</div>"""
pages.append(page(6, "Methods and limits: public reference data, a simulated team, every number reproducible with one command",
                  "Sources, licences, methods, limits and the AI note", [PUB, SIM], body, "docs/assumptions.md, docs/data_issues_log.md · accessed 28 Nov 2026"))

render(pages, TITLE)
