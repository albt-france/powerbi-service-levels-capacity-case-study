-- 03_clean_combine.sql : same rules as Power Query (powerbi/ContentOps.SemanticModel), step by step.
-- Each source row gets a RowCheck: 'OK', or the reason it is removed / flagged (shown on the Checks page).

-- 1. Working-day calendar per hub: Monday-Friday minus the hub's public holidays (PUBLIC DATA).
--    WorkingDayIndex = number of working days up to and including the date, so
--    working days between two dates = index(end) - index(start).
CREATE OR REPLACE TABLE work_calendar AS
WITH d AS (SELECT CAST(range AS DATE) AS dt FROM range(DATE '2025-01-01', DATE '2027-01-01', INTERVAL 1 DAY)),
x AS (
    SELECT h.HubCode AS hub, d.dt,
           CASE WHEN isodow(d.dt) <= 5 AND hol.Date IS NULL THEN 1 ELSE 0 END AS is_wd
    FROM map_hubs h CROSS JOIN d
    LEFT JOIN ref_holiday hol ON hol.Hub = h.HubCode AND hol.Date = d.dt
)
SELECT hub, dt, is_wd, CAST(sum(is_wd) OVER (PARTITION BY hub ORDER BY dt) AS INT) AS wd_index,
       CAST(dt - CAST(isodow(dt) - 1 AS INT) AS DATE) AS week_start
FROM x;

-- 2. Dimensions from the capacity plan and the mapping workbook
CREATE OR REPLACE TABLE dim_request_type AS
SELECT lower(trim("Request type")) AS RequestTypeKey, trim("Request type") AS RequestType, Team AS TeamCode,
       CAST("SLA (working days)" AS INT) AS SlaWorkingDays, CAST("On-time target" AS DOUBLE) AS OnTimeTarget,
       CAST("Standard hours" AS DOUBLE) AS StandardHours
FROM cap_sla;

-- the formats a hub can declare in tracker_layout (Power Query reads the same text with Date.FromText)
CREATE OR REPLACE MACRO strp(v, f) AS CAST(CASE f
    WHEN 'dd-MM-yyyy' THEN try_strptime(v, '%d-%m-%Y') WHEN 'MM-dd-yyyy' THEN try_strptime(v, '%m-%d-%Y')
    WHEN 'dd/MM/yyyy' THEN try_strptime(v, '%d/%m/%Y') WHEN 'MM/dd/yyyy' THEN try_strptime(v, '%m/%d/%Y') END AS DATE);
CREATE OR REPLACE MACRO parse_date(v, dash_fmt, slash_fmt) AS
    CASE WHEN v IS NULL OR trim(v) = '' THEN NULL
         WHEN regexp_matches(trim(v), '^\d{4}-\d{2}-\d{2}$') THEN CAST(trim(v) AS DATE)
         WHEN contains(v, '/') AND slash_fmt IS NOT NULL THEN strp(trim(v), slash_fmt)
         WHEN contains(v, '-') AND dash_fmt IS NOT NULL THEN strp(trim(v), dash_fmt)
    END;
CREATE OR REPLACE MACRO title_key(t) AS lower(trim(regexp_replace(t, '\s+', ' ', 'g')));

-- 3. Trackers: skip title rows, promote the header, rename columns with column_map, fill merged cells down
CREATE OR REPLACE TABLE stg_tracker AS
WITH lay AS (SELECT Hub, CAST(HeaderRowsToSkip AS INT) AS skip, DashDateFormat AS dash, SlashDateFormat AS slash FROM map_tracker_layout),
hdr AS (
    SELECT c.hub, c.col_num, c.value AS source_column
    FROM raw_cells c JOIN lay ON lay.Hub = c.hub WHERE c.row_num = lay.skip + 1
), std AS (
    SELECT c.hub, c.row_num, m.StandardColumn AS col, c.value
    FROM raw_cells c
    JOIN lay ON lay.Hub = c.hub
    JOIN hdr h ON h.hub = c.hub AND h.col_num = c.col_num
    JOIN map_column_map m ON m.Hub = c.hub AND m.SourceColumn = h.source_column      -- unmapped columns (Owner, late_flag) dropped here
    WHERE c.row_num > lay.skip + 1
), wide AS (
    SELECT hub, row_num,
           max(value) FILTER (WHERE col = 'SourceId') AS SourceId,
           max(value) FILTER (WHERE col = 'Title') AS Title,
           max(value) FILTER (WHERE col = 'RequestType') AS RequestType,
           max(value) FILTER (WHERE col = 'Brand') AS Brand,
           max(value) FILTER (WHERE col = 'CreatedDate') AS CreatedText,
           max(value) FILTER (WHERE col = 'DeliveredDate') AS DeliveredText,
           max(value) FILTER (WHERE col = 'StatusRaw') AS StatusRaw,
           max(value) FILTER (WHERE col = 'Revisions') AS RevisionsText
    FROM std GROUP BY hub, row_num
)
SELECT w.hub AS HubCode, w.hub || ' tracker' AS Source, w.row_num, w.SourceId, w.Title,
       last_value(w.Brand IGNORE NULLS) OVER (PARTITION BY w.hub ORDER BY w.row_num ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS Brand,
       w.RequestType, parse_date(w.CreatedText, lay.dash, lay.slash) AS CreatedDate,
       parse_date(w.DeliveredText, lay.dash, lay.slash) AS DeliveredDate,
       w.StatusRaw, TRY_CAST(trim(w.RevisionsText) AS INT) AS Revisions,
       CASE WHEN w.Title IS NULL OR trim(w.Title) = '' THEN 'Removed: total or section row'
            WHEN parse_date(w.CreatedText, lay.dash, lay.slash) IS NULL THEN 'Removed: unreadable created date'
            ELSE 'OK' END AS RowCheck,
       w.CreatedText, w.DeliveredText
FROM wide w JOIN lay ON lay.Hub = w.hub;

-- 4. SharePoint list export (intake form): hub by name, ISO timestamps (date part), test items and duplicates removed
CREATE OR REPLACE TABLE stg_sharepoint AS
WITH tr_keys AS (SELECT DISTINCT title_key(Title) AS k FROM stg_tracker WHERE RowCheck = 'OK')
SELECT h.HubCode, 'SharePoint list' AS Source, CAST(s.ID AS INT) AS row_num, 'SP-' || s.ID AS SourceId, s.Title, s.Brand,
       s."Request type" AS RequestType, CAST(substr(s.Created, 1, 10) AS DATE) AS CreatedDate,
       CAST(s.Completed AS DATE) AS DeliveredDate, s.Status AS StatusRaw, TRY_CAST(s."Revision rounds" AS INT) AS Revisions,
       CASE WHEN upper(s.Title) LIKE 'TEST%' THEN 'Removed: test item'
            WHEN title_key(s.Title) IN (SELECT k FROM tr_keys) THEN 'Removed: duplicate of a tracker row'
            ELSE 'OK' END AS RowCheck
FROM raw_sharepoint s LEFT JOIN map_hubs h ON h.HubName = s.Hub;

-- 5. fact_request: one row per real request
CREATE OR REPLACE TABLE fact_request AS
WITH u AS (
    SELECT HubCode, Source, SourceId, Title, Brand, RequestType, CreatedDate, DeliveredDate, StatusRaw, Revisions FROM stg_tracker WHERE RowCheck = 'OK'
    UNION ALL
    SELECT HubCode, Source, SourceId, Title, Brand, RequestType, CreatedDate, DeliveredDate, StatusRaw, Revisions FROM stg_sharepoint WHERE RowCheck = 'OK'
), j AS (
    SELECT u.*, coalesce(st.Status, 'Unmapped') AS Status, rt.RequestTypeKey, rt.TeamCode, rt.SlaWorkingDays, rt.StandardHours,
           c1.wd_index AS created_idx, c2.wd_index AS delivered_idx, c3.wd_index AS report_idx
    FROM u
    LEFT JOIN map_status_map st ON st.StatusKey = upper(trim(u.StatusRaw))
    LEFT JOIN dim_request_type rt ON rt.RequestTypeKey = lower(trim(u.RequestType))
    LEFT JOIN work_calendar c1 ON c1.hub = u.HubCode AND c1.dt = u.CreatedDate
    LEFT JOIN work_calendar c2 ON c2.hub = u.HubCode AND c2.dt = u.DeliveredDate
    LEFT JOIN work_calendar c3 ON c3.hub = u.HubCode AND c3.dt = report_date()
)
SELECT HubCode || '|' || SourceId AS RequestKey, HubCode, Source, SourceId, Title, Brand, RequestTypeKey, TeamCode, CreatedDate,
       CASE WHEN Status IN ('Delivered', 'Cancelled') THEN DeliveredDate END AS DeliveredDate, Status, Revisions,
       SlaWorkingDays,
       (Status = 'Delivered' AND DeliveredDate IS NOT NULL) AS IsDelivered,
       (Status = 'Cancelled') AS IsCancelled,
       (Status IN ('In progress', 'On hold', 'Not started')) AS IsOpen,
       CASE WHEN Status = 'Delivered' THEN delivered_idx - created_idx END AS CycleWorkingDays,
       CASE WHEN Status = 'Delivered' THEN CAST(DeliveredDate - CreatedDate AS INT) END AS CalendarDays,
       CASE WHEN Status = 'Delivered' THEN delivered_idx - created_idx <= SlaWorkingDays END AS SlaMet,
       CASE WHEN Status = 'Delivered' THEN CAST(DeliveredDate - CreatedDate AS INT) <= SlaWorkingDays END AS SlaMetCalendar,
       CASE WHEN Status IN ('In progress', 'On hold', 'Not started') THEN report_idx - created_idx END AS BacklogAgeWorkingDays,
       CASE WHEN Status = 'Delivered' THEN StandardHours ELSE 0 END AS EffortHours
FROM j;

-- 6. Localisation platform export: language labels -> CLDR codes, numbers typed as text, timestamps -> dates
CREATE OR REPLACE TABLE dim_language AS
SELECT c.LocaleCode, c.Language, c.Region,
       CASE WHEN c.LocaleCode = 'und' THEN 'Unmapped label' ELSE c.Language || ' (' || c.Region || ')' END AS LanguageName,
       l.HandlingHub
FROM ref_cldr c LEFT JOIN map_languages l ON l.LocaleCode = c.LocaleCode;

CREATE OR REPLACE TABLE stg_loc AS
SELECT p.job_id AS JobId, p.project AS Project, p.target_lang AS LabelRaw,
       coalesce(a.LocaleCode, 'und') AS LocaleCode,
       CAST(replace(replace(trim(p.word_count), ',', ''), ' ', '') AS INT) AS WordCount,
       CAST(substr(p.created_at, 1, 10) AS DATE) AS CreatedDate,
       CAST(substr(p.due_at, 1, 10) AS DATE) AS DueDate,
       CAST(substr(p.completed_at, 1, 10) AS DATE) AS CompletedDate,
       coalesce(st.Status, 'Unmapped') AS Status,
       CASE WHEN a.LocaleCode IS NULL THEN 'Kept: language label not mapped' ELSE 'OK' END AS RowCheck
FROM raw_platform p
LEFT JOIN map_language_alias a ON a.Alias = replace(upper(trim(p.target_lang)), '_', '-')
LEFT JOIN map_status_map st ON st.StatusKey = upper(trim(p.status));

CREATE OR REPLACE TABLE fact_loc_job AS
SELECT s.JobId, l.HandlingHub AS HubCode, s.LocaleCode, s.WordCount, s.CreatedDate, s.DueDate,
       CASE WHEN s.Status = 'Delivered' THEN s.CompletedDate END AS CompletedDate, s.Status,
       (s.Status = 'Delivered' AND s.CompletedDate IS NOT NULL) AS IsDelivered,
       CASE WHEN s.Status = 'Delivered' THEN s.CompletedDate <= s.DueDate END AS OnTime,
       CASE WHEN s.Status = 'Delivered' THEN c2.wd_index - c1.wd_index END AS TurnaroundWorkingDays,
       CASE WHEN s.Status = 'Delivered' THEN std('LocBaseHours') + s.WordCount / std('LocWordsPerHour') ELSE 0 END AS EffortHours
FROM stg_loc s
LEFT JOIN dim_language l ON l.LocaleCode = s.LocaleCode
LEFT JOIN work_calendar c1 ON c1.hub = l.HandlingHub AND c1.dt = s.CreatedDate
LEFT JOIN work_calendar c2 ON c2.hub = l.HandlingHub AND c2.dt = s.CompletedDate;

-- 7. Capacity: unpivot the weekly plan, available hours on the hub's working days, workload booked in the delivery week
CREATE OR REPLACE TABLE fact_capacity AS
WITH fte AS (UNPIVOT cap_fte_wide ON COLUMNS(* EXCLUDE (Hub, Team)) INTO NAME week VALUE fte),
lv AS (UNPIVOT cap_leave_wide ON COLUMNS(* EXCLUDE (Hub, Team)) INTO NAME week VALUE leave),
plan AS (
    SELECT f.Hub AS HubCode, f.Team AS TeamCode, CAST(f.week AS DATE) AS WeekStart, CAST(f.fte AS DOUBLE) AS FTE,
           CAST(l.leave AS DOUBLE) AS LeaveDays
    FROM fte f JOIN lv l ON l.Hub = f.Hub AND l.Team = f.Team AND l.week = f.week
), wd AS (SELECT hub, week_start, sum(is_wd) AS wdays FROM work_calendar GROUP BY ALL),
work AS (
    SELECT HubCode, TeamCode, CAST(DeliveredDate - CAST(isodow(DeliveredDate) - 1 AS INT) AS DATE) AS WeekStart, sum(EffortHours) AS h
    FROM fact_request WHERE IsDelivered GROUP BY ALL
    UNION ALL
    SELECT HubCode, 'QA', CAST(DeliveredDate - CAST(isodow(DeliveredDate) - 1 AS INT) AS DATE), count(*) * std('QaHoursPerRequest')
    FROM fact_request WHERE IsDelivered GROUP BY ALL
    UNION ALL
    SELECT HubCode, 'Localisation', CAST(CompletedDate - CAST(isodow(CompletedDate) - 1 AS INT) AS DATE), sum(EffortHours)
    FROM fact_loc_job WHERE IsDelivered AND HubCode IS NOT NULL GROUP BY ALL
), w AS (SELECT HubCode, TeamCode, WeekStart, sum(h) AS WorkloadHours FROM work GROUP BY ALL)
SELECT p.HubCode, p.TeamCode, p.WeekStart, p.FTE, p.LeaveDays, coalesce(wd.wdays, 0) AS WorkingDays,
       (p.FTE * coalesce(wd.wdays, 0) - p.LeaveDays) * std('HoursPerFteDay') AS AvailableHours,
       coalesce(w.WorkloadHours, 0) AS WorkloadHours
FROM plan p
LEFT JOIN wd ON wd.hub = p.HubCode AND wd.week_start = p.WeekStart
LEFT JOIN w ON w.HubCode = p.HubCode AND w.TeamCode = p.TeamCode AND w.WeekStart = p.WeekStart
WHERE p.WeekStart <= report_date();

-- 8. Control totals per source (Checks page)
CREATE OR REPLACE TABLE checks AS
SELECT Source, RowCheck, count(*) AS Rows FROM stg_tracker GROUP BY ALL
UNION ALL SELECT Source, RowCheck, count(*) FROM stg_sharepoint GROUP BY ALL
UNION ALL SELECT 'Localisation platform', RowCheck, count(*) FROM stg_loc GROUP BY ALL
ORDER BY 1, 2;
