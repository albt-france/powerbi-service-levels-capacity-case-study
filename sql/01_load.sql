-- 01_load.sql : read the raw sources, as delivered (every column as text, nothing cleaned yet).
-- Excel files (4 trackers, capacity plan, mappings workbook) are loaded cell by cell by src/run_sql.py into:
--   raw_cells(hub, row_num, col_num, value)       one row per tracker cell, merged cells empty
--   map_column_map, map_tracker_layout, map_status_map, map_language_alias, map_languages, map_hubs
--   cap_fte_wide, cap_leave_wide (one column per week), cap_sla, cap_standards
-- {SRC} = data/sources/ ; {REPORT_DATE} = data cut-off (2026-11-27).

CREATE OR REPLACE TABLE raw_sharepoint AS
SELECT * FROM read_csv('{SRC}sharepoint/requests_list_export.csv', all_varchar = true, header = true);

CREATE OR REPLACE TABLE raw_platform AS
SELECT * FROM read_csv('{SRC}platform/localisation_jobs_export.csv', all_varchar = true, header = true);

CREATE OR REPLACE TABLE ref_holiday AS            -- PUBLIC DATA (Nager.Date)
SELECT Hub, CAST(Date AS DATE) AS Date, Name, Scope
FROM read_csv('{SRC}reference/public_holidays.csv', all_varchar = true, header = true);

CREATE OR REPLACE TABLE ref_cldr AS               -- PUBLIC DATA (Unicode CLDR)
SELECT * FROM read_csv('{SRC}reference/cldr_locales.csv', all_varchar = true, header = true);

-- standards (key/value) used by the KPI formulas
CREATE OR REPLACE MACRO std(k) AS (SELECT CAST(Value AS DOUBLE) FROM cap_standards WHERE Parameter = k);
CREATE OR REPLACE MACRO report_date() AS DATE '{REPORT_DATE}';
