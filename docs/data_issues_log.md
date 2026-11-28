# Data issues log (technical)

Format of the earlier data-quality case study: one row per issue, with rule, scope, severity, decision and status.
Row counts come from `data/output/data_issues.csv` (SQL, recomputed at every run). Data: SIMULATED.
Plain-English version for business owners: `docs/data_quality_plain_english.md`.

| Id | Source | Dimension | Severity | Issue | Rows | Detection rule | Decision / fix | Where fixed | Status |
|---|---|---|---|---|---|---|---|---|---|
| DQ01 | AMS tracker | validity | critical | Date format changes from dd-mm-yyyy to mm/dd/yyyy in July 2025; a day-first reading drops 2,831 rows (day > 12) and swaps day and month in 1,718 | 4,700 rows written with "/" | date pattern profile per month (`sql/02_profile.sql`); negative cycle times in the legacy reading (30) | format declared per separator in `tracker_layout` (dash = dd-MM-yyyy, slash = MM/dd/yyyy); `fnParseDate` | Power Query + ask AMS to use real Excel dates | fixed in model, source change requested |
| DQ02 | SharePoint list + trackers | uniqueness | critical | Same request logged in the intake form and typed again in a tracker, with a different id | 1,943 | normalised title (lower case, single spaces) found in a kept tracker row | SharePoint row removed, tracker row kept (has delivery date and revisions) | Power Query (`stg_sharepoint`) | fixed; process change proposed (one intake route) |
| DQ03 | All trackers | consistency | critical | 20 status spellings in English and Spanish; cancelled requests carry a close date and were counted as delivered | 1,499 cancelled | status profile; `status_map` coverage test (Q2) | `status_map` (business-owned) to 5 statuses; cancellations excluded from delivered | mapping workbook | fixed |
| DQ04 | Legacy report | accuracy | critical | SLA counted in calendar days | 5,978 requests on time in working days but late in calendar days | comparison of both rules (`SlaMet` vs `SlaMetCalendar`) | working-day index per hub from public holidays (PUBLIC DATA) | Power Query (`stg_work_calendar`) | fixed (decision D1) |
| DQ05 | NYC tracker | leakage | major | `late_flag` filled after delivery: equals the outcome for 100 % of delivered rows, empty for all 72 open rows | 4,119 flagged | test E6 | column not loaded; lateness recomputed from dates | Power Query (`column_map`) | fixed (decision D6) |
| DQ06 | All trackers | consistency | major | Different column names, order and languages for the same 9 fields | 36 source names | header profile | `column_map` (36 source names to 9 standard columns) | mapping workbook | fixed |
| DQ07 | LON, NYC, AMS trackers | structure | major | Extra header / title rows (merged), TOTAL row, month title rows | 24 rows | rows without a title | header rows skipped per `tracker_layout`; rows without a title removed with a reason | Power Query (`fnCleanTracker`) | fixed |
| DQ08 | BCN tracker | completeness | minor | Brand typed once per block (merged cells); revisions typed as text ("n/a", leading spaces) | 4,439 empty brand cells | null profile | fill down; text to number (`n/a` = blank) | Power Query | fixed |
| DQ09 | Localisation platform | consistency | major | Target language written 6 ways (fr-FR, fr_FR, FR-fr, fr-fr, French (FR), French); 47 typos | 97,320 not in CLDR form | label profile | `language_alias` to CLDR codes; unknown labels kept as `und` and listed on the Checks page | mapping workbook | fixed; typos to correct at source |
| DQ10 | Localisation platform | consistency | minor | Status renamed "Completed" to "Delivered" in March 2026; word counts with thousands separators | 58,867 | status / pattern profile | `status_map`; separators removed | Power Query | fixed |
| DQ11 | SharePoint list | validity | minor | Test items left in the list | 20 | title starts with "TEST" | removed with a reason | Power Query | fixed; ask the list owner to delete them |
| DQ12 | NYC tracker | consistency | minor | Request type typed with mixed case ("Video Edit", "social post") | 1,760 | lower-case match to the SLA targets sheet | matched on lower-case type | Power Query | fixed |

Each issue is covered by a test in `sql/99_tests.sql` (Q1-Q7, E1-E8) and its effect is visible on the Checks page.
