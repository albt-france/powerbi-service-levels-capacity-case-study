# Data quality in plain English (for business owners)

Each problem found in the source files, explained without jargon: what happens, what it changes in the numbers,
and what to do at the source so it does not come back. Data: SIMULATED (fictional company).

---

### 1. Amsterdam changed how it writes dates (July 2025)
- **What happens:** until June the tracker said 03-07-2025 for 3 July; from July it says 07/03/2025 for the same day.
  The old report read every date "day first", so 7 March and 3 July got mixed up.
- **What it changed:** 2,831 Amsterdam requests disappeared from the old report (dates like 07/25/2025 cannot be read day first)
  and 1,718 got the wrong date, sometimes before the date they were logged.
- **What to do at the source:** type dates as real Excel dates (Ctrl+; in the cell), not as text. The model now copes with both formats.

### 2. Some requests were counted twice
- **What happens:** a requester fills in the SharePoint form, and the hub also types the request in its tracker. The two copies have different numbers.
- **What it changed:** 1,943 requests were counted twice: about 8 % too many deliveries.
- **What to do at the source:** one way in. Either the form feeds the tracker, or the tracker is the only place work is logged.

### 3. "Closed - cancelled" was counted as delivered
- **What happens:** statuses are written 20 different ways across the four trackers (Done, Delivered, Shipped, Entregado...).
  The old report counted anything with a close date as delivered, including cancellations.
- **What it changed:** 1,499 cancelled requests looked delivered, most of them "on time".
- **What to do at the source:** use a drop-down list of 5 statuses in every tracker. Until then, a new spelling only needs one line in the mapping workbook.

### 4. Weekends and public holidays were counted as late days
- **What happens:** the old SLA counted calendar days. A 2-day request logged on Friday and delivered on Tuesday looked 2 days late.
- **What it changed:** with calendar days, 59.7 % of the requests look on time; on the agreed rule (working days, public holidays of each hub excluded) it is 85.8 %. With the other problems on this page, the old report showed 58.2 %.
  In London the difference was largest in the Easter and Christmas months.
- **What to do:** nothing at the source. Each January, add the new year's public holidays to `public_holidays.csv`.

### 5. A "late" column that is only filled after the fact (New York)
- **What happens:** the New York tracker has a `late_flag` column. It is filled once the request is delivered.
- **What it would change:** a "risk of delay" indicator using it would look perfect, but could never warn in advance: it is empty for every open request.
- **What to do:** nothing to fix; the model recomputes lateness from the dates and does not load this column.

### 6. Four trackers, four layouts
- **What happens:** the same 9 pieces of information have different column names (Barcelona's are in Spanish), in a different order,
  with title rows, a TOTAL row (London) and month title rows (Amsterdam).
- **What it changed:** nothing in the new model: a mapping workbook says which column is which.
- **What to do:** if you rename or add a column, add a line to `column_map` in `mappings.xlsx`. No code to change.

### 7. Brand typed once per block (Barcelona)
- **What happens:** the brand cell is merged over several rows, so the rows below look empty.
- **What to do:** avoid merged cells in trackers. The model fills the brand down meanwhile.

### 8. Languages written six ways
- **What happens:** the translation platform writes French as fr-FR, fr_FR, FR-fr, fr-fr, French (FR) or French. 47 jobs have typos ("Fench (FR)").
- **What it changed:** without a fix, one language appears as six in the report.
- **What to do:** the model maps every spelling to one standard code (Unicode CLDR). A new spelling = one line in `language_alias`;
  typos appear on the Checks page as "Kept: language label not mapped".

### 9. Small ones
- The platform renamed "Completed" to "Delivered" in March 2026: both mean delivered.
- Word counts sometimes have a thousands separator (1,250): read correctly.
- 20 test items ("TEST - please ignore") are left in the SharePoint list: removed by the model; the list owner can delete them.
- Request types typed in mixed case in New York ("Video Edit"): matched without case.

---

**How to check after each refresh:** open the **Checks** page. Rows read must equal rows kept plus rows removed for every source,
and each KPI must show 1 in "Match". A new kind of removed row usually means a source file changed.
