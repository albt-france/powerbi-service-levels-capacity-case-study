-- 04_kpis.sql : KPI reference values (what Power BI must return) and the analysis tables.
-- Period = Jan 2025 to the data cut-off (27 Nov 2026), by delivery date. Capacity is aggregated by hub x team
-- (5 people or more in every group); nothing is computed per person.

CREATE OR REPLACE TABLE dim_date AS
SELECT CAST(range AS DATE) AS Date FROM range(DATE '2024-12-30', DATE '2027-01-01', INTERVAL 1 DAY);

-- ---------------------------------------------------------------- reference values
CREATE OR REPLACE TABLE reference_values AS
WITH scopes AS (
    SELECT 'Total' AS scope, NULL::INT AS yr, NULL AS hub
    UNION ALL SELECT 'Y2025', 2025, NULL UNION ALL SELECT 'Y2026', 2026, NULL
    UNION ALL SELECT HubCode, NULL, HubCode FROM map_hubs
), r AS (
    SELECT s.scope, f.* FROM scopes s JOIN fact_request f
      ON (s.yr IS NULL OR year(f.DeliveredDate) = s.yr) AND (s.hub IS NULL OR f.HubCode = s.hub)
    WHERE f.IsDelivered
), req AS (
    SELECT scope,
        count(*) AS REQ_DELIVERED,
        avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END) AS SLA_MET_PCT,
        avg(CASE WHEN SlaMetCalendar THEN 1.0 ELSE 0 END) AS SLA_MET_CAL_PCT,
        avg(t.OnTimeTarget) AS SLA_TARGET_PCT,
        avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END) - avg(t.OnTimeTarget) AS SLA_GAP_PTS,
        quantile_cont(CycleWorkingDays, 0.5) AS CYCLE_MEDIAN_WD,
        quantile_cont(CycleWorkingDays, 0.85) AS CYCLE_P85_WD,
        count(*) FILTER (WHERE Revisions >= 2) / count(Revisions) AS REWORK_PCT
    FROM r JOIN dim_request_type t USING (RequestTypeKey) GROUP BY scope
), created AS (
    SELECT s.scope, count(*) AS REQ_CREATED FROM scopes s JOIN fact_request f
      ON (s.yr IS NULL OR year(f.CreatedDate) = s.yr) AND (s.hub IS NULL OR f.HubCode = s.hub) GROUP BY s.scope
), wip AS (
    SELECT s.scope, count(*) AS WIP, quantile_cont(BacklogAgeWorkingDays, 0.5) AS BACKLOG_AGE_MEDIAN_WD,
           avg(CASE WHEN BacklogAgeWorkingDays > SlaWorkingDays THEN 1.0 ELSE 0 END) AS OPEN_PAST_SLA_PCT
    FROM scopes s JOIN fact_request f ON (s.hub IS NULL OR f.HubCode = s.hub)
    WHERE f.IsOpen AND s.yr IS NULL GROUP BY s.scope
), cap AS (
    SELECT s.scope, sum(AvailableHours) AS AVAILABLE_HOURS, sum(WorkloadHours) AS WORKLOAD_HOURS,
           sum(WorkloadHours) / sum(AvailableHours) AS UTILISATION_PCT
    FROM scopes s JOIN fact_capacity c ON (s.yr IS NULL OR year(c.WeekStart) = s.yr) AND (s.hub IS NULL OR c.HubCode = s.hub)
    GROUP BY s.scope
), loc AS (
    SELECT s.scope, count(*) AS LOC_JOBS_DELIVERED, avg(CASE WHEN OnTime THEN 1.0 ELSE 0 END) AS LOC_ON_TIME_PCT,
           quantile_cont(TurnaroundWorkingDays, 0.5) AS LOC_TAT_MEDIAN_WD, sum(WordCount) AS WORDS_LOCALISED
    FROM scopes s JOIN fact_loc_job l ON (s.yr IS NULL OR year(l.CompletedDate) = s.yr) AND (s.hub IS NULL OR l.HubCode = s.hub)
    WHERE l.IsDelivered GROUP BY s.scope
), wide AS (
    SELECT * FROM req LEFT JOIN created USING (scope) LEFT JOIN wip USING (scope) LEFT JOIN cap USING (scope) LEFT JOIN loc USING (scope)
), long AS (UNPIVOT wide ON COLUMNS(* EXCLUDE (scope)) INTO NAME kpi_id VALUE value)
SELECT kpi_id, scope, CAST(value AS DOUBLE) AS value,
       CASE WHEN kpi_id LIKE '%PCT' OR kpi_id LIKE '%PTS' THEN 'ratio' WHEN kpi_id LIKE '%HOURS' THEN 'hours'
            WHEN kpi_id LIKE '%WD' THEN 'working days' ELSE 'count' END AS unit
FROM long WHERE value IS NOT NULL
UNION ALL   -- time intelligence, at the data cut-off (November 2026)
SELECT 'THROUGHPUT_MONTH', 'Nov 2026', count(*), 'count' FROM fact_request WHERE IsDelivered AND DeliveredDate BETWEEN DATE '2026-11-01' AND report_date()
UNION ALL
SELECT 'THROUGHPUT_PM', 'Nov 2026', count(*), 'count' FROM fact_request WHERE IsDelivered AND DeliveredDate BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
UNION ALL
SELECT 'THROUGHPUT_YTD', 'Nov 2026', count(*), 'count' FROM fact_request WHERE IsDelivered AND DeliveredDate BETWEEN DATE '2026-01-01' AND report_date()
UNION ALL
SELECT 'THROUGHPUT_4W_AVG', 'Nov 2026', count(*) / 4.0, 'count' FROM fact_request WHERE IsDelivered AND DeliveredDate BETWEEN report_date() - 27 AND report_date()
UNION ALL
SELECT 'SLA_MET_PCT_YTD', 'Nov 2026', avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END), 'ratio' FROM fact_request WHERE IsDelivered AND DeliveredDate BETWEEN DATE '2026-01-01' AND report_date()
UNION ALL
SELECT 'DUPLICATES_REMOVED', 'Total', count(*), 'count' FROM stg_sharepoint WHERE RowCheck = 'Removed: duplicate of a tracker row'
UNION ALL
SELECT 'ROWS_REMOVED', 'Total', sum(Rows), 'count' FROM checks WHERE RowCheck LIKE 'Removed%'
UNION ALL
SELECT 'UNMAPPED_LABELS', 'Total', count(*), 'count' FROM stg_loc WHERE RowCheck <> 'OK'
ORDER BY 1, 2;

-- ---------------------------------------------------------------- SLA bridge: legacy report -> corrected rule, one fix at a time
CREATE OR REPLACE TABLE legacy_base AS
SELECT t.HubCode, t.Title, t.RequestType, t.StatusRaw, FALSE AS removed_row,
       parse_date(t.CreatedText, CASE WHEN t.HubCode = 'AMS' THEN 'dd-MM-yyyy' ELSE l.DashDateFormat END,
                  CASE WHEN t.HubCode = 'AMS' THEN 'dd/MM/yyyy' ELSE l.SlashDateFormat END) AS c_legacy,
       parse_date(t.DeliveredText, CASE WHEN t.HubCode = 'AMS' THEN 'dd-MM-yyyy' ELSE l.DashDateFormat END,
                  CASE WHEN t.HubCode = 'AMS' THEN 'dd/MM/yyyy' ELSE l.SlashDateFormat END) AS d_legacy,
       t.CreatedDate AS c_fix, t.DeliveredDate AS d_fix
FROM stg_tracker t JOIN map_tracker_layout l ON l.Hub = t.HubCode WHERE t.RowCheck <> 'Removed: total or section row'
UNION ALL
SELECT HubCode, Title, RequestType, StatusRaw, RowCheck <> 'OK', CreatedDate, DeliveredDate, CreatedDate, DeliveredDate FROM stg_sharepoint;

CREATE OR REPLACE TABLE legacy_rows AS
SELECT b.*, coalesce(m.Status, 'Unmapped') AS Status, rt.SlaWorkingDays AS sla,
       c1.wd_index AS ci, c2.wd_index AS di
FROM legacy_base b
LEFT JOIN map_status_map m ON m.StatusKey = upper(trim(b.StatusRaw))
LEFT JOIN dim_request_type rt ON rt.RequestTypeKey = lower(trim(b.RequestType))
LEFT JOIN work_calendar c1 ON c1.hub = b.HubCode AND c1.dt = b.c_fix
LEFT JOIN work_calendar c2 ON c2.hub = b.HubCode AND c2.dt = b.d_fix;

CREATE OR REPLACE TABLE sla_bridge AS
SELECT 0 AS step, 'Legacy report' AS label, count(*) AS delivered,
       avg(CASE WHEN d_legacy - c_legacy <= sla THEN 1.0 ELSE 0 END) AS sla_met_pct,
       count(*) FILTER (WHERE d_legacy - c_legacy < 0) AS negative_cycle_rows
FROM legacy_rows WHERE d_legacy IS NOT NULL AND c_legacy IS NOT NULL
UNION ALL
SELECT 1, '+ Amsterdam dates read with the right format', count(*), avg(CASE WHEN d_fix - c_fix <= sla THEN 1.0 ELSE 0 END),
       count(*) FILTER (WHERE d_fix - c_fix < 0)
FROM legacy_rows WHERE d_fix IS NOT NULL
UNION ALL
SELECT 2, '+ duplicates and test items removed', count(*), avg(CASE WHEN d_fix - c_fix <= sla THEN 1.0 ELSE 0 END), 0
FROM legacy_rows WHERE d_fix IS NOT NULL AND NOT removed_row
UNION ALL
SELECT 3, '+ cancellations excluded', count(*), avg(CASE WHEN d_fix - c_fix <= sla THEN 1.0 ELSE 0 END), 0
FROM legacy_rows WHERE d_fix IS NOT NULL AND NOT removed_row AND Status = 'Delivered'
UNION ALL
SELECT 4, '+ working days with public holidays (final)', count(*), avg(CASE WHEN di - ci <= sla THEN 1.0 ELSE 0 END), 0
FROM legacy_rows WHERE d_fix IS NOT NULL AND NOT removed_row AND Status = 'Delivered'
ORDER BY step;

-- ---------------------------------------------------------------- analysis tables
CREATE OR REPLACE TABLE kpi_monthly AS
SELECT HubCode AS hub, CAST(date_trunc('month', DeliveredDate) AS DATE) AS month, count(*) AS delivered,
       avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END) AS sla_met_pct, avg(CASE WHEN SlaMetCalendar THEN 1.0 ELSE 0 END) AS sla_cal_pct,
       quantile_cont(CycleWorkingDays, 0.5) AS cycle_median_wd, quantile_cont(CycleWorkingDays, 0.85) AS cycle_p85_wd
FROM fact_request WHERE IsDelivered GROUP BY ALL
UNION ALL
SELECT 'All', CAST(date_trunc('month', DeliveredDate) AS DATE), count(*), avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END),
       avg(CASE WHEN SlaMetCalendar THEN 1.0 ELSE 0 END), quantile_cont(CycleWorkingDays, 0.5), quantile_cont(CycleWorkingDays, 0.85)
FROM fact_request WHERE IsDelivered GROUP BY ALL ORDER BY 1, 2;

CREATE OR REPLACE TABLE kpi_type_year AS
SELECT t.RequestType AS request_type, year(f.DeliveredDate) AS year, count(*) AS delivered,
       avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END) AS sla_met_pct
FROM fact_request f JOIN dim_request_type t USING (RequestTypeKey) WHERE f.IsDelivered GROUP BY ALL
UNION ALL
SELECT 'All types', year(DeliveredDate), count(*), avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END) FROM fact_request WHERE IsDelivered GROUP BY ALL
ORDER BY 1, 2;

CREATE OR REPLACE TABLE hub_year AS
SELECT HubCode AS hub, year(DeliveredDate) AS year, count(*) AS delivered, avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END) AS sla_met_pct,
       avg(CASE WHEN SlaMetCalendar THEN 1.0 ELSE 0 END) AS sla_cal_pct
FROM fact_request WHERE IsDelivered GROUP BY ALL ORDER BY 1, 2;

CREATE OR REPLACE TABLE capacity_weekly AS
SELECT HubCode AS hub, TeamCode AS team, WeekStart AS week, FTE AS fte, AvailableHours AS available_hours,
       WorkloadHours AS workload_hours, WorkloadHours / nullif(AvailableHours, 0) AS utilisation
FROM fact_capacity ORDER BY 1, 2, 3;

CREATE OR REPLACE TABLE capacity_quarter AS
SELECT HubCode AS hub, TeamCode AS team, year(WeekStart) || '-Q' || quarter(WeekStart) AS quarter,
       sum(AvailableHours) AS available_hours, sum(WorkloadHours) AS workload_hours,
       sum(WorkloadHours) / sum(AvailableHours) AS utilisation
FROM fact_capacity WHERE WeekStart >= DATE '2025-01-01' GROUP BY ALL ORDER BY 1, 2, 3;

CREATE OR REPLACE TABLE loc_language_quarter AS
SELECT l.LocaleCode AS locale, d.HandlingHub AS hub, year(CompletedDate) || '-Q' || quarter(CompletedDate) AS quarter,
       count(*) AS jobs, avg(CASE WHEN OnTime THEN 1.0 ELSE 0 END) AS on_time_pct,
       quantile_cont(TurnaroundWorkingDays, 0.5) AS tat_median_wd
FROM fact_loc_job l JOIN dim_language d USING (LocaleCode) WHERE l.IsDelivered AND l.LocaleCode <> 'und' GROUP BY ALL ORDER BY 1, 3;

CREATE OR REPLACE TABLE loc_language AS
SELECT l.LocaleCode AS locale, d.LanguageName AS language, d.HandlingHub AS hub, count(*) AS jobs, sum(WordCount) AS words,
       avg(CASE WHEN OnTime THEN 1.0 ELSE 0 END) AS on_time_pct, quantile_cont(TurnaroundWorkingDays, 0.5) AS tat_median_wd,
       quantile_cont(TurnaroundWorkingDays, 0.85) AS tat_p85_wd
FROM fact_loc_job l JOIN dim_language d USING (LocaleCode) WHERE l.IsDelivered GROUP BY ALL ORDER BY jobs DESC;

CREATE OR REPLACE TABLE backlog_hub AS
SELECT HubCode AS hub, count(*) AS open_requests,
       count(*) FILTER (WHERE BacklogAgeWorkingDays <= 5) AS age_0_5,
       count(*) FILTER (WHERE BacklogAgeWorkingDays BETWEEN 6 AND 20) AS age_6_20,
       count(*) FILTER (WHERE BacklogAgeWorkingDays BETWEEN 21 AND 60) AS age_21_60,
       count(*) FILTER (WHERE BacklogAgeWorkingDays > 60) AS age_over_60,
       quantile_cont(BacklogAgeWorkingDays, 0.5) AS age_median_wd
FROM fact_request WHERE IsOpen GROUP BY ALL ORDER BY 1;

CREATE OR REPLACE TABLE london_months AS
SELECT month, delivered, sla_met_pct, sla_cal_pct, sla_met_pct - sla_cal_pct AS gap
FROM kpi_monthly WHERE hub = 'LON' ORDER BY month;

CREATE OR REPLACE TABLE december_check AS
WITH wk AS (SELECT DISTINCT week_start FROM work_calendar WHERE week_start BETWEEN DATE '2025-11-03' AND DATE '2026-01-26')
SELECT wk.week_start AS week,
       (SELECT count(*) FROM fact_request f WHERE f.IsDelivered AND f.DeliveredDate BETWEEN wk.week_start AND wk.week_start + 6) AS delivered,
       (SELECT count(*) FROM fact_request f WHERE f.CreatedDate BETWEEN wk.week_start AND wk.week_start + 6) AS created,
       (SELECT avg(CASE WHEN SlaMet THEN 1.0 ELSE 0 END) FROM fact_request f WHERE f.IsDelivered AND f.DeliveredDate BETWEEN wk.week_start AND wk.week_start + 6) AS sla_met_pct,
       (SELECT sum(WorkloadHours) / sum(AvailableHours) FROM fact_capacity c WHERE c.WeekStart = wk.week_start AND c.TeamCode IN ('Design', 'Copy', 'Video')) AS utilisation_production,
       (SELECT avg(wdays) FROM (SELECT hub, sum(is_wd) AS wdays FROM work_calendar w WHERE w.week_start = wk.week_start GROUP BY hub)) AS avg_working_days
FROM wk ORDER BY 1;

CREATE OR REPLACE TABLE leakage_check AS
WITH flag AS (
    SELECT c.row_num, c.value AS late_flag
    FROM raw_cells c JOIN raw_cells h ON h.hub = c.hub AND h.col_num = c.col_num AND h.row_num = 2 AND h.value = 'late_flag'
    WHERE c.hub = 'NYC' AND c.row_num > 2
)
SELECT CASE WHEN f.IsDelivered THEN 'Delivered' WHEN f.IsOpen THEN 'Open' ELSE 'Cancelled' END AS state,
       coalesce(fl.late_flag, '(empty)') AS late_flag,
       CASE WHEN f.IsDelivered THEN CASE WHEN f.SlaMet THEN 'met' ELSE 'missed' END END AS actual_sla,
       count(*) AS rows
FROM stg_tracker t JOIN flag fl USING (row_num)
JOIN fact_request f ON f.RequestKey = t.HubCode || '|' || t.SourceId
WHERE t.HubCode = 'NYC' AND t.RowCheck = 'OK' GROUP BY ALL ORDER BY 1, 2, 3;

-- data issues found, with the number of rows each one touches (docs/data_issues_log.md, Data quality tab)
CREATE OR REPLACE TABLE data_issues AS
SELECT 'DQ01' AS id, 'AMS tracker' AS source, 'Date format changes from dd-mm-yyyy to mm/dd/yyyy in July 2025' AS issue,
       (SELECT count(*) FROM stg_tracker WHERE HubCode = 'AMS' AND RowCheck = 'OK' AND contains(CreatedText, '/')) AS rows_affected,
       'Format declared per separator in tracker_layout' AS fix
UNION ALL SELECT 'DQ02', 'SharePoint list + trackers', 'Same request logged in the form and in a tracker (different ids)',
       (SELECT count(*) FROM stg_sharepoint WHERE RowCheck = 'Removed: duplicate of a tracker row'), 'Matched on the normalised title; tracker row kept'
UNION ALL SELECT 'DQ03', 'All trackers', 'Cancelled requests carry a close date; 20 status spellings in English and Spanish',
       (SELECT count(*) FROM fact_request WHERE IsCancelled), 'status_map: cancellations excluded from delivered'
UNION ALL SELECT 'DQ04', 'Legacy report', 'SLA counted in calendar days, not working days with holidays',
       (SELECT count(*) FROM fact_request WHERE SlaMet AND NOT SlaMetCalendar), 'Working-day index per hub from public holidays'
UNION ALL SELECT 'DQ05', 'NYC tracker', 'late_flag filled after delivery (not known in advance)',
       (SELECT sum(rows) FROM leakage_check WHERE late_flag <> '(empty)'), 'Column not loaded'
UNION ALL SELECT 'DQ06', 'All trackers', 'Different column names, order and languages for the same fields',
       (SELECT count(*) FROM map_column_map), 'column_map (36 source names -> 9 standard columns)'
UNION ALL SELECT 'DQ07', 'LON / NYC / AMS trackers', 'Extra header rows, merged cells, TOTAL and month title rows',
       (SELECT count(*) FROM stg_tracker WHERE RowCheck = 'Removed: total or section row'), 'Header rows skipped; rows without a title removed'
UNION ALL SELECT 'DQ08', 'BCN tracker', 'Brand typed once per block (merged cells); revisions typed as text',
       (SELECT count(*) FROM raw_cells c WHERE c.hub = 'BCN' AND c.col_num = 2 AND c.row_num > 1 AND c.value IS NULL), 'Fill down; text converted to numbers'
UNION ALL SELECT 'DQ09', 'Localisation platform', 'Target language written in 6 different ways (fr_FR, FR-fr, French (FR)...)',
       (SELECT count(*) FROM stg_loc WHERE LabelRaw <> LocaleCode), 'language_alias + CLDR codes; unknown labels -> und'
UNION ALL SELECT 'DQ10', 'Localisation platform', 'Status renamed from Completed to Delivered in March 2026; numbers with thousands separators',
       (SELECT count(*) FROM raw_platform WHERE status = 'Delivered') + (SELECT count(*) FROM raw_platform WHERE contains(word_count, ',')), 'status_map; separators removed'
UNION ALL SELECT 'DQ11', 'SharePoint list', 'Test items left in the list',
       (SELECT count(*) FROM stg_sharepoint WHERE RowCheck = 'Removed: test item'), 'Rows whose title starts with TEST removed'
UNION ALL SELECT 'DQ12', 'NYC tracker', 'Request type typed with mixed case (Video Edit, social post)',
       (SELECT count(*) FROM stg_tracker WHERE HubCode = 'NYC' AND RowCheck = 'OK' AND RequestType <> (SELECT RequestType FROM dim_request_type WHERE RequestTypeKey = lower(trim(stg_tracker.RequestType)))),
       'Matched on lower-case type';

-- Amsterdam date switch: text format by month, and what the legacy day-first reading did
CREATE OR REPLACE TABLE ams_dates AS
SELECT CAST(date_trunc('month', c_fix) AS DATE) AS month,
       count(*) AS rows,
       count(*) FILTER (WHERE c_legacy IS NULL) AS unreadable_in_legacy,
       count(*) FILTER (WHERE c_legacy IS NOT NULL AND c_legacy <> c_fix) AS day_month_swapped_in_legacy,
       count(*) FILTER (WHERE c_legacy = c_fix) AS read_correctly_in_legacy
FROM legacy_base WHERE HubCode = 'AMS' AND c_fix IS NOT NULL GROUP BY ALL ORDER BY 1;

CREATE OR REPLACE TABLE intake_monthly AS
SELECT CAST(date_trunc('month', CreatedDate) AS DATE) AS month, count(*) AS created FROM fact_request GROUP BY ALL ORDER BY 1;
