# KPI dictionary

Every KPI is one explicit DAX measure in `powerbi/ContentOps.SemanticModel/definition/tables/_Measures.tmdl`
(display folder, format and description filled), and is recalculated independently in SQL (`sql/04_kpis.sql`,
`data/output/reference_values.csv`). The **Checks** page compares the two for the whole period.

Data: SIMULATED (fictional company) · calendars: PUBLIC DATA (Nager.Date) · language codes: PUBLIC DATA (Unicode CLDR).
Values below: whole period, 1 Jan 2025 to 27 Nov 2026.

## Service levels

| KPI | DAX measure | Definition | Value |
|---|---|---|---|
| Requests delivered | `Requests Delivered` | `CALCULATE ( COUNTROWS ( fact_request ), fact_request[IsDelivered] = TRUE () )` · delivered, cancellations excluded, by delivery date | 22,911 |
| SLA met | `SLA Met %` | `DIVIDE ( [Requests Met SLA], [Requests Delivered] )` · cycle time in working days of the hub <= SLA of the request type | 85.8 % |
| SLA met, former rule | `SLA Met % (calendar days)` | same with calendar days: shown only to explain the change | 59.7 % |
| SLA target | `SLA Target %` | `SUMX` of the on-time target of each delivered request's type / delivered requests | 90.0 % |
| Gap to target | `SLA Gap to Target` | `[SLA Met %] - [SLA Target %]` (percentage points) | -4.3 pts |
| SLA met YTD | `SLA Met % YTD` | `CALCULATE ( [SLA Met %], DATESYTD ( dim_date[Date] ) )` | 86.4 % (2026) |

## Flow

| KPI | DAX measure | Definition | Value |
|---|---|---|---|
| Cycle time, median | `Cycle Time Median (wd)` | `MEDIAN ( fact_request[CycleWorkingDays] )` on delivered requests | 2 wd |
| Cycle time, 85th percentile | `Cycle Time P85 (wd)` | `PERCENTILE.INC ( fact_request[CycleWorkingDays], 0.85 )` | 6 wd |
| Requests logged | `Requests Created` | `USERELATIONSHIP ( fact_request[CreatedDate], dim_date[Date] )` (inactive relationship) | 24,825 |
| Throughput previous month | `Throughput Previous Month` | `CALCULATE ( [Requests Delivered], PREVIOUSMONTH ( dim_date[Date] ) )` | 1,383 (Oct 2026) |
| Throughput month on month | `Throughput MoM %` | change vs previous month | |
| Throughput YTD | `Throughput YTD` | `DATESYTD` | 12,808 (2026) |
| Throughput, 4-week average | `Throughput 4-week avg` | delivered in the last 28 days ending on the last day with data / 4 | 346 per week |
| Open requests | `Open Requests` | status In progress, On hold or Not started at the report date (date filters removed) | 415 |
| Backlog age, median | `Backlog Age Median (wd)` | working days from logged date to the report date, open requests | 93 wd |
| Open past SLA | `Open Past SLA %` | open requests older than their SLA | 57.8 % |
| Rework rate | `Rework Rate %` | delivered with 2+ revision rounds / delivered with a revision count | 18.2 % |

## Capacity (hub x team, never per person)

| KPI | DAX measure | Definition | Value |
|---|---|---|---|
| Available hours | `Available Hours` | (FTE x working days of the hub - planned leave days) x 7.5 h | 320,527 |
| Workload hours | `Workload Hours` | standard hours of delivered work: production team by request type, QA 1.3 h per request, localisation 0.25 h + words / 1,380 per job, booked in the week of delivery | 257,902 |
| Utilisation | `Capacity Utilisation %` | `DIVIDE ( [Workload Hours], [Available Hours] )` | 80 % |

## Localisation

| KPI | DAX measure | Definition | Value |
|---|---|---|---|
| Jobs delivered | `Loc Jobs Delivered` | platform jobs with status Delivered (or the former "Completed") | 115,509 |
| On time | `Loc On Time %` | delivered on or before the platform due date | 87.0 % |
| Turnaround, median | `Loc Turnaround Median (wd)` | working days of the handling hub, created to delivered | 3 wd |
| Words localised | `Words Localised` | source words of delivered jobs | 49.8 million |

## Checks

| KPI | DAX measure | Definition |
|---|---|---|
| Rows read / removed | `Rows Read`, `Rows Removed` | from the `Checks` table (Power Query control totals per source) |
| Duplicates removed | `Duplicates Removed` | SharePoint rows already in a tracker: 1,943 |
| Unmapped labels | `Unmapped Labels` | platform jobs whose language label is not in `language_alias`: 47 (kept as `und`) |
| Power BI vs SQL | `Power BI Value`, `SQL Value`, `KPI Matches SQL`, `KPIs Matching SQL` | 22 KPIs compared on every refresh (0.0001 for ratios, 0.01 otherwise) |

## Columns behind the measures (Power Query, `fact_request`)

| Column | Rule |
|---|---|
| `IsDelivered` | standard status = Delivered and a delivery date exists |
| `CycleWorkingDays` | working-day index of the delivery date - index of the logged date, in the hub's calendar |
| `SlaMet` | `CycleWorkingDays <= SlaWorkingDays` of the request type |
| `CalendarDays`, `SlaMetCalendar` | former rule, kept to explain the change |
| `BacklogAgeWorkingDays` | index of `ReportDate` - index of the logged date, open requests |
| `EffortHours` | standard hours of the request type when delivered |
