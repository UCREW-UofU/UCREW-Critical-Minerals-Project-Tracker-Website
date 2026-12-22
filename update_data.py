"""Read the tracking sheet, check it, and write site_data.json for the dashboard.

The sheet is downloaded through its share link, so it must be set to
"Anyone with the link: Viewer". SHEET_ID is the long code in its address.
Facility descriptions and report numbers are not written to the site.

Test with a local copy:  python update_data.py path/to/sheet.xlsx
"""
import io
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime

import openpyxl

COUNTIES = ["Beaver", "Box Elder", "Cache", "Carbon", "Daggett", "Davis", "Duchesne",
            "Emery", "Garfield", "Grand", "Iron", "Juab", "Kane", "Millard", "Morgan",
            "Piute", "Rich", "Salt Lake", "San Juan", "Sanpete", "Sevier", "Summit",
            "Tooele", "Uintah", "Utah", "Wasatch", "Washington", "Wayne", "Weber"]
OUTSIDE = "Outside Utah"  # counted in the totals, not drawn on the map
TRACKS = ["Manufacturing", "Mining and mineral processing"]
STATUSES = ["Identified", "In Progress", "Implemented", "Not implemented"]
SURVEY = "Implementation survey complete?"
SITE_COLS = ["Report number", "Track", "County", "Assessment date", SURVEY]
# Optional; the Air Quality Calculator does not cover these fuels
COAL = "Coal savings (MMBtu/yr)"
DIESEL = "Diesel savings (gal/yr)"
REC_COLS = ["Report number", "Recommendation", "Measure type", "Status", "Gas savings (MMBtu/yr)",
            "Electric savings (kWh/yr)", "Cost savings ($/yr)", "Implementation cost ($)"]
MONEY_COLS = REC_COLS[4:]
# Pasted from the AR Tracker table in the Air Quality Calculator: gas, electric low, electric high (lb/yr)
CO2_COLS = ["Gas Equivalent CO2 Savings (lb/yr)", "Electricity Equivalent CO2 Savings - LOW (lb/year)",
            "Electricity Equivalent CO2 Savings - HIGH (lb/year)"]
NOX_COLS = ["Gas NOx Savings (lb/yr)", "Electricity NOx Savings LOW (lb/yr)",
            "Electricity NOx Savings HIGH (lb/yr)"]


def download():
    sheet_id = os.environ.get("SHEET_ID", "").strip()
    if not sheet_id:
        sys.exit("The SHEET_ID secret is missing.")
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            body = r.read()
    except OSError as e:
        sys.exit(f"Could not download the sheet ({type(e).__name__}). Check SHEET_ID and the share setting.")
    if not body.startswith(b"PK"):
        sys.exit("Google asked for a sign-in. Set the sheet to 'Anyone with the link: Viewer'.")
    return io.BytesIO(body)


def table(wb, tab, required):
    """Return [(row number, {header: value})], skipping empty rows."""
    if tab not in wb.sheetnames:
        sys.exit(f"The '{tab}' tab is missing.")
    rows = wb[tab].iter_rows(values_only=True)
    head = [str(h or "").strip() for h in next(rows, [])]
    missing = [c for c in required if c not in head]
    if missing:
        sys.exit(f"{tab}: missing column(s) {', '.join(missing)}")
    return [(n, dict(zip(head, r))) for n, r in enumerate(rows, 2)
            if any(v is not None and str(v).strip() for v in r)]


def text(v):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def number(v):
    """None if blank, float if a number, ValueError otherwise."""
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[$,\s]", "", text(v))
    return float(s) if s else None


def year(v):
    if isinstance(v, (datetime, date)):
        return v.year
    for f in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text(v), f).year
        except ValueError:
            pass
    return None


def build(wb, cfg):
    fix, check, sites, recs = [], [], {}, []
    f = cfg["factors"]
    counties = {c.lower(): c for c in COUNTIES + [OUTSIDE]}
    tracks = {t.lower(): t for t in TRACKS}
    statuses = {s.lower(): s for s in STATUSES}

    def num(where, r, col):
        try:
            return number(r.get(col))
        except ValueError:
            fix.append(f"{where}: '{col}' is not a number")
            return None

    def pollutant(where, r, cols):
        """Gas value plus the midpoint of electric low and high; None if any is blank."""
        v = []
        for c in cols:
            # Excel shows #VALUE! for negative electric savings; treat it as blank
            v.append(None if text(r.get(c)).startswith("#") else num(where, r, c))
        return None if None in v else v[0] + (v[1] + v[2]) / 2

    for n, r in table(wb, "Assessments", SITE_COLS):
        w, rid = f"Assessments row {n}", text(r["Report number"]).upper()
        c = counties.get(re.sub(r" county$", "", text(r["County"]).lower()))
        y = year(r["Assessment date"])
        if not rid:
            check.append(f"{w}: no report number yet, skipped")
            continue
        if rid in sites:
            fix.append(f"{w}: this report number is already listed above")
        track = tracks.get(text(r["Track"]).lower())
        if not track:
            fix.append(f"{w}: Track must be one of {', '.join(TRACKS)}")
        if not c:
            fix.append(f"{w}: County must be a Utah county or '{OUTSIDE}'")
        if not y or not 2000 <= y <= 2100:
            fix.append(f"{w}: Assessment date is not a date like 9/30/2026")
        survey = text(r[SURVEY]).lower()
        if survey not in ("y", "yes", "n", "no", ""):
            fix.append(f"{w}: '{SURVEY}' must be Y or N")
        sites[rid] = {"track": track, "county": c, "year": y, "row": n, "id": len(sites), "surveyed": survey in ("y", "yes")}

    seen, used = {}, set()
    rec_cols = REC_COLS + CO2_COLS + NOX_COLS + [k["column"] for k in cfg["extra_kpis"]]
    for n, r in table(wb, "Recommendations", rec_cols):
        w, rid = f"Recommendations row {n}", text(r["Report number"]).upper()
        st = statuses.get(text(r["Status"]).lower())
        site = sites.get(rid)
        if site is None:
            fix.append(f"{w}: this report number is not on the Assessments tab")
        if st is None:
            fix.append(f"{w}: Status must be one of {', '.join(STATUSES)}")
        if not text(r["Recommendation"]):
            fix.append(f"{w}: Recommendation is empty")
        kind = text(r["Measure type"])
        if not kind:
            check.append(f"{w}: Measure type is empty, shown as Process and other")
        gas, kwh, cost, impl = (num(w, r, c) for c in MONEY_COLS)
        if cost is None:
            check.append(f"{w}: Cost savings is empty, counted as 0")
        gas, kwh, cost = gas or 0, kwh or 0, cost or 0
        coal, diesel = num(w, r, COAL) or 0, num(w, r, DIESEL) or 0
        more = {}
        for k in cfg["extra_kpis"]:
            v = num(w, r, k["column"])
            if v is not None:
                more[k["key"]] = round(v, 2)
        co2_est = gas * f["gas_co2_lb_per_mmbtu"] + kwh * f["electric_co2_lb_per_kwh"]
        nox_est = gas * f["gas_nox_lb_per_mmbtu"] + kwh * f["electric_nox_lb_per_kwh"]
        co2, nox = pollutant(w, r, CO2_COLS), pollutant(w, r, NOX_COLS)
        if (co2 is None or nox is None) and (gas or kwh):
            check.append(f"{w}: calculator values are missing or incomplete, CO2 and NOx estimated")
        elif co2 is not None and abs(co2 - co2_est) > max(0.15 * abs(co2_est), 2000):
            check.append(f"{w}: CO2 doesn't fit this row's gas and electric savings, check the paste")
        co2 = co2_est if co2 is None else co2
        nox = nox_est if nox is None else nox
        # Net effect: the calculator values already subtract emissions from any added grid electricity
        co2 += coal * f["coal_co2e_lb_per_mmbtu"] + diesel * f["diesel_co2e_lb_per_gal"]
        nox += coal * f["coal_nox_lb_per_mmbtu"] + diesel * f["diesel_nox_lb_per_gal"]
        key = (gas, kwh, cost, impl)
        if cost and key in seen and seen[key][1] != rid:
            check.append(f"{w}: same numbers as row {seen[key][0]} at another site")
        seen.setdefault(key, (n, rid))
        if site is None:
            continue
        used.add(rid)
        if site["surveyed"] and st == "Identified":
            check.append(f"{w}: survey is Y but Status is still Identified")
        if not site["surveyed"] and st in ("Implemented", "In Progress", "Not implemented"):
            check.append(f"{w}: Status is {st} but the survey isn't marked Y, so it doesn't count as followed up")
        recs.append({"site": site["id"], "track": site["track"], "year": site["year"], "county": site["county"], "status": st,
                     "surveyed": site["surveyed"],
                     "type": kind or "Process and other",
                     "fuel": round(gas + coal + diesel * f["diesel_mmbtu_per_gal"]), "kwh": round(kwh), "cost": round(cost),
                     "impl": None if impl is None else round(impl),
                     "co2": round(co2 / 2000, 2), "nox": round(nox, 2), **more})
    for rid, s in sites.items():
        if rid not in used:
            check.append(f"Assessments row {s['row']}: no recommendations listed")
    return recs, fix, check


def main():
    with open("config.json", encoding="utf-8") as f:
        cfg = json.load(f)
    source = sys.argv[1] if len(sys.argv) > 1 else download()
    recs, fix, check = build(openpyxl.load_workbook(source, data_only=True), cfg)
    if not recs:
        # Fine before the first report is entered; a mistake once there is data on the site
        with open("site_data.json", encoding="utf-8") as f:
            if json.load(f)["recs"]:
                fix.append("Recommendations: no rows found, but the site already has data")
    for m in check:
        print("CHECK ", m)
    for m in fix:
        print("FIX   ", m)
    if fix:
        sys.exit(f"{len(fix)} problem(s) to fix in the sheet. The site was not changed.")
    out = {"title": cfg["title"], "subtitle": cfg["subtitle"],
           "checked": date.today().isoformat(),
           "hide": cfg["hide_kpis"], "extra": cfg["extra_kpis"], "recs": recs}
    with open("site_data.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=0)
    print(f"site_data.json written: {len(recs)} recommendations.")


if __name__ == "__main__":
    main()
