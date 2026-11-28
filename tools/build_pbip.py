"""Generate the Power BI project powerbi/ContentOps.pbip (PBIP: TMDL semantic model + PBIR report), the same layout
Power BI Desktop saves in developer mode. All cleaning is done in Power Query (M) from the raw sources in data/sources/.

Parameters (Transform data > Manage parameters):
  SourceMode         Local (files under DataFolder) or SharePoint (same folders in the site's document library)
  DataFolder         <your clone>\\data\\sources\\   (Power Query has no relative paths: set it once)
  SharePointSiteUrl  site URL, not the library URL (example value: Microsoft's demo domain contoso)
  ReportDate         data cut-off, yyyy-MM-dd (in production: today)
Run: python tools/build_pbip.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import uuid
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import FOOT, OUT  # noqa: E402

PBI = ROOT / "powerbi"
M = "ContentOps"
NS = uuid.UUID("2b4f8e71-5c3a-4d0e-8f61-7a9d3c2e1b40")
DATA_FOLDER = os.environ.get("PBI_DATA_FOLDER", r"C:\case-study\data\sources" + "\\")  # neutral default: set it once in Desktop
SP_SITE = "https://contoso.sharepoint.com/sites/ContentOps"
REPORT_DATE = "2026-11-27"
BASE_THEME = PBI / "themes" / "Fluent2-CY26SU10.json"


def uid(*p: str) -> str:
    return str(uuid.uuid5(NS, "/".join(p)))


def q(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


# ============================================================ Power Query (M)
# Every query is commented; step names are plain English. No blank line inside a query (TMDL indentation).
PARAMS = {
    "SourceMode": ('"Local" meta [IsParameterQuery=true, List={"Local", "SharePoint"}, DefaultValue="Local", Type="Text", IsParameterQueryRequired=true]', "Text"),
    "DataFolder": (f'"{DATA_FOLDER}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]', "Text"),
    "SharePointSiteUrl": (f'"{SP_SITE}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]', "Text"),
    "ReportDate": (f'"{REPORT_DATE}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]', "Text"),
}

FUNCTIONS = {
    "fnGetFiles": r'''// Lists the files of one source folder: on disk (SourceMode = "Local") or in the SharePoint site's document library.
// SharePoint.Files takes the SITE url (not the library url); the folder is then found in [Folder Path].
(subfolder as text) as table =>
let
    Files =
        if SourceMode = "SharePoint" then
            Table.SelectRows(SharePoint.Files(SharePointSiteUrl, [ApiVersion = 15]), each Text.Contains([Folder Path], "/" & subfolder & "/"))
        else
            Folder.Files(DataFolder & subfolder),
    // Excel lock files (~$...) appear while someone has a workbook open
    WithoutLockFiles = Table.SelectRows(Files, each not Text.StartsWith([Name], "~$")),
    Result = Table.SelectColumns(WithoutLockFiles, {"Content", "Name", "Folder Path"})
in
    Result''',
    "fnGetFile": r'''// Returns the content of one named file in a source folder.
(subfolder as text, fileName as text) as binary =>
let
    Files = fnGetFiles(subfolder),
    Match = Table.SelectRows(Files, each [Name] = fileName),
    Content = Match{0}[Content]
in
    Content''',
    "fnParseDate": r'''// Real Excel dates arrive as date or datetime. Text dates are read with the format the hub declared for their
// separator in tracker_layout (Amsterdam: dd-MM-yyyy before July 2025, MM/dd/yyyy after). Unreadable -> null.
(value as any, dashFormat as nullable text, slashFormat as nullable text) as nullable date =>
let
    AsText = if value is text then Text.Trim(value) else null,
    Format =
        if AsText = null or AsText = "" then null
        else if Text.Contains(AsText, "/") then slashFormat
        else if Text.Contains(AsText, "-") then dashFormat
        else null,
    Result =
        if value = null then null
        else if value is date then value
        else if value is datetime then Date.From(value)
        else if value is number then Date.From(value)
        else if Format = null then null
        else try Date.FromText(AsText, [Format = Format, Culture = "en-US"]) otherwise null
in
    Result''',
    "fnTitleKey": r'''// Normalised title used to find the same request in two sources: lower case, single spaces, trimmed.
(title as nullable text) as nullable text =>
    if title = null then null
    else Text.Lower(Text.Combine(List.Select(Text.SplitAny(title, " #(tab)#(cr)#(lf)"), each _ <> ""), " "))''',
    "fnCleanTracker": r'''// Cleans ONE hub tracker. The differences between trackers live in the mapping workbook, not in this code:
// tracker_layout (title rows, date formats) and column_map (source column -> standard column).
(content as binary, hub as text) as table =>
let
    Layout = map_layout{[Hub = hub]},
    Workbook = Excel.Workbook(content, false, true),
    Sheet = Workbook{[Item = "Tracker", Kind = "Sheet"]}[Data],
    // 1. drop the title / group rows above the real header, then use the header row as column names
    SkipTitleRows = Table.Skip(Sheet, Layout[HeaderRowsToSkip]),
    PromoteHeader = Table.PromoteHeaders(SkipTitleRows, [PromoteAllScalars = true]),
    // 2. rename this hub's columns to the standard names; columns not in column_map (Owner, late_flag) are not kept
    HubMap = Table.SelectRows(map_column, each [Hub] = hub and [SourceColumn] <> [StandardColumn]),
    Renamed = Table.RenameColumns(PromoteHeader, Table.ToRows(Table.SelectColumns(HubMap, {"SourceColumn", "StandardColumn"})), MissingField.Ignore),
    StandardColumns = Table.SelectColumns(Renamed, {"SourceId", "Title", "RequestType", "Brand", "CreatedDate", "DeliveredDate", "StatusRaw", "Revisions"}, MissingField.UseNull),
    // 3. merged cells: some trackers type the brand once per block
    FillBrandDown = Table.FillDown(StandardColumns, {"Brand"}),
    // 4. dates with the hub's formats, numbers typed as text, ids and labels as text
    ReadDates = Table.TransformColumns(FillBrandDown, {
        {"CreatedDate", each fnParseDate(_, Layout[DashDateFormat], Layout[SlashDateFormat]), type nullable date},
        {"DeliveredDate", each fnParseDate(_, Layout[DashDateFormat], Layout[SlashDateFormat]), type nullable date}}),
    ReadNumbers = Table.TransformColumns(ReadDates, {{"Revisions", each try Int64.From(Number.FromText(Text.Trim(Text.From(_)), "en-US")) otherwise null, Int64.Type}}),
    ReadTexts = Table.TransformColumns(ReadNumbers, {
        {"SourceId", each if _ = null then null else Text.From(_), type nullable text},
        {"Title", each if _ = null then null else Text.From(_), type nullable text},
        {"RequestType", each if _ = null then null else Text.From(_), type nullable text},
        {"Brand", each if _ = null then null else Text.From(_), type nullable text},
        {"StatusRaw", each if _ = null then null else Text.From(_), type nullable text}}),
    // 5. keep every row but say why it is not used (shown on the Checks page)
    AddRowCheck = Table.AddColumn(ReadTexts, "RowCheck", each
        if [Title] = null or Text.Trim([Title]) = "" then "Removed: total or section row"
        else if [CreatedDate] = null then "Removed: unreadable created date"
        else "OK", type text),
    AddHub = Table.AddColumn(AddRowCheck, "HubCode", each hub, type text),
    AddSource = Table.AddColumn(AddHub, "Source", each hub & " tracker", type text)
in
    AddSource''',
}

REFERENCE = {
    "ref_mappings_workbook": r'''// Business-owned mapping workbook: the only file to edit when a source changes (see docs/handover_guide.md)
let
    Source = Excel.Workbook(fnGetFile("reference", "mappings.xlsx"), true, true)
in
    Source''',
    "map_column": r'''let
    Sheet = ref_mappings_workbook{[Item = "column_map", Kind = "Sheet"]}[Data],
    Typed = Table.TransformColumnTypes(Sheet, {{"Hub", type text}, {"SourceColumn", type text}, {"StandardColumn", type text}})
in
    Typed''',
    "map_layout": r'''let
    Sheet = ref_mappings_workbook{[Item = "tracker_layout", Kind = "Sheet"]}[Data],
    Typed = Table.TransformColumnTypes(Sheet, {{"Hub", type text}, {"HeaderRowsToSkip", Int64.Type}, {"DashDateFormat", type text}, {"SlashDateFormat", type text}, {"Notes", type text}})
in
    Typed''',
    "map_status": r'''// Every status spelling found in any source (upper case) -> one of 5 standard statuses
let
    Sheet = ref_mappings_workbook{[Item = "status_map", Kind = "Sheet"]}[Data],
    Typed = Table.TransformColumnTypes(Sheet, {{"StatusKey", type text}, {"Status", type text}})
in
    Typed''',
    "map_language_alias": r'''// Language labels seen in the platform export (upper case, "_" read as "-") -> CLDR locale code
let
    Sheet = ref_mappings_workbook{[Item = "language_alias", Kind = "Sheet"]}[Data],
    Typed = Table.TransformColumnTypes(Sheet, {{"Alias", type text}, {"LocaleCode", type text}})
in
    Typed''',
    "map_languages": r'''let
    Sheet = ref_mappings_workbook{[Item = "languages", Kind = "Sheet"]}[Data],
    Typed = Table.TransformColumnTypes(Sheet, {{"LocaleCode", type text}, {"HandlingHub", type text}})
in
    Typed''',
    "map_hubs": r'''let
    Sheet = ref_mappings_workbook{[Item = "hubs", Kind = "Sheet"]}[Data],
    Typed = Table.TransformColumnTypes(Sheet, {{"HubCode", type text}, {"HubName", type text}, {"Country", type text}, {"HolidayRegion", type text}, {"Sort", Int64.Type}})
in
    Typed''',
    "ref_public_holiday": r'''// PUBLIC DATA: Nager.Date public holidays, national + hub region (see src/fetch_reference.py). Add next year's rows here.
let
    Source = Csv.Document(fnGetFile("reference", "public_holidays.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromoteHeader = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(PromoteHeader, {{"Hub", type text}, {"Date", type date}, {"Name", type text}, {"Scope", type text}}, "en-US")
in
    Typed''',
    "ref_cldr": r'''// PUBLIC DATA: Unicode CLDR locale codes and English names (Unicode License v3)
let
    Source = Csv.Document(fnGetFile("reference", "cldr_locales.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromoteHeader = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(PromoteHeader, {{"LocaleCode", type text}, {"Language", type text}, {"Region", type text}})
in
    Typed''',
    "ref_capacity_workbook": r'''let
    Source = Excel.Workbook(fnGetFile("capacity", "capacity_plan.xlsx"), true, true)
in
    Source''',
    "ref_standards": r'''// Key / value standards (hours per FTE day, QA hours, localisation review rate...)
let
    Sheet = ref_capacity_workbook{[Item = "Standards", Kind = "Sheet"]}[Data],
    Typed = Table.TransformColumnTypes(Sheet, {{"Parameter", type text}, {"Value", type number}, {"Meaning", type text}})
in
    Typed''',
}

STAGING = {
    "stg_work_calendar": r'''// One row per hub and date: working day (Mon-Fri, not a public holiday of the hub) and a running working-day index.
// Working days between two dates = index(end) - index(start).
let
    Holidays = Table.Buffer(ref_public_holiday),
    StartDate = #date(2025, 1, 1),
    EndDate = #date(2026, 12, 31),
    Dates = List.Dates(StartDate, Duration.Days(EndDate - StartDate) + 1, #duration(1, 0, 0, 0)),
    PerHub = List.Transform(map_hubs[HubCode], (hub) =>
        let
            HubHolidays = List.Buffer(Table.SelectRows(Holidays, each [Hub] = hub)[Date]),
            Flags = List.Buffer(List.Transform(Dates, (d) => if Date.DayOfWeek(d, Day.Monday) < 5 and not List.Contains(HubHolidays, d) then 1 else 0)),
            RunningIndex = List.Generate(() => [i = 0, total = Flags{0}], each [i] < List.Count(Flags), each [i = [i] + 1, total = [total] + Flags{[i] + 1}], each [total]),
            WeekStarts = List.Transform(Dates, each Date.StartOfWeek(_, Day.Monday))
        in
            Table.FromColumns({List.Repeat({hub}, List.Count(Dates)), Dates, Flags, RunningIndex, WeekStarts},
                type table [Hub = text, Date = date, IsWorkingDay = Int64.Type, WorkingDayIndex = Int64.Type, WeekStart = date])),
    Calendar = Table.Buffer(Table.Combine(PerHub))
in
    Calendar''',
    "stg_trackers": r'''// Combine by folder: every *_tracker.xlsx in "trackers" goes through fnCleanTracker (a new hub = a new file + mapping rows)
let
    Files = fnGetFiles("trackers"),
    TrackerFiles = Table.SelectRows(Files, each Text.EndsWith([Name], "_tracker.xlsx")),
    AddHub = Table.AddColumn(TrackerFiles, "Hub", each Text.BeforeDelimiter([Name], "_"), type text),
    CleanEachFile = Table.AddColumn(AddHub, "Rows", each fnCleanTracker([Content], [Hub])),
    Combined = Table.Combine(CleanEachFile[Rows])
in
    Combined''',
    "stg_sharepoint": r'''// SharePoint list export (intake form). Rows also typed in a tracker are duplicates: the tracker row is kept.
let
    Source = Csv.Document(fnGetFile("sharepoint", "requests_list_export.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromoteHeader = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    MergeHub = Table.NestedJoin(PromoteHeader, {"Hub"}, map_hubs, {"HubName"}, "HubTable", JoinKind.LeftOuter),
    ExpandHub = Table.ExpandTableColumn(MergeHub, "HubTable", {"HubCode"}),
    Renamed = Table.RenameColumns(ExpandHub, {{"Request type", "RequestType"}, {"Status", "StatusRaw"}, {"Revision rounds", "Revisions"}}),
    AddSourceId = Table.AddColumn(Renamed, "SourceId", each "SP-" & [ID], type text),
    // Created is an ISO timestamp in UTC: the date part is the local working date for every hub (times 07:00-21:00 UTC)
    AddCreated = Table.AddColumn(AddSourceId, "CreatedDate", each Date.FromText(Text.Start([Created], 10), [Format = "yyyy-MM-dd", Culture = "en-US"]), type date),
    AddDelivered = Table.AddColumn(AddCreated, "DeliveredDate", each if [Completed] = null or [Completed] = "" then null else Date.FromText([Completed], [Format = "yyyy-MM-dd", Culture = "en-US"]), type nullable date),
    ReadNumbers = Table.TransformColumns(AddDelivered, {{"Revisions", each try Int64.From(Number.FromText(_, "en-US")) otherwise null, Int64.Type}}),
    // duplicates: same normalised title as a kept tracker row (ids differ between systems)
    AddTitleKey = Table.AddColumn(ReadNumbers, "TitleKey", each fnTitleKey([Title]), type text),
    TrackerKeys = Table.Distinct(Table.SelectColumns(Table.AddColumn(Table.SelectRows(stg_trackers, each [RowCheck] = "OK"), "TitleKey", each fnTitleKey([Title]), type text), {"TitleKey"})),
    FlagTrackerKeys = Table.AddColumn(TrackerKeys, "InTracker", each true, type logical),
    MergeTracker = Table.NestedJoin(AddTitleKey, {"TitleKey"}, FlagTrackerKeys, {"TitleKey"}, "Tracker", JoinKind.LeftOuter),
    ExpandTracker = Table.ExpandTableColumn(MergeTracker, "Tracker", {"InTracker"}),
    AddRowCheck = Table.AddColumn(ExpandTracker, "RowCheck", each
        if Text.StartsWith(Text.Upper([Title]), "TEST") then "Removed: test item"
        else if [InTracker] = true then "Removed: duplicate of a tracker row"
        else "OK", type text),
    AddSource = Table.AddColumn(AddRowCheck, "Source", each "SharePoint list", type text),
    Kept = Table.SelectColumns(AddSource, {"HubCode", "Source", "SourceId", "Title", "Brand", "RequestType", "CreatedDate", "DeliveredDate", "StatusRaw", "Revisions", "RowCheck"})
in
    Kept''',
    "stg_loc": r'''// Translation platform export: labels -> CLDR codes, numbers with separators, timestamps -> dates
let
    Source = Csv.Document(fnGetFile("platform", "localisation_jobs_export.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromoteHeader = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    AddAlias = Table.AddColumn(PromoteHeader, "Alias", each Text.Replace(Text.Upper(Text.Trim([target_lang])), "_", "-"), type text),
    MergeAlias = Table.NestedJoin(AddAlias, {"Alias"}, map_language_alias, {"Alias"}, "AliasTable", JoinKind.LeftOuter),
    ExpandAlias = Table.ExpandTableColumn(MergeAlias, "AliasTable", {"LocaleCode"}),
    AddRowCheck = Table.AddColumn(ExpandAlias, "RowCheck", each if [LocaleCode] = null then "Kept: language label not mapped" else "OK", type text),
    // unknown labels are kept under the CLDR code "und" (undetermined) and listed on the Checks page
    UnknownToUnd = Table.ReplaceValue(AddRowCheck, null, "und", Replacer.ReplaceValue, {"LocaleCode"}),
    AddWords = Table.AddColumn(UnknownToUnd, "WordCount", each Int64.From(Number.FromText(Text.Remove([word_count], {",", " "}), "en-US")), Int64.Type),
    AddCreated = Table.AddColumn(AddWords, "CreatedDate", each Date.FromText(Text.Start([created_at], 10), [Format = "yyyy-MM-dd", Culture = "en-US"]), type date),
    AddDue = Table.AddColumn(AddCreated, "DueDate", each Date.FromText(Text.Start([due_at], 10), [Format = "yyyy-MM-dd", Culture = "en-US"]), type date),
    AddCompleted = Table.AddColumn(AddDue, "CompletedRaw", each if [completed_at] = null or [completed_at] = "" then null else Date.FromText(Text.Start([completed_at], 10), [Format = "yyyy-MM-dd", Culture = "en-US"]), type nullable date),
    AddStatusKey = Table.AddColumn(AddCompleted, "StatusKey", each Text.Upper(Text.Trim([status])), type text),
    MergeStatus = Table.NestedJoin(AddStatusKey, {"StatusKey"}, map_status, {"StatusKey"}, "StatusTable", JoinKind.LeftOuter),
    ExpandStatus = Table.ExpandTableColumn(MergeStatus, "StatusTable", {"Status"}),
    UnmappedStatus = Table.ReplaceValue(ExpandStatus, null, "Unmapped", Replacer.ReplaceValue, {"Status"}),
    Renamed = Table.RenameColumns(UnmappedStatus, {{"job_id", "JobId"}}),
    Kept = Table.SelectColumns(Renamed, {"JobId", "LocaleCode", "WordCount", "CreatedDate", "DueDate", "CompletedRaw", "Status", "RowCheck"})
in
    Kept''',
}

TABLE_M = {
    "fact_request": r'''// One row per real request: trackers + SharePoint list, after cleaning and de-duplication
let
    Columns = {"HubCode", "Source", "SourceId", "Title", "Brand", "RequestType", "CreatedDate", "DeliveredDate", "StatusRaw", "Revisions"},
    Trackers = Table.SelectColumns(Table.SelectRows(stg_trackers, each [RowCheck] = "OK"), Columns),
    SharePoint = Table.SelectColumns(Table.SelectRows(stg_sharepoint, each [RowCheck] = "OK"), Columns),
    Combined = Table.Combine({Trackers, SharePoint}),
    // standard status (status_map) and request type (SLA targets sheet of the capacity plan)
    AddStatusKey = Table.AddColumn(Combined, "StatusKey", each if [StatusRaw] = null then null else Text.Upper(Text.Trim([StatusRaw])), type text),
    MergeStatus = Table.NestedJoin(AddStatusKey, {"StatusKey"}, map_status, {"StatusKey"}, "StatusTable", JoinKind.LeftOuter),
    ExpandStatus = Table.ExpandTableColumn(MergeStatus, "StatusTable", {"Status"}),
    UnmappedStatus = Table.ReplaceValue(ExpandStatus, null, "Unmapped", Replacer.ReplaceValue, {"Status"}),
    AddTypeKey = Table.AddColumn(UnmappedStatus, "RequestTypeKey", each if [RequestType] = null then null else Text.Lower(Text.Trim([RequestType])), type text),
    MergeType = Table.NestedJoin(AddTypeKey, {"RequestTypeKey"}, dim_request_type, {"RequestTypeKey"}, "TypeTable", JoinKind.LeftOuter),
    ExpandType = Table.ExpandTableColumn(MergeType, "TypeTable", {"TeamCode", "SlaWorkingDays", "StandardHours"}),
    // a closing date only means something for delivered or cancelled requests
    AddClosed = Table.AddColumn(ExpandType, "ClosedDate", each if [Status] = "Delivered" or [Status] = "Cancelled" then [DeliveredDate] else null, type nullable date),
    DropRawDate = Table.RenameColumns(Table.RemoveColumns(AddClosed, {"DeliveredDate"}), {{"ClosedDate", "DeliveredDate"}}),
    // working-day index of the created date, the delivery date and the report date, in the hub's calendar
    MergeCreated = Table.NestedJoin(DropRawDate, {"HubCode", "CreatedDate"}, stg_work_calendar, {"Hub", "Date"}, "C1", JoinKind.LeftOuter),
    ExpandCreated = Table.ExpandTableColumn(MergeCreated, "C1", {"WorkingDayIndex"}, {"CreatedIndex"}),
    MergeDelivered = Table.NestedJoin(ExpandCreated, {"HubCode", "DeliveredDate"}, stg_work_calendar, {"Hub", "Date"}, "C2", JoinKind.LeftOuter),
    ExpandDelivered = Table.ExpandTableColumn(MergeDelivered, "C2", {"WorkingDayIndex"}, {"DeliveredIndex"}),
    ReportDay = Date.FromText(ReportDate, [Format = "yyyy-MM-dd", Culture = "en-US"]),
    ReportIndex = Table.RenameColumns(Table.SelectColumns(Table.SelectRows(stg_work_calendar, each [Date] = ReportDay), {"Hub", "WorkingDayIndex"}), {{"WorkingDayIndex", "ReportIndex"}}),
    MergeReport = Table.NestedJoin(ExpandDelivered, {"HubCode"}, ReportIndex, {"Hub"}, "C3", JoinKind.LeftOuter),
    ExpandReport = Table.ExpandTableColumn(MergeReport, "C3", {"ReportIndex"}),
    // KPI columns (definitions in docs/kpi_dictionary.md)
    AddKey = Table.AddColumn(ExpandReport, "RequestKey", each [HubCode] & "|" & [SourceId], type text),
    AddIsDelivered = Table.AddColumn(AddKey, "IsDelivered", each [Status] = "Delivered" and [DeliveredDate] <> null, type logical),
    AddIsCancelled = Table.AddColumn(AddIsDelivered, "IsCancelled", each [Status] = "Cancelled", type logical),
    AddIsOpen = Table.AddColumn(AddIsCancelled, "IsOpen", each List.Contains({"In progress", "On hold", "Not started"}, [Status]), type logical),
    AddCycle = Table.AddColumn(AddIsOpen, "CycleWorkingDays", each if [Status] = "Delivered" then [DeliveredIndex] - [CreatedIndex] else null, Int64.Type),
    AddCalendarDays = Table.AddColumn(AddCycle, "CalendarDays", each if [Status] = "Delivered" and [DeliveredDate] <> null then Duration.Days([DeliveredDate] - [CreatedDate]) else null, Int64.Type),
    AddSlaMet = Table.AddColumn(AddCalendarDays, "SlaMet", each if [Status] = "Delivered" and [CycleWorkingDays] <> null then [CycleWorkingDays] <= [SlaWorkingDays] else null, type nullable logical),
    AddSlaMetCalendar = Table.AddColumn(AddSlaMet, "SlaMetCalendar", each if [CalendarDays] <> null then [CalendarDays] <= [SlaWorkingDays] else null, type nullable logical),
    AddBacklogAge = Table.AddColumn(AddSlaMetCalendar, "BacklogAgeWorkingDays", each if [IsOpen] then [ReportIndex] - [CreatedIndex] else null, Int64.Type),
    AddEffort = Table.AddColumn(AddBacklogAge, "EffortHours", each if [Status] = "Delivered" then [StandardHours] else 0, type number),
    Kept = Table.SelectColumns(AddEffort, {"RequestKey", "HubCode", "Source", "SourceId", "Title", "Brand", "RequestTypeKey", "TeamCode", "CreatedDate", "DeliveredDate", "Status", "Revisions", "SlaWorkingDays", "IsDelivered", "IsCancelled", "IsOpen", "CycleWorkingDays", "CalendarDays", "SlaMet", "SlaMetCalendar", "BacklogAgeWorkingDays", "EffortHours"}),
    Typed = Table.TransformColumnTypes(Kept, {{"Revisions", Int64.Type}, {"SlaWorkingDays", Int64.Type}})
in
    Typed''',
    "fact_loc_job": r'''// One row per localisation job; the handling hub comes from the target language
let
    Source = Table.SelectColumns(stg_loc, {"JobId", "LocaleCode", "WordCount", "CreatedDate", "DueDate", "CompletedRaw", "Status"}),
    MergeLanguage = Table.NestedJoin(Source, {"LocaleCode"}, dim_language, {"LocaleCode"}, "LanguageTable", JoinKind.LeftOuter),
    ExpandLanguage = Table.ExpandTableColumn(MergeLanguage, "LanguageTable", {"HandlingHub"}, {"HubCode"}),
    AddCompleted = Table.AddColumn(ExpandLanguage, "CompletedDate", each if [Status] = "Delivered" then [CompletedRaw] else null, type nullable date),
    MergeCreated = Table.NestedJoin(AddCompleted, {"HubCode", "CreatedDate"}, stg_work_calendar, {"Hub", "Date"}, "C1", JoinKind.LeftOuter),
    ExpandCreated = Table.ExpandTableColumn(MergeCreated, "C1", {"WorkingDayIndex"}, {"CreatedIndex"}),
    MergeCompleted = Table.NestedJoin(ExpandCreated, {"HubCode", "CompletedDate"}, stg_work_calendar, {"Hub", "Date"}, "C2", JoinKind.LeftOuter),
    ExpandCompleted = Table.ExpandTableColumn(MergeCompleted, "C2", {"WorkingDayIndex"}, {"CompletedIndex"}),
    LocBaseHours = ref_standards{[Parameter = "LocBaseHours"]}[Value],
    LocWordsPerHour = ref_standards{[Parameter = "LocWordsPerHour"]}[Value],
    AddIsDelivered = Table.AddColumn(ExpandCompleted, "IsDelivered", each [Status] = "Delivered" and [CompletedDate] <> null, type logical),
    AddOnTime = Table.AddColumn(AddIsDelivered, "OnTime", each if [Status] = "Delivered" and [CompletedDate] <> null then [CompletedDate] <= [DueDate] else null, type nullable logical),
    AddTurnaround = Table.AddColumn(AddOnTime, "TurnaroundWorkingDays", each if [Status] = "Delivered" then [CompletedIndex] - [CreatedIndex] else null, Int64.Type),
    AddEffort = Table.AddColumn(AddTurnaround, "EffortHours", each if [Status] = "Delivered" then LocBaseHours + [WordCount] / LocWordsPerHour else 0, type number),
    Kept = Table.SelectColumns(AddEffort, {"JobId", "HubCode", "LocaleCode", "WordCount", "CreatedDate", "DueDate", "CompletedDate", "Status", "IsDelivered", "OnTime", "TurnaroundWorkingDays", "EffortHours"})
in
    Kept''',
    "fact_capacity": r'''// Hub x team x week: available hours from the plan (wide sheets unpivoted) and workload in standard hours
let
    FteWide = ref_capacity_workbook{[Item = "FTE", Kind = "Sheet"]}[Data],
    FteLong = Table.UnpivotOtherColumns(FteWide, {"Hub", "Team"}, "Week", "FTE"),
    LeaveWide = ref_capacity_workbook{[Item = "Leave days", Kind = "Sheet"]}[Data],
    LeaveLong = Table.UnpivotOtherColumns(LeaveWide, {"Hub", "Team"}, "Week", "LeaveDays"),
    Plan = Table.ExpandTableColumn(Table.NestedJoin(FteLong, {"Hub", "Team", "Week"}, LeaveLong, {"Hub", "Team", "Week"}, "LeaveTable", JoinKind.Inner), "LeaveTable", {"LeaveDays"}),
    Typed = Table.TransformColumns(Plan, {{"Week", each Date.FromText(Text.From(_), [Format = "yyyy-MM-dd", Culture = "en-US"]), type date}, {"FTE", each Number.From(_), type number}, {"LeaveDays", each Number.From(_), type number}}),
    ReportDay = Date.FromText(ReportDate, [Format = "yyyy-MM-dd", Culture = "en-US"]),
    UpToReportDate = Table.SelectRows(Typed, each [Week] <= ReportDay),
    // working days of each hub and week (public holidays removed)
    WeekDays = Table.Group(stg_work_calendar, {"Hub", "WeekStart"}, {{"WorkingDays", each List.Sum([IsWorkingDay]), Int64.Type}}),
    MergeDays = Table.ExpandTableColumn(Table.NestedJoin(UpToReportDate, {"Hub", "Week"}, WeekDays, {"Hub", "WeekStart"}, "DaysTable", JoinKind.LeftOuter), "DaysTable", {"WorkingDays"}),
    NoDays = Table.ReplaceValue(MergeDays, null, 0, Replacer.ReplaceValue, {"WorkingDays"}),
    HoursPerFteDay = ref_standards{[Parameter = "HoursPerFteDay"]}[Value],
    QaHoursPerRequest = ref_standards{[Parameter = "QaHoursPerRequest"]}[Value],
    AddAvailable = Table.AddColumn(NoDays, "AvailableHours", each ([FTE] * [WorkingDays] - [LeaveDays]) * HoursPerFteDay, type number),
    // workload = standard hours of the work delivered that week (production team, QA, localisation)
    Delivered = Table.AddColumn(Table.SelectRows(fact_request, each [IsDelivered] = true), "WeekStart", each Date.StartOfWeek([DeliveredDate], Day.Monday), type date),
    Production = Table.Group(Delivered, {"HubCode", "TeamCode", "WeekStart"}, {{"Hours", each List.Sum([EffortHours]), type number}}),
    QA = Table.AddColumn(Table.Group(Delivered, {"HubCode", "WeekStart"}, {{"Hours", each Table.RowCount(_) * QaHoursPerRequest, type number}}), "TeamCode", each "QA", type text),
    LocDelivered = Table.AddColumn(Table.SelectRows(fact_loc_job, each [IsDelivered] = true and [HubCode] <> null), "WeekStart", each Date.StartOfWeek([CompletedDate], Day.Monday), type date),
    Localisation = Table.AddColumn(Table.Group(LocDelivered, {"HubCode", "WeekStart"}, {{"Hours", each List.Sum([EffortHours]), type number}}), "TeamCode", each "Localisation", type text),
    Workload = Table.Group(Table.Combine({Production, QA, Localisation}), {"HubCode", "TeamCode", "WeekStart"}, {{"WorkloadHours", each List.Sum([Hours]), type number}}),
    MergeWorkload = Table.ExpandTableColumn(Table.NestedJoin(AddAvailable, {"Hub", "Team", "Week"}, Workload, {"HubCode", "TeamCode", "WeekStart"}, "WorkTable", JoinKind.LeftOuter), "WorkTable", {"WorkloadHours"}),
    NoWork = Table.ReplaceValue(MergeWorkload, null, 0, Replacer.ReplaceValue, {"WorkloadHours"}),
    Renamed = Table.RenameColumns(NoWork, {{"Hub", "HubCode"}, {"Team", "TeamCode"}, {"Week", "WeekStart"}}),
    Kept = Table.SelectColumns(Renamed, {"HubCode", "TeamCode", "WeekStart", "FTE", "LeaveDays", "WorkingDays", "AvailableHours", "WorkloadHours"}),
    Typed2 = Table.TransformColumnTypes(Kept, {{"HubCode", type text}, {"TeamCode", type text}, {"WorkloadHours", type number}, {"WorkingDays", Int64.Type}})
in
    Typed2''',
    "dim_date": r'''// Date table with a working-day flag per hub (public holidays of the hub removed)
let
    StartDate = #date(2024, 12, 30),
    EndDate = #date(2026, 12, 31),
    Dates = Table.FromList(List.Dates(StartDate, Duration.Days(EndDate - StartDate) + 1, #duration(1, 0, 0, 0)), Splitter.SplitByNothing(), type table [Date = date]),
    AddYear = Table.AddColumn(Dates, "Year", each Date.Year([Date]), Int64.Type),
    AddMonthNumber = Table.AddColumn(AddYear, "MonthNumber", each Date.Month([Date]), Int64.Type),
    AddMonth = Table.AddColumn(AddMonthNumber, "Month", each Date.ToText([Date], [Format = "MMM", Culture = "en-US"]), type text),
    AddYearMonth = Table.AddColumn(AddMonth, "YearMonth", each Date.ToText([Date], [Format = "yyyy-MM", Culture = "en-US"]), type text),
    AddYearMonthNumber = Table.AddColumn(AddYearMonth, "YearMonthNumber", each Date.Year([Date]) * 100 + Date.Month([Date]), Int64.Type),
    AddYearQuarter = Table.AddColumn(AddYearMonthNumber, "YearQuarter", each Text.From(Date.Year([Date])) & "-Q" & Text.From(Date.QuarterOfYear([Date])), type text),
    AddWeekStart = Table.AddColumn(AddYearQuarter, "WeekStart", each Date.StartOfWeek([Date], Day.Monday), type date),
    Flags = Table.Pivot(Table.SelectColumns(stg_work_calendar, {"Hub", "Date", "IsWorkingDay"}), map_hubs[HubCode], "Hub", "IsWorkingDay", List.Sum),
    RenamedFlags = Table.RenameColumns(Flags, List.Transform(map_hubs[HubCode], each {_, "WorkingDay " & _})),
    MergeFlags = Table.NestedJoin(AddWeekStart, {"Date"}, RenamedFlags, {"Date"}, "FlagTable", JoinKind.LeftOuter),
    ExpandFlags = Table.ExpandTableColumn(MergeFlags, "FlagTable", List.Transform(map_hubs[HubCode], each "WorkingDay " & _)),
    NoFlag = Table.ReplaceValue(ExpandFlags, null, 0, Replacer.ReplaceValue, List.Transform(map_hubs[HubCode], each "WorkingDay " & _)),
    Typed = Table.TransformColumnTypes(NoFlag, List.Transform(map_hubs[HubCode], each {"WorkingDay " & _, Int64.Type}))
in
    Typed''',
    "dim_hub": r'''let
    Source = map_hubs
in
    Source''',
    "dim_team": r'''// Teams as planned in the capacity workbook
let
    Teams = Table.Distinct(Table.SelectColumns(ref_capacity_workbook{[Item = "FTE", Kind = "Sheet"]}[Data], {"Team"})),
    Renamed = Table.RenameColumns(Teams, {{"Team", "TeamCode"}}),
    Typed = Table.TransformColumnTypes(Renamed, {{"TeamCode", type text}})
in
    Typed''',
    "dim_request_type": r'''// Request types with their SLA (working days), on-time target and standard hours (capacity plan, sheet "SLA targets")
let
    Sheet = ref_capacity_workbook{[Item = "SLA targets", Kind = "Sheet"]}[Data],
    Renamed = Table.RenameColumns(Sheet, {{"Request type", "RequestType"}, {"Team", "TeamCode"}, {"SLA (working days)", "SlaWorkingDays"}, {"On-time target", "OnTimeTarget"}, {"Standard hours", "StandardHours"}}),
    AddKey = Table.AddColumn(Renamed, "RequestTypeKey", each Text.Lower(Text.Trim([RequestType])), type text),
    Typed = Table.TransformColumnTypes(AddKey, {{"RequestType", type text}, {"TeamCode", type text}, {"SlaWorkingDays", Int64.Type}, {"OnTimeTarget", type number}, {"StandardHours", type number}})
in
    Typed''',
    "dim_language": r'''// Target languages: CLDR code and English names (PUBLIC DATA) + the hub that handles each language
let
    MergeHub = Table.NestedJoin(ref_cldr, {"LocaleCode"}, map_languages, {"LocaleCode"}, "HubTable", JoinKind.LeftOuter),
    ExpandHub = Table.ExpandTableColumn(MergeHub, "HubTable", {"HandlingHub"}),
    AddName = Table.AddColumn(ExpandHub, "LanguageName", each if [LocaleCode] = "und" then "Unmapped label" else [Language] & " (" & [Region] & ")", type text),
    Kept = Table.SelectColumns(AddName, {"LocaleCode", "Language", "Region", "LanguageName", "HandlingHub"})
in
    Kept''',
    "dim_status": r'''// Standard statuses (every source spelling is mapped to one of them in status_map)
let
    Source = #table(type table [Status = text, StatusGroup = text, Sort = Int64.Type], {
        {"Delivered", "Closed", 1}, {"Cancelled", "Closed", 2}, {"In progress", "Open", 3},
        {"On hold", "Open", 4}, {"Not started", "Open", 5}, {"Unmapped", "Check", 6}})
in
    Source''',
    "Checks": r'''// Control totals: rows read per source and what happened to them
let
    Trackers = Table.Group(stg_trackers, {"Source", "RowCheck"}, {{"Rows", each Table.RowCount(_), Int64.Type}}),
    SharePoint = Table.Group(stg_sharepoint, {"Source", "RowCheck"}, {{"Rows", each Table.RowCount(_), Int64.Type}}),
    Platform = Table.Group(Table.AddColumn(stg_loc, "Source", each "Localisation platform", type text), {"Source", "RowCheck"}, {{"Rows", each Table.RowCount(_), Int64.Type}}),
    Combined = Table.Combine({Trackers, SharePoint, Platform})
in
    Combined''',
    "ref_expected": r'''// Independent SQL recalculation (sql/04_kpis.sql): the Checks page compares each KPI with it
let
    Source = Csv.Document(fnGetFile("reference", "expected_values.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromoteHeader = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(PromoteHeader, {{"kpi_id", type text}, {"scope", type text}, {"value", type number}, {"unit", type text}}, "en-US"),
    TotalOnly = Table.SelectRows(Typed, each [scope] = "Total")
in
    TotalOnly''',
}

# ============================================================ DAX measures: name, expression, format, folder, description
D = "fact_request[IsDelivered] = TRUE ()"
MEASURES = [
    ("Requests Delivered", f"CALCULATE ( COUNTROWS ( fact_request ), {D} )", "#,0", "1 Service levels", "Requests delivered (cancellations excluded), by delivery date."),
    ("Requests Met SLA", f"CALCULATE ( COUNTROWS ( fact_request ), {D}, fact_request[SlaMet] = TRUE () )", "#,0", "1 Service levels", "Delivered requests whose cycle time in working days is within the SLA of their type."),
    ("SLA Met %", "DIVIDE ( [Requests Met SLA], [Requests Delivered] )", "0.0%", "1 Service levels", "Share of delivered requests within SLA, in working days of the hub (public holidays excluded). Agreed rule (KPI workshop)."),
    ("SLA Met % (calendar days)", f"DIVIDE ( CALCULATE ( COUNTROWS ( fact_request ), {D}, fact_request[SlaMetCalendar] = TRUE () ), [Requests Delivered] )", "0.0%", "1 Service levels", "Former rule, calendar days: shown only to explain the change."),
    ("SLA Target %", f"DIVIDE ( CALCULATE ( SUMX ( fact_request, RELATED ( dim_request_type[OnTimeTarget] ) ), {D} ), [Requests Delivered] )", "0.0%", "1 Service levels", "On-time target of each request type, weighted by delivered requests."),
    ("SLA Gap to Target", "[SLA Met %] - [SLA Target %]", "+0.0%;-0.0%;0.0%", "1 Service levels", "SLA met minus target, in percentage points."),
    ("SLA Met % YTD", "CALCULATE ( [SLA Met %], DATESYTD ( dim_date[Date] ) )", "0.0%", "1 Service levels", "SLA met, year to date."),
    ("Cycle Time Median (wd)", f"CALCULATE ( MEDIAN ( fact_request[CycleWorkingDays] ), {D} )", "0.0", "2 Flow", "Median working days from logged to delivered."),
    ("Cycle Time P85 (wd)", f"CALCULATE ( PERCENTILE.INC ( fact_request[CycleWorkingDays], 0.85 ), {D} )", "0.0", "2 Flow", "85th percentile of the cycle time: 85 % of requests are delivered within this many working days."),
    ("Requests Created", "CALCULATE ( COUNTROWS ( fact_request ), USERELATIONSHIP ( fact_request[CreatedDate], dim_date[Date] ) )", "#,0", "2 Flow", "Requests logged, by logged date (intake)."),
    ("Throughput Previous Month", "CALCULATE ( [Requests Delivered], PREVIOUSMONTH ( dim_date[Date] ) )", "#,0", "2 Flow", "Requests delivered in the previous month."),
    ("Throughput MoM %", "DIVIDE ( [Requests Delivered] - [Throughput Previous Month], [Throughput Previous Month] )", "+0.0%;-0.0%;0.0%", "2 Flow", "Month-on-month change of throughput."),
    ("Throughput YTD", "CALCULATE ( [Requests Delivered], DATESYTD ( dim_date[Date] ) )", "#,0", "2 Flow", "Requests delivered, year to date."),
    ("Throughput 4-week avg", "VAR LastDay = MIN ( MAX ( dim_date[Date] ), CALCULATE ( MAX ( fact_request[DeliveredDate] ), REMOVEFILTERS () ) ) RETURN DIVIDE ( CALCULATE ( [Requests Delivered], DATESINPERIOD ( dim_date[Date], LastDay, -28, DAY ) ), 4 )", "#,0.0", "2 Flow", "Average requests delivered per week over the last 4 weeks (ends on the last day with data)."),
    ("Open Requests", "CALCULATE ( COUNTROWS ( fact_request ), fact_request[IsOpen] = TRUE (), REMOVEFILTERS ( dim_date ) )", "#,0", "2 Flow", "Work in progress at the report date (in progress, on hold, not started)."),
    ("Backlog Age Median (wd)", "CALCULATE ( MEDIAN ( fact_request[BacklogAgeWorkingDays] ), fact_request[IsOpen] = TRUE (), REMOVEFILTERS ( dim_date ) )", "0.0", "2 Flow", "Median age of open requests at the report date, in working days."),
    ("Open Past SLA %", "DIVIDE ( CALCULATE ( COUNTROWS ( FILTER ( fact_request, fact_request[BacklogAgeWorkingDays] > fact_request[SlaWorkingDays] ) ), fact_request[IsOpen] = TRUE (), REMOVEFILTERS ( dim_date ) ), [Open Requests] )", "0.0%", "2 Flow", "Open requests already older than their SLA."),
    ("Rework Rate %", f"DIVIDE ( CALCULATE ( COUNTROWS ( fact_request ), {D}, fact_request[Revisions] >= 2 ), CALCULATE ( COUNTROWS ( fact_request ), {D}, NOT ISBLANK ( fact_request[Revisions] ) ) )", "0.0%", "2 Flow", "Delivered requests with 2 revision rounds or more (rows with a revision count)."),
    ("Available Hours", "SUM ( fact_capacity[AvailableHours] )", "#,0", "3 Capacity", "(FTE x working days - planned leave days) x hours per FTE day. Groups of 5 people or more."),
    ("Workload Hours", "SUM ( fact_capacity[WorkloadHours] )", "#,0", "3 Capacity", "Standard hours of the work delivered (production, QA, localisation review), booked in the week of delivery."),
    ("Capacity Utilisation %", "DIVIDE ( [Workload Hours], [Available Hours] )", "0%", "3 Capacity", "Workload / available hours. Above 100 % = more work than planned capacity."),
    ("Loc Jobs Delivered", "CALCULATE ( COUNTROWS ( fact_loc_job ), fact_loc_job[IsDelivered] = TRUE () )", "#,0", "4 Localisation", "Localisation jobs delivered, by completion date."),
    ("Loc On Time %", "DIVIDE ( CALCULATE ( COUNTROWS ( fact_loc_job ), fact_loc_job[IsDelivered] = TRUE (), fact_loc_job[OnTime] = TRUE () ), [Loc Jobs Delivered] )", "0.0%", "4 Localisation", "Jobs delivered on or before the platform due date."),
    ("Loc Turnaround Median (wd)", "CALCULATE ( MEDIAN ( fact_loc_job[TurnaroundWorkingDays] ), fact_loc_job[IsDelivered] = TRUE () )", "0.0", "4 Localisation", "Median working days from job creation to delivery, in the handling hub's calendar."),
    ("Words Localised", "CALCULATE ( SUM ( fact_loc_job[WordCount] ), fact_loc_job[IsDelivered] = TRUE () )", "#,0", "4 Localisation", "Source words of delivered jobs."),
    ("Rows Read", "SUM ( Checks[Rows] )", "#,0", "5 Checks", "Rows read from the sources."),
    ("Rows Removed", "CALCULATE ( SUM ( Checks[Rows] ), LEFT ( Checks[RowCheck], 7 ) = \"Removed\" )", "#,0", "5 Checks", "Rows not used (total and title rows, test items, duplicates)."),
    ("Duplicates Removed", "CALCULATE ( SUM ( Checks[Rows] ), Checks[RowCheck] = \"Removed: duplicate of a tracker row\" )", "#,0", "5 Checks", "SharePoint rows already present in a tracker."),
    ("Unmapped Labels", "CALCULATE ( SUM ( Checks[Rows] ), Checks[RowCheck] = \"Kept: language label not mapped\" )", "#,0", "5 Checks", "Jobs whose language label is not in language_alias (kept as und): add the label to the mapping workbook."),
]
PBI_VALUE = {  # kpi_id in expected_values.csv -> measure
    "REQ_DELIVERED": "Requests Delivered", "SLA_MET_PCT": "SLA Met %", "SLA_MET_CAL_PCT": "SLA Met % (calendar days)",
    "SLA_TARGET_PCT": "SLA Target %", "SLA_GAP_PTS": "SLA Gap to Target", "CYCLE_MEDIAN_WD": "Cycle Time Median (wd)",
    "CYCLE_P85_WD": "Cycle Time P85 (wd)", "REWORK_PCT": "Rework Rate %", "REQ_CREATED": "Requests Created", "WIP": "Open Requests",
    "BACKLOG_AGE_MEDIAN_WD": "Backlog Age Median (wd)", "OPEN_PAST_SLA_PCT": "Open Past SLA %", "AVAILABLE_HOURS": "Available Hours",
    "WORKLOAD_HOURS": "Workload Hours", "UTILISATION_PCT": "Capacity Utilisation %", "LOC_JOBS_DELIVERED": "Loc Jobs Delivered",
    "LOC_ON_TIME_PCT": "Loc On Time %", "LOC_TAT_MEDIAN_WD": "Loc Turnaround Median (wd)", "WORDS_LOCALISED": "Words Localised",
    "DUPLICATES_REMOVED": "Duplicates Removed", "ROWS_REMOVED": "Rows Removed", "UNMAPPED_LABELS": "Unmapped Labels",
}
sw = ", ".join(f'"{k}", [{v}]' for k, v in PBI_VALUE.items())
MEASURES += [
    ("Power BI Value", f"SWITCH ( SELECTEDVALUE ( ref_expected[kpi_id] ), {sw} )", "#,0.0000", "5 Checks", "The report's own value of the KPI named on the row (whole period, no filter)."),
    ("SQL Value", "SUM ( ref_expected[value] )", "#,0.0000", "5 Checks", "Same KPI recalculated independently in SQL (sql/04_kpis.sql)."),
    ("KPI Matches SQL", "VAR Pbi = [Power BI Value] VAR Sql = [SQL Value] VAR Tolerance = IF ( SELECTEDVALUE ( ref_expected[unit] ) = \"ratio\", 0.0001, 0.01 ) RETURN IF ( HASONEVALUE ( ref_expected[kpi_id] ), IF ( NOT ISBLANK ( Pbi ) && ABS ( Pbi - Sql ) <= Tolerance, 1, 0 ) )", "0", "5 Checks", "1 when Power BI and SQL agree (0.0001 for ratios, 0.01 otherwise)."),
    ("KPIs Matching SQL", "SUMX ( VALUES ( ref_expected[kpi_id] ), [KPI Matches SQL] )", "#,0", "5 Checks", "Number of KPIs where Power BI equals the SQL reference."),
    ("KPIs Checked", "DISTINCTCOUNT ( ref_expected[kpi_id] )", "#,0", "5 Checks", "KPIs compared with the SQL reference."),
]

# ============================================================ TMDL writers
TYPES = {"date": "dateTime", "int": "int64", "num": "double", "text": "string", "bool": "boolean"}


def tmdl_table(name: str, cols: list[tuple], source: str, measures=(), hidden=False, data_category=None, group=None) -> str:
    t = [f"table {q(name)}", f"\tlineageTag: {uid(name)}"]
    if data_category:
        t.append(f"\tdataCategory: {data_category}")
    if hidden:
        t.append("\tisHidden")
    t.append("")
    for m_name, expr, fmt, folder, desc in measures:
        t += [f"\t/// {desc}", f"\tmeasure {q(m_name)} = {expr}", f"\t\tformatString: {fmt}", f"\t\tdisplayFolder: {folder}",
              f"\t\tlineageTag: {uid(name, m_name)}", ""]
    for c, kind, p in cols:
        t += [f"\tcolumn {q(c)}", f"\t\tdataType: {TYPES[kind]}"]
        if p.get("hidden"):
            t.append("\t\tisHidden")
        if p.get("key"):
            t.append("\t\tisKey")
        if p.get("fmt") or kind == "date":
            t.append(f"\t\tformatString: {p.get('fmt', 'yyyy-mm-dd')}")
        t += [f"\t\tsummarizeBy: none", f"\t\tlineageTag: {uid(name, c)}", f"\t\tsourceColumn: {c}"]
        if p.get("sort"):
            t.append(f"\t\tsortByColumn: {q(p['sort'])}")
        if p.get("desc"):
            t.insert(len(t) - (6 if not p.get("sort") else 7), f"\t/// {p['desc']}")
        if kind == "date":
            t += ["", "\t\tannotation UnderlyingDateTimeDataType = Date"]
        t.append("")
    t += [f"\tpartition {q(name)} = m", "\t\tmode: import"]
    if group:
        t.append(f"\t\tqueryGroup: {q(group)}")
    t.append("\t\tsource =")
    t += ["\t\t\t\t" + line for line in source.strip().splitlines()]
    t.append("")
    return "\n".join(t) + "\n"


def expression(name: str, body: str, result: str, group: str) -> str:
    lines = body.strip().splitlines()
    if len(lines) == 1:
        out = [f"expression {q(name)} = {lines[0]}"]
    else:
        out = [f"expression {q(name)} ="] + ["\t\t" + ln for ln in lines]
    return "\n".join(out + [f"\tlineageTag: {uid('expr', name)}", f"\tqueryGroup: {q(group)}", "",
                            f"\tannotation PBI_ResultType = {result}", "", ""])


H = {"hidden": True}
COLS = {
    "fact_request": [("RequestKey", "text", H), ("HubCode", "text", H), ("Source", "text", {}), ("SourceId", "text", H), ("Title", "text", {}),
                     ("Brand", "text", {}), ("RequestTypeKey", "text", H), ("TeamCode", "text", H), ("CreatedDate", "date", {}),
                     ("DeliveredDate", "date", {}), ("Status", "text", H), ("Revisions", "int", H), ("SlaWorkingDays", "int", H),
                     ("IsDelivered", "bool", H), ("IsCancelled", "bool", H), ("IsOpen", "bool", H), ("CycleWorkingDays", "int", H),
                     ("CalendarDays", "int", H), ("SlaMet", "bool", H), ("SlaMetCalendar", "bool", H), ("BacklogAgeWorkingDays", "int", H),
                     ("EffortHours", "num", H)],
    "fact_loc_job": [("JobId", "text", H), ("HubCode", "text", H), ("LocaleCode", "text", H), ("WordCount", "int", H), ("CreatedDate", "date", {}),
                     ("DueDate", "date", {}), ("CompletedDate", "date", {}), ("Status", "text", H), ("IsDelivered", "bool", H),
                     ("OnTime", "bool", H), ("TurnaroundWorkingDays", "int", H), ("EffortHours", "num", H)],
    "fact_capacity": [("HubCode", "text", H), ("TeamCode", "text", H), ("WeekStart", "date", {}), ("FTE", "num", {"fmt": "0.0", **H}),
                      ("LeaveDays", "num", H), ("WorkingDays", "int", H), ("AvailableHours", "num", H), ("WorkloadHours", "num", H)],
    "dim_date": [("Date", "date", {"key": True}), ("Year", "int", {}), ("MonthNumber", "int", H), ("Month", "text", {"sort": "MonthNumber"}),
                 ("YearMonth", "text", {"sort": "YearMonthNumber"}), ("YearMonthNumber", "int", H), ("YearQuarter", "text", {}),
                 ("WeekStart", "date", {})] + [(f"WorkingDay {h}", "int", {}) for h in ["AMS", "LON", "BCN", "NYC"]],
    "dim_hub": [("HubCode", "text", {"key": True}), ("HubName", "text", {"sort": "Sort"}), ("Country", "text", {}),
                ("HolidayRegion", "text", {}), ("Sort", "int", H)],
    "dim_team": [("TeamCode", "text", {"key": True})],
    "dim_request_type": [("RequestType", "text", {}), ("TeamCode", "text", H), ("SlaWorkingDays", "int", {}), ("OnTimeTarget", "num", {"fmt": "0%"}),
                         ("StandardHours", "num", {"fmt": "0.00"}), ("RequestTypeKey", "text", {"key": True, **H})],
    "dim_language": [("LocaleCode", "text", {"key": True}), ("Language", "text", {}), ("Region", "text", {}), ("LanguageName", "text", {}),
                     ("HandlingHub", "text", {})],
    "dim_status": [("Status", "text", {"key": True, "sort": "Sort"}), ("StatusGroup", "text", {}), ("Sort", "int", H)],
    "Checks": [("Source", "text", {}), ("RowCheck", "text", {}), ("Rows", "int", H)],
    "ref_expected": [("kpi_id", "text", {}), ("scope", "text", H), ("value", "num", H), ("unit", "text", {})],
}
RELS = [("fact_request.DeliveredDate", "dim_date.Date", True), ("fact_request.CreatedDate", "dim_date.Date", False),
        ("fact_request.HubCode", "dim_hub.HubCode", True), ("fact_request.TeamCode", "dim_team.TeamCode", True),
        ("fact_request.RequestTypeKey", "dim_request_type.RequestTypeKey", True), ("fact_request.Status", "dim_status.Status", True),
        ("fact_loc_job.CompletedDate", "dim_date.Date", True), ("fact_loc_job.HubCode", "dim_hub.HubCode", True),
        ("fact_loc_job.LocaleCode", "dim_language.LocaleCode", True), ("fact_loc_job.Status", "dim_status.Status", True),
        ("fact_capacity.WeekStart", "dim_date.Date", True), ("fact_capacity.HubCode", "dim_hub.HubCode", True),
        ("fact_capacity.TeamCode", "dim_team.TeamCode", True)]
GROUPS = ["1 Parameters", "2 Functions", "3 Reference", "4 Staging", "5 Model"]


def write_model() -> None:
    sm = PBI / f"{M}.SemanticModel"
    if sm.exists():
        shutil.rmtree(sm)
    d = sm / "definition"
    (d / "tables").mkdir(parents=True)
    (d / "roles").mkdir()
    (sm / ".platform").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": M}, "config": {"version": "2.0", "logicalId": uid("sm")}}, indent=2), encoding="utf-8")
    (sm / "definition.pbism").write_text(json.dumps({"version": "4.2", "settings": {}}, indent=2), encoding="utf-8")
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1606\n", encoding="utf-8")
    tables = list(TABLE_M) + ["_Measures"]
    queries = list(PARAMS) + list(FUNCTIONS) + list(REFERENCE) + list(STAGING) + tables
    roles = [f"Hub Lead {h}" for h in ["AMS", "LON", "BCN", "NYC"]]
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tdiscourageImplicitMeasures",
             "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", ""]
    for i, g in enumerate(GROUPS):
        model += [f"queryGroup {q(g)}", "", f"\tannotation PBI_QueryGroupOrder = {i}", ""]
    model += ["annotation __PBI_TimeIntelligenceEnabled = 0", "", f"annotation PBI_QueryOrder = {json.dumps(queries)}", ""]
    model += [f"ref table {q(t)}" for t in tables] + [""] + [f"ref role {q(r)}" for r in roles] + [""]
    (d / "model.tmdl").write_text("\n".join(model), encoding="utf-8")
    ex = [expression(n, b, r, "1 Parameters") for n, (b, r) in PARAMS.items()]
    ex += [expression(n, b, "Function", "2 Functions") for n, b in FUNCTIONS.items()]
    ex += [expression(n, b, "Table", "3 Reference") for n, b in REFERENCE.items()]
    ex += [expression(n, b, "Table", "4 Staging") for n, b in STAGING.items()]
    (d / "expressions.tmdl").write_text("".join(ex), encoding="utf-8")
    for t, src in TABLE_M.items():
        hidden = t == "ref_expected"
        cat = "Time" if t == "dim_date" else None
        (d / "tables" / f"{t}.tmdl").write_text(tmdl_table(t, COLS[t], src, hidden=hidden, data_category=cat, group="5 Model"), encoding="utf-8")
    (d / "tables" / "_Measures.tmdl").write_text(
        tmdl_table("_Measures", [("_", "text", H)], "#table(type table [_ = text], {})", measures=MEASURES, group="5 Model"), encoding="utf-8")
    rl = []
    for f, to, active in RELS:
        rl.append(f"relationship {uid(f, to)}")
        if not active:
            rl.append("\tisActive: false")
        rl += [f"\tfromColumn: {f.split('.')[0]}.{q(f.split('.')[1])}", f"\ttoColumn: {to.split('.')[0]}.{q(to.split('.')[1])}", ""]
    (d / "relationships.tmdl").write_text("\n".join(rl), encoding="utf-8")
    for r in roles:   # row-level security: a hub lead sees the hub's requests, capacity and localisation jobs
        hub = r.split()[-1]
        (d / "roles" / f"{r}.tmdl").write_text(
            f"role {q(r)}\n\tmodelPermission: read\n\n\ttablePermission dim_hub = dim_hub[HubCode] = \"{hub}\"\n\n"
            f"\tannotation PBI_Id = {uid('role', r).replace('-', '')}\n", encoding="utf-8")


# ============================================================ PBIR report
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
LIT = lambda v: {"expr": {"Literal": {"Value": v}}}  # noqa: E731


def fld(ref: str):
    if ref.startswith("M:"):
        m = ref[2:]
        return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": m}}, f"_Measures.{m}", m
    t, c = ref.split(".", 1)
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}, f"{t}.{c}", c


def visual(name, vtype, pos, roles=None, title=None, text=None, objects=None, alt=None) -> dict:
    x, y, w, h = pos
    v = {"$schema": f"{SCHEMA}/visualContainer/2.4.0/schema.json", "name": name,
         "position": {"x": x, "y": y, "z": 1000 + len(name), "height": h, "width": w, "tabOrder": int(y * 10 + x)},
         "visual": {"visualType": vtype}}
    if roles:
        qs = {}
        for role, refs in roles.items():
            pr = []
            for r in refs:
                label = None
                if "|" in r:
                    r, label = r.split("|", 1)
                f, qr, nq = fld(r)
                p = {"field": f, "queryRef": qr, "nativeQueryRef": nq}
                if label:
                    p["displayName"] = label
                pr.append(p)
            qs[role] = {"projections": pr}
        v["visual"]["query"] = {"queryState": qs}
        v["visual"]["drillFilterOtherVisuals"] = True
    if text is not None:
        paras = [{"textRuns": [{"value": s, "textStyle": {"fontSize": f"{sz}pt", "color": col, **({"fontWeight": "bold"} if b else {})}}]}
                 for s, sz, col, b in text]
        v["visual"]["objects"] = {"general": [{"properties": {"paragraphs": paras}}]}
        v["visual"]["visualContainerObjects"] = {"background": [{"properties": {"show": LIT("false")}}], "border": [{"properties": {"show": LIT("false")}}]}
        return v
    if objects:
        v["visual"]["objects"] = objects
    vco = {}
    if title is not None:
        vco["title"] = [{"properties": {"show": LIT("true"), "text": LIT("'" + title.replace("'", "''") + "'")}}]
    if alt:
        vco["general"] = [{"properties": {"altText": LIT("'" + alt.replace("'", "''") + "'")}}]
    if vco:
        v["visual"]["visualContainerObjects"] = vco
    return v


def write_report(pages: list[dict]) -> None:
    rp = PBI / f"{M}.Report"
    if rp.exists():
        shutil.rmtree(rp)
    d = rp / "definition"
    (d / "pages").mkdir(parents=True)
    (rp / ".platform").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": M}, "config": {"version": "2.0", "logicalId": uid("rp")}}, indent=2), encoding="utf-8")
    (rp / "definition.pbir").write_text(json.dumps({"version": "4.0", "datasetReference": {"byPath": {"path": f"../{M}.SemanticModel"}}}, indent=2), encoding="utf-8")
    (d / "version.json").write_text(json.dumps({"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}, indent=2), encoding="utf-8")
    imp = {"visual": "2.14.0", "report": "3.4.0", "page": "2.3.1"}
    (rp / "StaticResources" / "SharedResources" / "BaseThemes").mkdir(parents=True)
    shutil.copy(BASE_THEME, rp / "StaticResources" / "SharedResources" / "BaseThemes" / BASE_THEME.name)
    (rp / "StaticResources" / "RegisteredResources").mkdir(parents=True)
    shutil.copy(PBI / "theme.json", rp / "StaticResources" / "RegisteredResources" / "ContentOps.json")
    tc = {"baseTheme": {"name": "Fluent2-CY26SU10", "reportVersionAtImport": imp, "type": "SharedResources"},
          "customTheme": {"name": "ContentOps.json", "reportVersionAtImport": imp, "type": "RegisteredResources"}}
    pk = [{"name": "SharedResources", "type": "SharedResources", "items": [{"name": "Fluent2-CY26SU10", "path": "BaseThemes/Fluent2-CY26SU10.json", "type": "BaseTheme"}]},
          {"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": "ContentOps.json", "path": "ContentOps.json", "type": "CustomTheme"}]}]
    (d / "report.json").write_text(json.dumps({
        "$schema": f"{SCHEMA}/report/3.3.0/schema.json", "themeCollection": tc, "resourcePackages": pk,
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}}, indent=2), encoding="utf-8")
    ids = []
    for i, pg in enumerate(pages):
        pid = uid("page", str(i)).replace("-", "")[:20]
        ids.append(pid)
        (d / "pages" / pid / "visuals").mkdir(parents=True)
        (d / "pages" / pid / "page.json").write_text(json.dumps({"$schema": f"{SCHEMA}/page/2.1.0/schema.json", "name": pid, "displayName": pg["name"],
                                                                 "displayOption": "FitToPage", "height": 720, "width": 1280}, indent=2), encoding="utf-8")
        for v in pg["visuals"]:
            (d / "pages" / pid / "visuals" / v["name"]).mkdir()
            (d / "pages" / pid / "visuals" / v["name"] / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")
    (d / "pages" / "pages.json").write_text(json.dumps({"$schema": f"{SCHEMA}/pagesMetadata/1.1.0/schema.json", "pageOrder": ids, "activePageName": ids[0]}, indent=2), encoding="utf-8")
    (PBI / f"{M}.pbip").write_text(json.dumps({"version": "1.0", "artifacts": [{"report": {"path": f"{M}.Report"}}],
                                               "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")


def build_report() -> None:
    R = pd.read_csv(OUT / "reference_values.csv").set_index(["kpi_id", "scope"]).value
    cq = pd.read_csv(OUT / "capacity_quarter.csv")
    bcn = cq[(cq.hub == "BCN") & (cq.team == "Localisation") & (cq.quarter == "2025-Q4")].utilisation.iat[0]
    INK, MUTED = "#0B0B0B", "#52514E"
    TAG = "SIMULATED · PUBLIC DATA (calendars, language codes)"

    def head(title, sub):
        return [visual("title", "textbox", (20, 8, 1000, 40), text=[(title, 17, INK, True)]),
                visual("subtitle", "textbox", (20, 46, 1000, 30), text=[(sub, 10.5, MUTED, False)]),
                visual("tag", "textbox", (1030, 12, 230, 40), text=[(TAG, 8.5, "#9A3B12", True)]),
                visual("footer", "textbox", (20, 688, 1240, 26), text=[(f"Sources: 4 Excel trackers, SharePoint list export, platform export, capacity plan (SIMULATED); Nager.Date, Unicode CLDR (PUBLIC DATA) · {FOOT}", 8, "#898781", False)]),
                visual("slicerHub", "slicer", (1030, 84, 230, 96), {"Values": ["dim_hub.HubName"]}, title="Hub")]

    def kpis(*items):
        w = (1000 - 12 * (len(items) - 1)) / len(items)
        return [visual(f"kpi{i}", "card", (20 + i * (w + 12), 84, w, 96), {"Values": [f"M:{m}"]}, title=t,
                       objects={"labels": [{"properties": {"fontSize": LIT("24D"), "color": {"solid": {"color": LIT("'#0B0B0B'")}}}}],
                                "categoryLabels": [{"properties": {"show": LIT("false")}}]}) for i, (m, t) in enumerate(items)]

    sla, cal = R[("SLA_MET_PCT", "Total")], R[("SLA_MET_CAL_PCT", "Total")]
    pages = [
        {"name": "Service levels", "visuals": head(
            f"{sla:.0%} of requests meet their SLA in working days; the calendar-day rule showed {cal:.0%}",
            "SLA = working days of the hub (public holidays excluded) from logged to delivered, cancellations excluded · agreed in the KPI workshop")
            + kpis(("SLA Met %", "SLA met (working days)"), ("SLA Target %", "Target (weighted)"), ("SLA Gap to Target", "Gap to target"), ("Requests Delivered", "Requests delivered"))
            + [visual("trend", "lineChart", (20, 192, 610, 300), {"Category": ["dim_date.YearMonth"], "Y": ["M:SLA Met %|Working days (agreed rule)", "M:SLA Met % (calendar days)|Calendar days (former rule)"]},
                      title="SLA met by month: working days vs calendar days", alt="Line chart of SLA met by month under both rules"),
               visual("simpson", "clusteredBarChart", (642, 192, 618, 300), {"Category": ["dim_request_type.RequestType"], "Series": ["dim_date.Year"], "Y": ["M:SLA Met %"]},
                      title="SLA met by request type and year: every type is lower in 2026", alt="Bar chart of SLA met by request type, 2025 vs 2026"),
               visual("hubs", "tableEx", (20, 504, 1240, 176), {"Values": ["dim_hub.HubName|Hub", "M:Requests Delivered", "M:SLA Met %", "M:SLA Met % (calendar days)", "M:SLA Gap to Target", "M:SLA Met % YTD"]},
                      title="By hub", alt="Table of service levels by hub")]},
        {"name": "Capacity", "visuals": head(
            f"Barcelona Localisation ran at {bcn:.0%} of capacity in Q4 2025: the only team above 115 %",
            "Utilisation = standard hours of delivered work / available hours (FTE x working days - leave) · teams of 5 people or more, never per person")
            + kpis(("Capacity Utilisation %", "Utilisation"), ("Workload Hours", "Workload (hours)"), ("Available Hours", "Available (hours)"))
            + [visual("matrix", "pivotTable", (20, 192, 610, 488), {"Rows": ["dim_team.TeamCode"], "Columns": ["dim_hub.HubName"], "Values": ["M:Capacity Utilisation %"]},
                      title="Utilisation by team and hub", alt="Matrix of utilisation by team and hub"),
               visual("quarter", "lineChart", (642, 192, 618, 300), {"Category": ["dim_date.YearQuarter"], "Series": ["dim_team.TeamCode"], "Y": ["M:Capacity Utilisation %"]},
                      title="Utilisation by quarter and team (select a hub)", alt="Line chart of utilisation by quarter and team"),
               visual("notes", "textbox", (642, 504, 618, 176), text=[
                   ("How to read it", 11, INK, True),
                   ("Above 100 %: more work than planned hours; the localisation jobs of that hub then arrive late (Localisation page).", 9.5, MUTED, False),
                   ("Late December: fewer requests are delivered because intake stops (holidays, launch freeze); utilisation stays in range. Not a performance drop.", 9.5, MUTED, False),
                   ("Standard hours are planning assumptions (capacity plan, SLA targets sheet), not timesheets.", 9.5, MUTED, False)])]},
        {"name": "Flow", "visuals": head(
            f"{R[('THROUGHPUT_4W_AVG', 'Nov 2026')]:.0f} requests delivered per week; {R[('WIP', 'Total')]:.0f} open requests, half of them older than {R[('BACKLOG_AGE_MEDIAN_WD', 'Total')]:.0f} working days",
            "Throughput by delivery date, intake by logged date (inactive relationship) · open requests at the report date")
            + kpis(("Throughput 4-week avg", "Delivered per week (last 4 weeks)"), ("Cycle Time Median (wd)", "Cycle time, median (wd)"), ("Cycle Time P85 (wd)", "Cycle time, 85th pct (wd)"), ("Open Requests", "Open requests"))
            + [visual("intake", "clusteredColumnChart", (20, 192, 760, 300), {"Category": ["dim_date.YearMonth"], "Y": ["M:Requests Created|Logged", "M:Requests Delivered|Delivered"]},
                      title="Requests logged and delivered by month", alt="Column chart of intake and throughput by month"),
               visual("cycle", "lineChart", (792, 192, 468, 300), {"Category": ["dim_date.YearMonth"], "Y": ["M:Cycle Time Median (wd)|Median", "M:Cycle Time P85 (wd)|85th percentile"]},
                      title="Cycle time (working days)", alt="Line chart of cycle time median and 85th percentile"),
               visual("backlog", "tableEx", (20, 504, 1240, 176), {"Values": ["dim_hub.HubName|Hub", "M:Open Requests", "M:Backlog Age Median (wd)", "M:Open Past SLA %", "M:Rework Rate %", "M:Throughput MoM %"]},
                      title="Backlog and rework by hub", alt="Table of backlog by hub")]},
        {"name": "Localisation", "visuals": head(
            f"{R[('LOC_JOBS_DELIVERED', 'Total')]:,.0f} localisation jobs, {R[('LOC_ON_TIME_PCT', 'Total')]:.0%} on time; Barcelona's 5 languages slipped in Q4 2025",
            "Language labels standardised to CLDR codes (PUBLIC DATA) · on time = delivered on or before the platform due date")
            + kpis(("Loc Jobs Delivered", "Jobs delivered"), ("Loc On Time %", "On time"), ("Loc Turnaround Median (wd)", "Turnaround, median (wd)"), ("Words Localised", "Words"))
            + [visual("byLang", "clusteredBarChart", (20, 192, 610, 488), {"Category": ["dim_language.LanguageName"], "Y": ["M:Loc On Time %"]},
                      title="On time by target language", alt="Bar chart of on-time share by language"),
               visual("byQuarter", "lineChart", (642, 192, 618, 488), {"Category": ["dim_date.YearQuarter"], "Series": ["dim_hub.HubName"], "Y": ["M:Loc On Time %"]},
                      title="On time by quarter and handling hub", alt="Line chart of on-time share by quarter and hub")]},
        {"name": "Checks", "visuals": head(
            "Every row is accounted for, and every KPI equals an independent SQL recalculation",
            "Rows read per source and why some are not used · Power BI value vs SQL reference (sql/04_kpis.sql) for the whole period")
            + kpis(("Rows Read", "Rows read"), ("Rows Removed", "Rows removed"), ("Duplicates Removed", "Duplicates removed"), ("KPIs Matching SQL", "KPIs matching SQL"))
            + [visual("rows", "tableEx", (20, 192, 560, 488), {"Values": ["Checks.Source", "Checks.RowCheck|Row check", "M:Rows Read|Rows"]},
                      title="Control totals by source", alt="Table of rows read, kept and removed by source"),
               visual("expected", "tableEx", (592, 192, 668, 488), {"Values": ["ref_expected.kpi_id|KPI", "ref_expected.unit|Unit", "M:SQL Value", "M:Power BI Value", "M:KPI Matches SQL|Match (1 = yes)"]},
                      title="KPI validation: Power BI vs SQL", alt="Table comparing each KPI with the SQL reference")]},
    ]
    write_report(pages)


if __name__ == "__main__":
    write_model()
    build_report()
    n = sum(1 for _ in PBI.rglob("*") if _.is_file())
    print(f"powerbi/: {n} files ({len(MEASURES)} measures, {len(TABLE_M)} tables, 4 RLS roles)")
