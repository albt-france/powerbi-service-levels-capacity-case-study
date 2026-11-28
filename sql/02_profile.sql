-- 02_profile.sql : profile the raw sources before any cleaning (basis of docs/data_issues_log.md).
-- One row per (source, check, value) with a row count.

CREATE OR REPLACE TABLE profile AS
WITH hdr AS (
    SELECT c.hub, c.col_num, c.value AS source_column
    FROM raw_cells c JOIN map_tracker_layout l ON l.Hub = c.hub
    WHERE c.row_num = CAST(l.HeaderRowsToSkip AS INT) + 1
), body AS (
    SELECT c.hub, c.row_num, h.source_column, c.value
    FROM raw_cells c
    JOIN map_tracker_layout l ON l.Hub = c.hub
    JOIN hdr h ON h.hub = c.hub AND h.col_num = c.col_num
    WHERE c.row_num > CAST(l.HeaderRowsToSkip AS INT) + 1
), dates AS (
    SELECT b.hub, m.StandardColumn AS col, b.value
    FROM body b JOIN map_column_map m ON m.Hub = b.hub AND m.SourceColumn = b.source_column
    WHERE m.StandardColumn IN ('CreatedDate', 'DueDate', 'DeliveredDate')
), status_tr AS (
    SELECT b.hub, upper(trim(b.value)) AS v
    FROM body b JOIN map_column_map m ON m.Hub = b.hub AND m.SourceColumn = b.source_column
    WHERE m.StandardColumn = 'StatusRaw' AND b.value IS NOT NULL
)
SELECT hub || ' tracker' AS source, 'rows below the header' AS check, NULL AS value, count(DISTINCT row_num) AS rows FROM body GROUP BY hub
UNION ALL
SELECT hub || ' tracker', 'header columns', string_agg(source_column, ' | ' ORDER BY col_num), count(*) FROM hdr GROUP BY hub
UNION ALL
SELECT hub || ' tracker', 'date pattern',
       CASE WHEN value IS NULL THEN '(empty)'
            WHEN regexp_matches(value, '^\d{4}-\d{2}-\d{2}$') THEN 'Excel date'
            WHEN regexp_matches(value, '^\d{2}-\d{2}-\d{4}$') THEN 'nn-nn-yyyy (text)'
            WHEN regexp_matches(value, '^\d{2}/\d{2}/\d{4}$') THEN 'nn/nn/yyyy (text)'
            ELSE 'other' END, count(*)
FROM dates GROUP BY ALL
UNION ALL
SELECT hub || ' tracker', 'status value', v, count(*) FROM status_tr GROUP BY ALL
UNION ALL
SELECT 'SharePoint list', 'rows', NULL, count(*) FROM raw_sharepoint
UNION ALL
SELECT 'SharePoint list', 'status value', Status, count(*) FROM raw_sharepoint GROUP BY ALL
UNION ALL
SELECT 'SharePoint list', 'empty Completed', NULL, count(*) FROM raw_sharepoint WHERE Completed IS NULL
UNION ALL
SELECT 'Localisation platform', 'rows', NULL, count(*) FROM raw_platform
UNION ALL
SELECT 'Localisation platform', 'distinct target_lang labels', NULL, count(DISTINCT target_lang) FROM raw_platform
UNION ALL
SELECT 'Localisation platform', 'target_lang label', target_lang, count(*) FROM raw_platform GROUP BY ALL
UNION ALL
SELECT 'Localisation platform', 'word_count with thousands separator', NULL, count(*) FROM raw_platform WHERE contains(word_count, ',')
UNION ALL
SELECT 'Localisation platform', 'status value', status, count(*) FROM raw_platform GROUP BY ALL
ORDER BY 1, 2, 3;
