# Handover guide (mission M6)

For the person who keeps the content operations report running after the handover. No coding needed for day-to-day changes.
Data in this case study: SIMULATED (fictional company).

## 1. Where things are

| What | Where (SharePoint mode) | Owner | You edit it? |
|---|---|---|---|
| Hub trackers `AMS_tracker.xlsx` ... `NYC_tracker.xlsx` | `trackers` folder | each hub lead | no (hubs do) |
| Request form export `requests_list_export.csv` | `sharepoint` folder | intake list owner | no |
| Platform export `localisation_jobs_export.csv` | `platform` folder | localisation lead | no |
| Capacity plan `capacity_plan.xlsx` (FTE, leave, SLA targets, standards) | `capacity` folder | planner | the planner does |
| **Mapping workbook `mappings.xlsx`** | `reference` folder | **you** | **yes: this is your main tool** |
| Public holidays `public_holidays.csv` | `reference` folder | you | once a year |
| Power BI project `ContentOps.pbip` | Git repository | you | only for new measures or pages |

## 2. The mapping workbook (`mappings.xlsx`)

| Sheet | What it says | When to add a line |
|---|---|---|
| `column_map` | which column of each tracker is which standard field | a hub renames or adds a column |
| `tracker_layout` | title rows to skip and date format for each tracker | a hub changes its layout or date format |
| `status_map` | every status spelling (in capitals) -> one of 5 statuses | a new status spelling appears |
| `language_alias` | every language spelling (in capitals) -> standard code | the Checks page shows "Kept: language label not mapped" |
| `languages` | which hub handles each language | a language moves to another hub |
| `hubs` | hub code, name, country | a new hub opens |

Save the workbook, then refresh the report (or wait for the next scheduled refresh).

## 3. Common changes, step by step

**A hub renames a column** (for example "Due" becomes "Deadline"):
1. Open `mappings.xlsx`, sheet `column_map`.
2. Find the line with the hub and the old name; change the old name to the new one.
3. Save, refresh, check the Checks page.

**A new hub opens** (for example Paris, code PAR):
1. Ask the hub to save its tracker as `PAR_tracker.xlsx` with a sheet called `Tracker` in the `trackers` folder.
2. Add one line in `hubs`, one in `tracker_layout`, and nine lines in `column_map` (one per standard field).
3. Add Paris's public holidays to `public_holidays.csv` (Hub = PAR).
4. Ask the planner to add PAR rows to the capacity plan. Refresh.
5. In Power BI Desktop, add a role "Hub Lead PAR" (copy an existing one) and publish (see the runbook).

**A new status** (for example "Sent to client"): add a line in `status_map`: `SENT TO CLIENT` -> `Delivered` (or the right status).

**Next year**: in January, add the next year's public holidays to `public_holidays.csv`
(`python src/fetch_reference.py` downloads them from Nager.Date), and extend the date range in `stg_work_calendar` and `dim_date` if the report must go beyond 2026.

## 4. When the refresh fails

You receive an e-mail from Power BI. Check, in this order:
1. **Credentials expired** -> semantic model settings > Data source credentials > sign in again, then switch the schedule back on (it stops after 4 failures in a row).
2. **A file was renamed, moved or is open in a locked state** -> put it back with the expected name.
3. **A column was renamed** -> `column_map` (section 3).
4. **The workbook has a new sheet name** -> trackers must keep the sheet name `Tracker`.
5. Still failing -> send the error text to the BI contact below.

## 5. Checking the numbers

After each refresh, open the **Checks** page:
- **Control totals:** for each source, rows read = rows kept + rows removed. Removed rows always have a reason.
- **KPI validation:** each KPI shows the Power BI value, the reference value and "Match". In this case study the reference comes from an
  independent SQL recalculation; in production you can replace it by agreed control totals (for example the number of requests a hub lead counts by hand for one month).
- If something looks wrong, read `docs/data_quality_plain_english.md`: most surprises are a source change.

## 6. Who to contact

| Topic | Contact (role) |
|---|---|
| A number looks wrong for one hub | the hub lead |
| Definitions, targets | head of content operations (owner of the KPI decisions) |
| Capacity plan, standard hours | planner |
| Refresh, access, new measure | BI owner / IT service desk |

## 7. Do not

- Do not edit the M code to fix a source problem: change the mapping workbook or ask the source owner.
- Do not give hub leads workspace access to "see more": RLS only applies to viewers.
- Do not add per-person visuals: capacity is reported for teams of 5 people or more.
