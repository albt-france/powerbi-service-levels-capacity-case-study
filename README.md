# Power BI case study for Ventula Consulting: one version of the truth for content operations

**[Read the report (PDF)](https://albt-france.github.io/powerbi-service-levels-capacity-case-study/report/content-ops-powerbi-case-study.pdf) · [Open the interactive dashboard](https://albt-france.github.io/powerbi-service-levels-capacity-case-study/dashboard/)**

<sub>Offline copies in this repository: [site/report/content-ops-powerbi-case-study.pdf](site/report/content-ops-powerbi-case-study.pdf) · [site/dashboard/index.html](site/dashboard/index.html) (download and open in a browser)</sub>

A maintainable Power BI model built from messy Excel, SharePoint and platform exports, for **a fictional global retailer's in-house
content operations team** (creative production and localisation, 4 hubs). The question: how do you give a production and localisation
team a reliable view of its service levels and capacity, that non-technical owners can maintain after the handover?

`SIMULATED` team data (seed 42) · `PUBLIC DATA` public holidays (Nager.Date) and language codes (Unicode CLDR) · data to 27 Nov 2026.

## Key results

1. **Requests meet their SLA 85.8 % of the time, not 58.2 %.** The old report counted calendar days, counted 1,943 requests twice,
   treated 1,499 cancellations as deliveries and misread 4,549 Amsterdam dates. On the rule agreed in the KPI workshop (working days of each hub,
   public holidays excluded) the team is 4.3 points under its 90 % target.
2. **The 2026 "improvement" is a mix effect.** SLA met rose from 85.0 % to 86.4 % in total, but fell for each of the 6 request types:
   simple social posts and product copy went from 38 % to 59 % of deliveries (Simpson's paradox).
3. **One real bottleneck: Barcelona Localisation at 135 % of capacity in Q4 2025.** Only 23 % of the jobs in its 5 languages were on time
   (89 % elsewhere). No other team averaged above 115 % in any quarter. The late-December dip, by contrast, is holidays and a launch freeze, not a performance drop.
4. **Every row and every KPI is accounted for.** 146,070 source rows read, each kept or removed with a reason; 22 KPIs compared on a Checks page
   with an independent SQL recalculation; 18/18 automated tests pass, including the 8 planted events.

![HTML dashboard, Service levels tab (SIMULATED data)](site/assets/dashboard_service_levels.png)

*Screenshot of the HTML dashboard. Power BI project not yet opened in Desktop: the report pages are defined in PBIR and will be captured after the first refresh.*

## What is in the repository

| Mission of the assignment | Deliverable |
|---|---|
| M1 One Power BI solution from Excel, SharePoint and exports | [`powerbi/ContentOps.pbip`](powerbi/) (TMDL + PBIR): pages Service levels, Capacity, Flow, Localisation, Checks |
| M2 Profile, clean, standardise, combine in Power Query | `fnCleanTracker` (combine by folder), `column_map`, dates by separator, `status_map`, CLDR language codes, de-duplication; [`data/sources/reference/mappings.xlsx`](data/sources/reference/) |
| M3 Reliable model, KPIs in DAX | star schema (3 facts, 6 dimensions), 34 measures with targets and time intelligence, RLS by hub; [`docs/kpi_dictionary.md`](docs/kpi_dictionary.md) |
| M4 KPI workshops, data quality in plain English | [`docs/kpi_workshop_kit.md`](docs/kpi_workshop_kit.md), [`docs/data_quality_plain_english.md`](docs/data_quality_plain_english.md), [`docs/data_issues_log.md`](docs/data_issues_log.md) |
| M5 Power BI Service: workspaces, refresh, access | [`docs/service_runbook.md`](docs/service_runbook.md) (runbook: nothing was published) |
| M6 Documentation for non-technical owners | [`docs/handover_guide.md`](docs/handover_guide.md); option [`docs/power_automate_note.md`](docs/power_automate_note.md) |

Also: [`sql/`](sql/) (DuckDB: load, profile, clean and combine, KPIs, tests), [`notebooks/content_ops_case_study.ipynb`](notebooks/content_ops_case_study.ipynb),
[`tests/dax_validation.dax`](tests/dax_validation.dax), [`docs/assumptions.md`](docs/assumptions.md).

### The 7 sources (`data/sources/`, generated and published on purpose)

| File | Defects |
|---|---|
| `trackers/AMS_tracker.xlsx`, `LON_`, `BCN_`, `NYC_` | same 9 fields under 36 names (English and Spanish), title and TOTAL rows, merged cells, text dates in 3 formats (Amsterdam switched in July 2025), numbers as text, 20 status spellings, a `late_flag` filled after delivery |
| `sharepoint/requests_list_export.csv` | intake form export; 8 % of requests also in a tracker with another id; test items |
| `platform/localisation_jobs_export.csv` | 119,258 jobs; languages written 6 ways; status renamed in March 2026; thousands separators |
| `capacity/capacity_plan.xlsx` | FTE and leave in wide weekly sheets; SLA targets and standard hours |

## Methods

- **Power Query (M)** is the cleaning engine: parameters `SourceMode` (Local / SharePoint), `DataFolder`, `SharePointSiteUrl` (example value on Microsoft's demo domain contoso),
  `ReportDate`; one function per tracker, rules held in a mapping workbook; staging queries not loaded and grouped in folders; every row gets a `RowCheck`.
- **Model:** `fact_request`, `fact_loc_job`, `fact_capacity`; `dim_date` (working-day flag per hub), `dim_hub`, `dim_team`, `dim_request_type`, `dim_language`, `dim_status`;
  one-to-many, single-direction relationships; an inactive relationship for the logged date; four `Hub Lead` RLS roles.
- **Independent check:** the same rules re-implemented in DuckDB SQL (`sql/03_clean_combine.sql`) produce `data/output/reference_values.csv`;
  the Checks page compares each KPI with it, and `tests/dax_validation.dax` covers years, hubs and time intelligence.
- **Capacity** is reported by hub x team only (5 people or more); people ids are dropped in Power Query.

## How to rerun

```bash
pip install -r requirements.txt
python run_all.py
```

Then open `powerbi/ContentOps.pbip` in Power BI Desktop, set **Transform data > Manage parameters > DataFolder** to `<your clone>\data\sources\`,
refresh, open the **Checks** page and run `tests/dax_validation.dax` in the DAX query view. Microsoft Edge is used to print the PDF.

## Sources and licences (accessed 28 Nov 2026)

- Public holidays: [Nager.Date API](https://date.nager.at) (MIT licence): national days plus England (GB-ENG), Catalonia (ES-CT), New York (US-NY).
- Language codes and names: [Unicode CLDR, cldr-json](https://github.com/unicode-org/cldr-json) (Unicode License v3).
- Power BI Service rules quoted in the runbook: Microsoft Learn pages on scheduled refresh, data refresh, row-level security, workspace roles and the SharePoint folder connector (links in `docs/service_runbook.md`).
- Collection: official APIs and files only, one request per second at most, cached, neutral User-Agent; no account, no form.

## Limits

- The company is fictional and every team number is simulated; nothing describes a real retailer or the client of the assignment.
- The 8 events were planted on purpose and then found by rules; real data would hold surprises they do not.
- Standard hours are planning assumptions, not timesheets; the causes of delays are not in the data.
- The PBIP project is generated as text and has not yet been opened in Power BI Desktop: the DAX values are confirmed by the Checks page and `tests/dax_validation.dax` after the first refresh.
- Nothing was published to Power BI Service; the Service part is a runbook.

## AI note

AI-assisted workflow: I used Claude, mainly to write scripts faster. I drove the project: I defined the questions, chose and validated the data sources, made the analytical decisions and checked every result.

---

Independent case study · fictional company and simulated data · not affiliated with any employer or client
