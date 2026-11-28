"""PUBLIC DATA used by the model (reference tables only; the team data are simulated):
  1. Public holidays 2025-2026 for NL, GB, ES, US (Nager.Date API, https://date.nager.at, MIT licence).
     Kept: national days (global = true) + days of the hub's region: England GB-ENG (London), Catalonia ES-CT
     (Barcelona), New York US-NY (New York). Amsterdam: national days only.
  2. Long weekends (Nager.Date), used only to annotate capacity dips.
  3. Unicode CLDR (cldr-json, Unicode License v3): available locales + English language and territory names.
Writes data/sources/reference/public_holidays.csv, long_weekends.csv, cldr_locales.csv. Run: python src/fetch_reference.py
"""
from __future__ import annotations

import json

import pandas as pd

from common import REF, polite_get, save_json

HUB_COUNTRY = {"AMS": ("NL", None), "LON": ("GB", "GB-ENG"), "BCN": ("ES", "ES-CT"), "NYC": ("US", "US-NY")}
CLDR = "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json"
TARGETS = ["nl-NL", "de-DE", "sv-SE", "pl-PL", "fr-FR", "ja-JP", "es-ES", "ca-ES", "it-IT", "pt-PT", "pt-BR", "en-US", "es-MX", "fr-CA"]


def holidays() -> None:
    rows, lw = [], []
    for hub, (cc, region) in HUB_COUNTRY.items():
        for year in (2025, 2026):
            for h in json.loads(polite_get(f"https://date.nager.at/api/v3/PublicHolidays/{year}/{cc}")):
                counties = h.get("counties") or []
                if not (h.get("global") or (region and region in counties)):
                    continue
                if "Public" not in (h.get("types") or ["Public"]):
                    continue
                rows.append({"Hub": hub, "Date": h["date"], "Name": h["name"],
                             "Scope": "National" if h.get("global") else region})
            for w in json.loads(polite_get(f"https://date.nager.at/api/v3/LongWeekend/{year}/{cc}")):
                lw.append({"Hub": hub, "StartDate": w["startDate"], "EndDate": w["endDate"], "DayCount": w["dayCount"]})
    df = pd.DataFrame(rows).drop_duplicates(["Hub", "Date"]).sort_values(["Hub", "Date"])
    df.to_csv(REF / "public_holidays.csv", index=False)
    pd.DataFrame(lw).to_csv(REF / "long_weekends.csv", index=False)
    print("holidays:", df.groupby("Hub").size().to_dict())


def cldr() -> None:
    avail = json.loads(polite_get(f"{CLDR}/cldr-core/availableLocales.json"))["availableLocales"]["full"]
    langs = json.loads(polite_get(f"{CLDR}/cldr-localenames-full/main/en/languages.json"))["main"]["en"]["localeDisplayNames"]["languages"]
    terrs = json.loads(polite_get(f"{CLDR}/cldr-localenames-full/main/en/territories.json"))["main"]["en"]["localeDisplayNames"]["territories"]
    rows = []
    for code in TARGETS + ["und"]:
        lang, _, reg = code.partition("-")
        rows.append({"LocaleCode": code, "Language": langs.get(lang, lang), "Region": terrs.get(reg, "") if reg else "",
                     "InCldrFull": code in avail or lang in avail})
    df = pd.DataFrame(rows)
    df.to_csv(REF / "cldr_locales.csv", index=False)
    save_json("cldr_meta.json", {"available_full": len(avail), "targets_exact": int(sum(c in avail for c in TARGETS)),
                                 "targets_found": int(df.InCldrFull.sum())})
    print(f"CLDR: {len(avail)} locales in 'full'; {sum(c in avail for c in TARGETS)}/14 exact codes, "
          f"{df.InCldrFull.sum()}/{len(df)} found with language fallback")


if __name__ == "__main__":
    REF.mkdir(parents=True, exist_ok=True)
    holidays()
    cldr()
