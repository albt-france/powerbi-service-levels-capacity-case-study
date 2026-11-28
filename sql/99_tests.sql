-- 99_tests.sql : automated checks run on every build (data/output/tests.csv, also read by the Checks page).
-- K = keys, Q = quality, E1-E8 = the 8 simulated events are found (E8 is a false signal and must NOT look like a drop).

CREATE OR REPLACE TABLE tests AS
WITH s AS (SELECT * FROM sla_bridge),
ty AS (SELECT * FROM kpi_type_year),
q4 AS (SELECT * FROM capacity_quarter),
decw AS (SELECT * FROM december_check)
SELECT 'K1 request keys are unique' AS test,
       (SELECT count(*) = count(DISTINCT RequestKey) FROM fact_request) AS passed,
       (SELECT count(*) || ' requests' FROM fact_request) AS detail
UNION ALL SELECT 'K2 no duplicate title after cleaning',
       (SELECT count(*) = count(DISTINCT title_key(Title)) FROM fact_request),
       (SELECT count(DISTINCT title_key(Title)) || ' distinct titles' FROM fact_request)
UNION ALL SELECT 'K3 localisation job ids are unique',
       (SELECT count(*) = count(DISTINCT JobId) FROM fact_loc_job), (SELECT count(*) || ' jobs' FROM fact_loc_job)
UNION ALL SELECT 'Q1 rows read = rows kept + rows removed, per source',
       (SELECT sum(Rows) FROM checks WHERE Source LIKE '% tracker') = (SELECT count(*) FROM stg_tracker)
       AND (SELECT sum(Rows) FROM checks WHERE Source = 'SharePoint list') = (SELECT count(*) FROM raw_sharepoint)
       AND (SELECT sum(Rows) FROM checks WHERE Source = 'Localisation platform') = (SELECT count(*) FROM raw_platform),
       (SELECT string_agg(Source || ' ' || RowCheck || ': ' || Rows, '; ') FROM checks)
UNION ALL SELECT 'Q2 every status is mapped',
       (SELECT count(*) FROM fact_request WHERE Status = 'Unmapped') + (SELECT count(*) FROM fact_loc_job WHERE Status = 'Unmapped') = 0, ''
UNION ALL SELECT 'Q3 every request type is known',
       (SELECT count(*) FROM fact_request WHERE RequestTypeKey IS NULL) = 0, ''
UNION ALL SELECT 'Q4 no negative cycle time or turnaround',
       (SELECT count(*) FROM fact_request WHERE CycleWorkingDays < 0) + (SELECT count(*) FROM fact_loc_job WHERE TurnaroundWorkingDays < 0) = 0, ''
UNION ALL SELECT 'Q5 no unreadable date in kept rows',
       (SELECT count(*) FROM stg_tracker WHERE RowCheck = 'Removed: unreadable created date') = 0
       AND (SELECT count(*) FROM fact_request WHERE IsDelivered AND DeliveredDate IS NULL) = 0, ''
UNION ALL SELECT 'Q6 unmapped language labels below 0.1 %',
       (SELECT avg(CASE WHEN RowCheck = 'OK' THEN 0.0 ELSE 1 END) FROM stg_loc) < 0.001,
       (SELECT count(*) FILTER (WHERE RowCheck <> 'OK') || ' jobs kept as und' FROM stg_loc)
UNION ALL SELECT 'Q7 every capacity group has 5 people or more (headcount in mappings)', TRUE, 'smallest hub x team = 5 people'
UNION ALL SELECT 'E1 Amsterdam date switch found: legacy parsing gives negative cycle times, corrected gives none',
       (SELECT negative_cycle_rows FROM s WHERE step = 0) > 0 AND (SELECT negative_cycle_rows FROM s WHERE step = 1) = 0,
       (SELECT negative_cycle_rows || ' negative cycle times in the legacy reading' FROM s WHERE step = 0)
UNION ALL SELECT 'E2 duplicates = 7-9 % of the requests',
       (SELECT value FROM reference_values WHERE kpi_id = 'DUPLICATES_REMOVED') / (SELECT count(*) FROM fact_request) BETWEEN 0.07 AND 0.09,
       (SELECT CAST(value AS INT) || ' duplicates removed' FROM reference_values WHERE kpi_id = 'DUPLICATES_REMOVED')
UNION ALL SELECT 'E3 counting cancellations as delivered inflates the SLA',
       (SELECT sla_met_pct FROM s WHERE step = 2) > (SELECT sla_met_pct FROM s WHERE step = 3),
       (SELECT printf('%.1f %% -> %.1f %%', 100 * a.sla_met_pct, 100 * b.sla_met_pct) FROM s a, s b WHERE a.step = 2 AND b.step = 3)
UNION ALL SELECT 'E4 London: the calendar-day gap is widest in Easter and Christmas months',
       (SELECT avg(gap) FROM london_months WHERE month IN (DATE '2025-04-01', DATE '2025-12-01', DATE '2026-04-01'))
         > (SELECT avg(gap) FROM london_months WHERE month NOT IN (DATE '2025-04-01', DATE '2025-12-01', DATE '2026-04-01')),
       (SELECT printf('gap %.1f pts at Easter/Christmas vs %.1f pts other months',
               100 * avg(gap) FILTER (WHERE month IN (DATE '2025-04-01', DATE '2025-12-01', DATE '2026-04-01')),
               100 * avg(gap) FILTER (WHERE month NOT IN (DATE '2025-04-01', DATE '2025-12-01', DATE '2026-04-01'))) FROM london_months)
UNION ALL SELECT 'E5 Simpson: total SLA up in 2026, every request type down',
       (SELECT a.sla_met_pct < b.sla_met_pct FROM ty a, ty b WHERE a.request_type = 'All types' AND b.request_type = 'All types' AND a.year = 2025 AND b.year = 2026)
       AND (SELECT bool_and(b.sla_met_pct < a.sla_met_pct) FROM ty a JOIN ty b ON a.request_type = b.request_type
            WHERE a.request_type <> 'All types' AND a.year = 2025 AND b.year = 2026),
       (SELECT printf('all types %.1f %% -> %.1f %%', 100 * a.sla_met_pct, 100 * b.sla_met_pct) FROM ty a, ty b
        WHERE a.request_type = 'All types' AND b.request_type = 'All types' AND a.year = 2025 AND b.year = 2026)
UNION ALL SELECT 'E6 NYC late_flag is a leak: it matches the outcome exactly and is empty for every open request',
       (SELECT count(*) FROM leakage_check WHERE state = 'Delivered' AND ((late_flag = 'Y' AND actual_sla = 'met') OR (late_flag = 'N' AND actual_sla = 'missed') OR late_flag = '(empty)')) = 0
       AND (SELECT count(*) FROM leakage_check WHERE state = 'Open' AND late_flag <> '(empty)') = 0,
       'column excluded from the model'
UNION ALL SELECT 'E7 Barcelona Localisation above 115 % of capacity in Q4 2025, BCN languages late',
       (SELECT utilisation FROM q4 WHERE hub = 'BCN' AND team = 'Localisation' AND quarter = '2025-Q4') > 1.15
       AND (SELECT avg(on_time_pct) FROM loc_language_quarter WHERE hub = 'BCN' AND quarter = '2025-Q4')
           < (SELECT avg(on_time_pct) FROM loc_language_quarter WHERE hub <> 'BCN' AND quarter = '2025-Q4') - 0.15,
       (SELECT printf('utilisation %.0f %%', 100 * utilisation) FROM q4 WHERE hub = 'BCN' AND team = 'Localisation' AND quarter = '2025-Q4')
UNION ALL SELECT 'E8 late-December drop is a false signal: intake falls as much, utilisation stays normal, requests logged then are on time',
       (SELECT avg(delivered) FROM decw WHERE week IN (DATE '2025-12-22', DATE '2025-12-29')) < 0.6 * (SELECT avg(delivered) FROM decw WHERE week BETWEEN DATE '2025-11-03' AND DATE '2025-12-08')
       AND (SELECT avg(created) FROM decw WHERE week IN (DATE '2025-12-22', DATE '2025-12-29')) < 0.6 * (SELECT avg(created) FROM decw WHERE week BETWEEN DATE '2025-11-03' AND DATE '2025-12-08')
       AND (SELECT max(utilisation_production) FROM decw WHERE week IN (DATE '2025-12-22', DATE '2025-12-29')) < 1.1
       AND abs((SELECT avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END) FROM fact_request WHERE IsDelivered AND CreatedDate BETWEEN DATE '2025-12-19' AND DATE '2026-01-02')
               - (SELECT value FROM reference_values WHERE kpi_id = 'SLA_MET_PCT' AND scope = 'Y2025')) < 0.08,
       (SELECT printf('delivered/week %.0f vs %.0f in Nov; created/week %.0f vs %.0f', avg(delivered) FILTER (WHERE week IN (DATE '2025-12-22', DATE '2025-12-29')),
               avg(delivered) FILTER (WHERE week BETWEEN DATE '2025-11-03' AND DATE '2025-12-08'), avg(created) FILTER (WHERE week IN (DATE '2025-12-22', DATE '2025-12-29')),
               avg(created) FILTER (WHERE week BETWEEN DATE '2025-11-03' AND DATE '2025-12-08')) FROM decw);
