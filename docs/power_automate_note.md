# Power Automate note (nice to have, described, not built)

**Goal:** refresh the semantic model when a source file changes, instead of waiting for the next scheduled slot.

## Flow

1. **Trigger:** SharePoint "When a file is created or modified (properties only)", site = the content operations site,
   library folder = `trackers` (one flow per folder, or one flow with a folder condition).
2. **Condition:** file name ends with `_tracker.xlsx` or `.csv`, and is not an Excel lock file (`~$`).
3. **Delay / debounce:** wait 10 minutes and skip if a refresh already ran in the last 30 minutes (several people save during the day).
4. **Action:** Power BI "Refresh a dataset" (workspace `Content Ops`, semantic model `ContentOps`).
5. **On failure:** post a message to the team channel with the file name and the error.

## Things to check before building it

- Refreshes started outside the schedule also use the refresh resources of the capacity (Microsoft Learn, refresh-scheduled-refresh, read 28 Nov 2026):
  keep the number of daily refreshes reasonable.
- The connection used by the flow needs rights on the workspace (a service account, not a personal one).
- On-demand and API-triggered refreshes do not send the failure e-mails of the schedule (Microsoft Learn, refresh-data): the flow must notify on failure itself (step 5).

Status: not built in this case study (no Microsoft account used).
