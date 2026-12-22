# UCREW Critical Minerals and Energy Project

Interactive energy assessment results for UCREW's DOE ITAC grant (manufacturing, and mining and mineral processing).

Google Sheet -> GitHub Actions (1st of each month) -> `site_data.json` -> GitHub Pages.

## Updating
Edit the sheet. The site picks up changes on the 1st of the month.
**Need it now?** Actions > **Update dashboard** > **Run workflow**.

After adding reports, open the run's log:
- `FIX`: the site keeps its old numbers until this is corrected in the sheet.
- `CHECK`: published, but compare that row with the report.

## Map area
The map covers Arizona, Colorado, Idaho, Montana, Nevada, New Mexico, Utah and Wyoming. Counties are written "Salt Lake, UT", since some names repeat between states. Use "Other state" for sites elsewhere; they count in the totals but are not on the map.
County shapes and names are in `counties.json` (US Census Bureau boundaries).

## Setup
1. Sheet: Share > General access > **Anyone with the link: Viewer**.
2. Repo: Settings > Secrets and variables > Actions > **New repository secret**, named `SHEET_ID`. The value is the part of the sheet's address between `/d/` and `/edit`.
3. Repo: Settings > Pages > deploy from branch `main`, folder `/ (root)`.
4. Actions > Update dashboard > Run workflow.

No Google Cloud account or service key is needed.

## What is public
The site publishes each recommendation with its site type, county, year and savings. Facility descriptions and report numbers stay in the sheet, which anyone with the link can open, so describe facilities there instead of naming them.
A site can still be recognizable when it is the only one of its type in a county.
Don't commit a copy of the sheet here.

## Changing the KPIs
Edit `config.json`, then run the update.

- **Remove one:** add its key to `hide_kpis`: `kwh`, `fuel`, `co2` or `nox`. For example `"hide_kpis": ["nox"]`.
- **Add one:** add a number column to the Recommendations tab, then describe it in `extra_kpis`. It gets a tile and an option in the "Show" menu, which drives the map and the measure type chart:

```json
"extra_kpis": [
  {"key": "water", "column": "Water savings (gal/yr)", "tile": "gallons of water per year", "menu": "Water savings", "unit": "gal/yr"}
]
```

`column` must match the sheet's header exactly. `key` is any short name not already used on the site. Values are added up, so this doesn't suit percentages or averages.

Site types (Manufacturing, Mining and mineral processing) come from the Track column on Assessments. They are listed in `update_data.py` and `index.html`.

## Emissions
CO2 and NOx come from the UCREW Air Quality Calculator. Paste the number columns of its AR Tracker table into the grey-headed columns of the Recommendations tab. The site shows gas plus the midpoint of electric low and high.
Rows without calculator values are estimated with the backup factors in `config.json` and listed as `CHECK` in the log. When the air quality team updates the calculator's factors, update `config.json` too.

## Implementation
A site counts as followed up when "Implementation survey complete?" is Y on the Assessments tab. The site compares implemented savings with the savings identified at those sites only.

Emissions are net: electricity added by a heat pump counts against the fuel it saves.
Coal goes in "Coal savings (MMBtu/yr)" and diesel in "Diesel savings (gal/yr)", the last two columns. The calculator doesn't cover them, so the updater adds their emissions with the EPA factors in `config.json`. Diesel is converted to MMBtu for the fuel total.
The diesel NOx factor is for large engines without NOx controls, so it overstates savings from newer equipment.

**Outside the Northwest grid region:** the electricity factors in the calculator and `config.json` are for the Northwest (eGRID NWPP, AVERT Northwest). Arizona, New Mexico, Colorado, and parts of Wyoming and Montana are on other grids, so their electricity emissions need different factors.

## Savings
Each recommendation is evaluated on its own, so combined savings can overlap and exceed a site's annual use. "Total identified" includes every recommendation, whatever its status.

## Related
Based on UCREW-UofU/UCREW-IAQ-Schools-Tracker-Website and BERP-Tracker-Website. A design or updater change made in one has to be copied to the others.
