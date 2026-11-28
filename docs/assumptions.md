# Assumptions of the simulation

Everything about the team is **SIMULATED** (`src/simulate_content_ops.py`, seed 42) for **a fictional global retailer's in-house
content operations team**. Nothing describes a real company, and the client of the assignment is not named or guessed.
Only the public holiday calendars (Nager.Date) and the language codes and names (Unicode CLDR) are real (PUBLIC DATA).

## Organisation

- 4 hubs: Amsterdam (AMS), London (LON), Barcelona (BCN), New York (NYC). Holiday calendars: national days plus the hub's region
  (England GB-ENG, Catalonia ES-CT, New York US-NY; Amsterdam national only), as listed by Nager.Date for 2025 and 2026.
- 5 teams per hub (Design, Copy, Video, Localisation, QA), 120 people `P001`-`P120`; smallest hub x team = 5 people.
  People ids appear only in the tracker "Owner" column, which the model does not load.
- 8 fictional internal brands `Brand A` to `Brand H`; no real brand, campaign or product.

## Requests (about 25,000, January 2025 to 27 November 2026)

| Request type | Team | SLA (working days) | On-time target | Share 2025 | Share 2026 |
|---|---|---|---|---|---|
| Social post | Design | 2 | 92 % | 22 % | 35 % |
| Banner set | Design | 3 | 90 % | 22 % | 19 % |
| Campaign kit | Design | 10 | 85 % | 12 % | 7 % |
| Product copy | Copy | 2 | 92 % | 16 % | 23 % |
| Email | Copy | 4 | 90 % | 14 % | 9 % |
| Video edit | Video | 8 | 85 % | 14 % | 7 % |

- Intake on working days of the hub; hub shares 29 / 26 / 23 / 22 %; monthly seasonality (March, August, October-November peaks, December low)
  and a holiday + launch freeze from 19 December to 2 January (intake x 0.3). 2026 intake is 35 % higher, mostly simple requests.
- Probability of meeting the SLA by type (2025): 97 / 89 / 62 / 97 / 86 / 64 %; every type is 3 points lower in 2026 (Simpson event).
  On-time requests take 0 to SLA working days; late ones SLA + a geometric delay.
- 6 % cancelled (closed within the SLA), 1.2 % stuck on hold, open items = not delivered by 27 Nov 2026.
- Revision rounds: Poisson, mean 0.4 (social) to 1.6 (campaign kit).
- Where requests are logged: 74 % tracker only, 18 % SharePoint form only, 8 % both (duplicates, different ids).

## Localisation (about 120,000 jobs)

- Delivered requests are localised with a probability by type (50 % to 95 %) into 14 target languages (CLDR codes), each handled by one hub:
  AMS nl-NL, de-DE, sv-SE, pl-PL · LON fr-FR, ja-JP · BCN es-ES, ca-ES, it-IT, pt-PT, pt-BR · NYC en-US, es-MX, fr-CA.
- Words per job by type (20-80 for banners to 800-3,000 for campaign kits). Job due date = 5 working days of the handling hub.
- Barcelona languages get 60 % more jobs from 1 October to 12 December 2025 (bottleneck event). Delays grow with the weekly utilisation of the handling hub's localisation team.
- 2 % cancelled; labels written in 6 forms; 0.04 % typos; status renamed in March 2026.

## Capacity

- Planned leave: 0.25 day per person and week, 0.9 in July-August, 1.0 in the two Christmas weeks.
- Standard hours per request type were calibrated on 2025 so that teams average about 80 % utilisation; QA 1.3 h per delivered request;
  localisation review 0.25 h + words / 1,380 per job.
- FTE per hub x team x year = what a planner would book for that load (55-100 % of headcount); Barcelona Localisation was sized on its demand **before** the Q4 2025 surge.
- Workload is booked in the week of delivery (simplification); 7.5 hours per FTE day.

## The 8 planted events (kept in `data/_hidden_truth.csv`, never published)

1. Amsterdam date format switch in July 2025. 2. 8 % duplicates between the form and the trackers. 3. Cancellations carry a close date.
4. SLA in calendar days in the old report. 5. Simpson's paradox in 2026. 6. A `late_flag` filled after delivery (leakage).
7. Barcelona Localisation above 115 % of capacity in Q4 2025. 8. A late-December dip that is holidays and a freeze, not performance.
Each one is found by a rule in SQL and checked by `sql/99_tests.sql` without reading the hidden file.

## Data cut-off

All data stop on Friday 27 November 2026 (`ReportDate` parameter in Power BI, `SNAPSHOT` in `src/common.py`).
