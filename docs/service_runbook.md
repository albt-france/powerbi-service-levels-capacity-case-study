# Power BI Service runbook (mission M5)

How to publish, refresh and secure `powerbi/ContentOps.pbip` in Power BI Service.

> **Status:** this is a runbook. Nothing was published to Power BI Service in this case study and no Microsoft
> account was used. Rules marked *(Learn)* were read on Microsoft Learn on 28 Nov 2026 (links at the end);
> anything else is a recommendation, and points marked *to confirm* must be checked in the tenant.

## 1. Workspaces

| Workspace | Purpose | Who |
|---|---|---|
| `Content Ops [Dev]` | publish and test changes | analyst (Admin), one hub lead as tester (Contributor) |
| `Content Ops` | production semantic model and report, published as a Power BI app | owner (Admin), backup owner (Member) |

- Publish from Desktop to Dev, run the Checks page, then publish the same PBIP to production.
- The PBIP folder lives in Git: every change to a query, measure or page is a readable diff (TMDL / PBIR text).
- Viewers do not get workspace access: they get the **app** *(Learn: a Viewer can be kept off the workspace by publishing an app to them)*.

## 2. Source parameters

Set in Desktop (Transform data > Manage parameters) or in the Service (semantic model > Settings > Parameters):

| Parameter | Local (development) | Service (production) |
|---|---|---|
| `SourceMode` | `Local` | `SharePoint` |
| `DataFolder` | `<clone>\data\sources\` | not used |
| `SharePointSiteUrl` | not used | the **site** URL, e.g. `https://contoso.sharepoint.com/sites/ContentOps` (example domain) |
| `ReportDate` | `2026-11-27` (case-study cut-off) | today's date (replace by `Date.From(DateTime.LocalNow())` in production) |

In SharePoint mode the model reads the same folders (`trackers`, `sharepoint`, `platform`, `capacity`, `reference`)
from the site's document library with `SharePoint.Files`. The SharePoint folder connector expects the **site URL, not the library or folder URL** *(Learn)*.
Option: read the request list directly with the SharePoint list connector instead of the CSV export (its column names then need their own lines in `column_map`).

## 3. Data source credentials

- Semantic model > Settings > Data source credentials > SharePoint: **OAuth2, organisational account** of a service owner (not a personal account that may leave).
- Privacy level: Organizational.
- Gateway: a gateway is needed only when Power BI cannot reach the source directly *(Learn)*. For SharePoint Online files no on-premises gateway is expected; *to confirm* in the tenant (the page read does not say it explicitly for SharePoint Online).
- Local mode cannot be refreshed in the Service (a local folder would need a gateway): use SharePoint mode in production.

## 4. Scheduled refresh

| Setting | Value |
|---|---|
| Frequency | 2 per day, 07:00 and 13:00, working days (trackers are updated during the day) |
| Time zone | Europe/Amsterdam (slots follow the time zone chosen in the semantic model settings *(Learn)*) |
| Failure notifications | owner + `content-ops-bi` contacts list in "Email these contacts when the refresh fails" *(Learn)* |

Limits *(Learn)*:
- Up to **8** scheduled refreshes per day with Pro (shared capacity), **48** with Premium per user or a Premium / Fabric capacity.
- A refresh on shared capacity must finish in under **2 hours** (5 hours on Premium).
- The schedule is **switched off after 4 consecutive failures** (or an unrecoverable error such as expired credentials): fix the cause, switch the schedule back on, Apply.
- Refresh is **paused after two months** without anyone viewing the reports; a visit or "Refresh now" resumes it.

## 5. When a refresh fails (first checks)

| Symptom | Likely cause | Fix |
|---|---|---|
| "Credentials are invalid / expired" | password change, owner left | re-enter credentials (section 3), switch schedule back on |
| "The key didn't match any rows" in `fnGetFile` | a file was renamed or moved | restore the file name or update the query step |
| A column is missing | a tracker column was renamed | add the new name to `column_map` in `mappings.xlsx` |
| Refresh OK but Checks page shows a new "Removed: unreadable created date" | a hub changed its date format | update `tracker_layout`, or ask the hub to use real dates |
| "Kept: language label not mapped" grows | new spelling in the platform | add it to `language_alias` |

## 6. Access and row-level security

Workspace roles *(Learn)*: **Admin**, **Member**, **Contributor**, **Viewer**. Viewers view and interact; Contributors create and edit content;
Members also publish the app and manage permissions; Admins also manage the workspace and every role.

RLS in the model: four static roles, `Hub Lead AMS`, `Hub Lead LON`, `Hub Lead BCN`, `Hub Lead NYC`, each filtering `dim_hub[HubCode]`.
The filter flows to requests, capacity and localisation jobs (jobs are filtered by the hub that handles the language).

- Assign members in the Service: semantic model > More options > **Security**, by e-mail or security group *(Learn)*. Use one Entra ID security group per hub.
- **RLS applies only to Viewers**: Admin, Member and Contributor can edit the model and see all rows *(Learn)*. Hub leads are therefore app viewers, not workspace members.
- Test with "Test as role" in the Service *(Learn)*, or "View as" in Desktop (query 3 of `tests/dax_validation.dax`).
- Option for later: dynamic RLS with a security table (user principal name -> hub) maintained by the business; not used here to keep the model simple.
- No personal data in the model: owner ids are dropped in Power Query; capacity is shown for groups of 5 people or more.

## 7. Dataflow or Microsoft Fabric (option, half a page)

When a second report needs the same clean tables (requests, jobs, calendar), move the staging queries out of the semantic model:
- **Dataflow Gen2 / Fabric**: copy `fnCleanTracker`, `stg_*` and the reference queries into a dataflow that writes clean tables (a Lakehouse in Fabric);
  the semantic model then imports the clean tables only and its refresh gets shorter.
- Keep the mapping workbook as the single place the business edits.
- Cost and licence (Fabric capacity) to decide with IT; not needed for one report.

## 8. Release checklist

1. Refresh in Desktop, Checks page: rows read = kept + removed; all KPIs "Match = 1".
2. Run `tests/dax_validation.dax` if a measure changed; compare with `data/output/reference_values.csv`.
3. Publish to Dev, test with a hub lead ("Test as role"), then publish to production and update the app.
4. Write the change in the decision log if a definition moved.

## Microsoft Learn pages read (28 Nov 2026)

- https://learn.microsoft.com/en-us/power-bi/connect-data/refresh-scheduled-refresh
- https://learn.microsoft.com/en-us/power-bi/connect-data/refresh-data
- https://learn.microsoft.com/en-us/fabric/security/service-admin-row-level-security
- https://learn.microsoft.com/en-us/power-bi/collaborate-share/service-roles-new-workspaces
- https://learn.microsoft.com/en-us/power-query/connectors/sharepoint-folder
