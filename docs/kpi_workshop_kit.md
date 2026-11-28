# KPI workshop kit (mission M4)

A 60-minute workshop to agree how the content operations team measures service levels, capacity and flow.
It is run **before** any measure is written, with the people who will be judged by the numbers.

> Case study note: the workshop is simulated. The decisions in the log below are the author's proposals,
> written as they would be recorded after a real session. Data: SIMULATED (fictional company).

## Who attends

| Role | Why |
|---|---|
| Head of content operations (sponsor) | owns the targets, settles disagreements |
| One hub lead per hub (AMS, LON, BCN, NYC) | knows how work is really logged |
| Localisation lead | owns the platform export and language list |
| Planner / resource manager | owns the capacity plan |
| Power BI analyst (facilitator) | writes the definitions down, says what the data can and cannot do |

## Agenda (60 minutes)

| Time | Step | Output |
|---|---|---|
| 0-5 | Why we are here: "the same question gives 4 different answers today" (show 2 numbers that disagree) | shared problem |
| 5-15 | Walk through one real request from intake to delivery, in each hub's words | list of events and dates that exist |
| 15-35 | For each KPI: fill the KPI card below on screen, one KPI at a time | 5 to 7 KPI cards |
| 35-45 | Edge cases: cancelled, on hold, duplicates, public holidays, requests logged twice | decision log entries |
| 45-55 | Targets and who owns each number | owner and target per KPI |
| 55-60 | Recap, what happens next (draft report in one week, review in two) | actions |

Rules for the room: one definition per KPI; a definition must be computable from data that exists today;
if it is not, write down what must change at the source; disagreements go to the decision log, not into the formula.

## KPI card (template)

| Field | Content |
|---|---|
| Business question | What decision does this number support? |
| Name | Short, unique (used as the measure name) |
| Definition | One sentence a new joiner understands |
| Formula | In words, then in DAX (filled by the analyst) |
| Grain | What one row is (request, job, hub x team x week) |
| Source | File / list / export and column |
| Owner | Person who answers questions about the number |
| Target | Value and who set it |
| Exclusions | What is not counted, and why |
| Known data issues | Link to docs/data_quality_plain_english.md |

### Example: SLA met %

| Field | Content |
|---|---|
| Business question | Do we deliver requests within the time we promised the requester? |
| Name | SLA Met % |
| Definition | Share of delivered requests whose cycle time, in working days of the hub, is within the SLA of their request type |
| Formula | delivered requests within SLA / delivered requests · `DIVIDE ( [Requests Met SLA], [Requests Delivered] )` |
| Grain | one request |
| Source | 4 hub trackers + SharePoint request list (dates), capacity plan sheet "SLA targets" (SLA days) |
| Owner | Head of content operations |
| Target | per request type (92 %, 90 % or 85 %), weighted by the mix: `SLA Target %` |
| Exclusions | cancelled requests; requests still open; duplicates (form + tracker) |
| Known data issues | Amsterdam date format change (July 2025); statuses spelled 20 ways |

## Decision log

| # | Topic | Options discussed | Decision | Why | Owner |
|---|---|---|---|---|---|
| D1 | SLA clock | calendar days / working days / working days with public holidays | **Working days of the hub, public holidays excluded** | the team does not work on weekends and holidays; calendar days made every request crossing a weekend look late | Head of content ops |
| D2 | Start and end | form submitted / work started; delivered / approved | **Logged date to delivered date** | the only two dates every source has | Hub leads |
| D3 | Cancelled requests | count as delivered / exclude | **Exclude from delivered and from SLA** | a cancellation is not a delivery; counting them inflated the SLA | Head of content ops |
| D4 | Duplicates | keep both / keep the form row / keep the tracker row | **Keep the tracker row** (it has the delivery date and the revisions) | the form row was only the intake | Hub leads |
| D5 | Targets | one target / target per type | **Target per request type, weighted by the mix** | a social post and a campaign kit do not have the same SLA | Head of content ops |
| D6 | "Late" flag in the NYC tracker | use it / recompute | **Recompute from dates; do not load the column** | it is filled after delivery, so it cannot warn in advance | NYC lead |
| D7 | Capacity | per person / per team | **Hub x team only, groups of 5 people or more** | the report is for planning, not for judging individuals | Planner |
| D8 | Workload | timesheets / standard hours | **Standard hours per request type (capacity plan)** | no timesheets exist; standards are reviewed each quarter | Planner |
| D9 | Localisation on time | platform due date / own SLA | **Platform due date** | it is what the requester sees | Localisation lead |

## After the workshop

1. Definitions go into `docs/kpi_dictionary.md` and into the description of each DAX measure.
2. The draft report is reviewed with the same people one week later; each KPI shows its SQL reference value on the Checks page.
3. Any later change to a definition goes through the decision log (date, reason, impact on the numbers).
