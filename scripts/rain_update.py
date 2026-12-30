"""Refresh the California rainfall dashboard data.

Usage: python3 rain_update.py [out_dir]
"""
import csv, io, json, re, sys, urllib.request
from datetime import date, datetime
from pathlib import Path

import pandas as pd

GGW_URL = "https://ggweather.com/seasonal_rain.htm"
ACIS_URL = "https://data.rcc-acis.org/StnData"
UA = {"User-Agent": "Mozilla/5.0"}

SIDS = {
    "Crescent City": "CEC", "Eureka": "EKA", "Ukiah": "UKI", "Montague/Siskiyou": "SIY", "Alturas": "AAT",
    "Mount Shasta City": "045983", "Redding": "RDD", "Red Bluff": "RBL", "Sacramento Exec AP": "SAC",
    "Blue Canyon": "BLU", "South Lake Tahoe": "TVL", "Santa Rosa": "STS", "San Francisco Downtown": "047772",
    "SFO Airport": "SFO", "Oakland Airport": "OAK", "Livermore": "LVK", "San Jose": "SJC", "Stockton": "SCK",
    "Modesto": "MOD", "Merced": "MCE", "Madera": "MAE", "Fresno": "FAT", "Hanford": "HJO", "Bakersfield": "BFL",
    "Bishop": "BIH", "Death Valley": "042319", "Salinas": "SNS", "Paso Robles": "PRB", "Santa Maria": "SMX",
    "Sandberg": "SDB", "Palmdale": "PMD", "Lancaster": "WJF", "Santa Barbara": "SBA", "Camarillo": "CMA",
    "Burbank - Bob Hope": "BUR", "LAX Airport": "LAX", "Los Angeles Downtown": "CQT", "Long Beach": "LGB",
    "Fullerton": "FUL", "Irvine - John Wayne": "SNA", "Oceanside": "OKB", "Ramona": "RNM",
    "San Diego - Montgomery Fld": "MYF", "San Diego Intl AP": "SAN", "San Diego - Brown Field": "SDM",
    "Ontario": "ONT", "Riverside": "RAL", "Palm Springs": "PSP", "Thermal": "TRM", "Barstow-Daggett": "DAG",
    "Needles": "EED",
}


def season_bounds(today=None):
    today = today or date.today()
    y = today.year if today.month >= 7 else today.year - 1
    return f"{y}-07-01", f"{y + 1}-06-30"


def ggweather():
    html = urllib.request.urlopen(urllib.request.Request(GGW_URL, headers=UA), timeout=60).read().decode("latin-1")
    t = pd.read_html(io.StringIO(html))[0]
    as_of = None
    for _, r in t.iterrows():
        m = re.search(r"\w+ \d{1,2}, \d{4}", str(r[1]))
        if "Ending" in str(r[0]) and m:
            as_of = datetime.strptime(m.group(0), "%B %d, %Y").date().isoformat()
            break
    rows, region = [], None
    for _, r in t.iterrows():
        s = str(r[0]).strip().rstrip(".")
        if "California" in s and len(s) < 25:
            region = s
            continue
        if s == "nan" or region is None:
            continue
        try:
            float(str(r[2]).replace("T", "0").replace("M", "0"))
        except ValueError:
            continue
        rows.append(dict(region=region, station=s, daily_in=r[1], season_to_date_in=r[2],
                         normal_to_date_in=r[3], pct_normal_to_date=r[4],
                         full_season_normal_in=r[7], pct_full_season=r[8]))
    df = pd.DataFrame(rows)
    df["daily_in"] = df["daily_in"].replace("T", "0.001")
    for c in df.columns[2:]:
        df[c] = pd.to_numeric(df[c].astype(str).str.rstrip("%"), errors="coerce")
    df.insert(0, "as_of", as_of)
    return df


CDEC_URL = "https://cdec.water.ca.gov/reportapp/javareports?name=RES"


def reservoirs():
    html = urllib.request.urlopen(urllib.request.Request(CDEC_URL, headers=UA), timeout=60).read().decode("utf-8", "replace")
    m = re.search(r"\d{2}/\d{2}/\d{4}", html)
    as_of = datetime.strptime(m.group(0), "%m/%d/%Y").date().isoformat() if m else None
    t = pd.read_html(io.StringIO(html))[0]
    t.columns = ["name", "id", "capacity_af", "elev_ft", "storage_af", "change_af", "pct_capacity",
                 "avg_storage_af", "pct_avg", "outflow_cfs", "inflow_cfs", "year_ago_af"]
    rows, basin = [], None
    for _, r in t.iterrows():
        if r["name"] == r["id"]:
            basin = str(r["name"]).title()
            continue
        if not isinstance(r["id"], str) or len(r["id"]) != 3:
            continue
        rows.append({**r.to_dict(), "basin": basin})
    d = pd.DataFrame(rows)
    for c in ["capacity_af", "elev_ft", "storage_af", "change_af", "pct_capacity", "avg_storage_af",
              "pct_avg", "outflow_cfs", "inflow_cfs", "year_ago_af"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["name"] = d["name"].astype(str).str.title()
    return as_of, d


def acis(sid, sdate, edate):
    body = json.dumps({"sid": sid, "sdate": sdate, "edate": edate,
                       "elems": [{"name": "pcpn"}, {"name": "pcpn", "normal": "1"}], "meta": ["name"]}).encode()
    req = urllib.request.Request(ACIS_URL, body, {"Content-Type": "application/json", **UA})
    return json.load(urllib.request.urlopen(req, timeout=60))


def val(x):
    if x in ("M", "", None):
        return None
    if x == "T":
        return 0.0
    try:
        return float(str(x).rstrip("A"))
    except ValueError:
        return None


def daily(out_path):
    sdate, edate = season_bounds()
    sdate = f"{int(sdate[:4]) - 1}{sdate[4:]}"  # also fetch the previous season for comparison
    today = date.today().isoformat()
    ok = 0
    with open(out_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["station", "date", "rain_in", "normal_in"])
        for st, sid in SIDS.items():
            try:
                d = acis(sid, sdate, edate)
            except Exception as e:
                print("ACIS FAIL", st, sid, e)
                continue
            if "error" in d:
                print("ACIS ERR", st, sid, d["error"])
                continue
            for dt_, p, n in d["data"]:
                rain = val(p) if dt_ < today else None
                w.writerow([st, dt_, "" if rain is None else rain, val(n)])
            ok += 1
    return ok


def to_json(g, daily_csv, out):
    rain = {"as_of": g["as_of"].iloc[0], "source": GGW_URL,
            "stations": g.drop(columns=["as_of"]).astype(object).where(g.drop(columns=["as_of"]).notna(), None).to_dict(orient="records")}
    d = pd.read_csv(daily_csv)
    start, _ = season_bounds()
    prev_start = f"{int(start[:4]) - 1}{start[4:]}"
    rl = lambda s: [None if pd.isna(x) else round(float(x), 2) for x in s]
    st = {}
    for name, rs in d.sort_values("date").groupby("station", sort=False):
        cur, prev = rs[rs["date"] >= start], rs[rs["date"] < start]
        st[name] = {"rain": rl(cur["rain_in"]), "normal": [round(float(x), 2) for x in cur["normal_in"]],
                    "prev": rl(prev["rain_in"])}
    daily_j = {"season_start": start, "prev_season_start": prev_start,
               "updated": datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "source": ACIS_URL, "stations": st}
    (out / "data").mkdir(exist_ok=True)
    (out / "data" / "rainfall.json").write_text(json.dumps(rain, separators=(",", ":")))
    (out / "data" / "daily.json").write_text(json.dumps(daily_j, separators=(",", ":")))


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")
    out.mkdir(parents=True, exist_ok=True)
    g = ggweather()
    g.to_csv(out / "ca_rainfall_latest.csv", index=False)
    print(f"ggweather: {len(g)} stations, as of {g['as_of'].iloc[0]}")
    n = daily(out / "ca_rain_daily.csv")
    print(f"ACIS: {n} of {len(SIDS)} stations")
    if len(g) < 45 or n < 45:
        sys.exit("Too few stations - not safe to publish")
    to_json(g, out / "ca_rain_daily.csv", out)
    print("wrote", out / "data" / "rainfall.json", "and", out / "data" / "daily.json")
    try:
        r_as_of, r = reservoirs()
        if len(r) >= 30:
            recs = r.astype(object).where(r.notna(), None).to_dict(orient="records")
            (out / "data" / "reservoirs.json").write_text(json.dumps(
                {"as_of": r_as_of, "source": CDEC_URL, "reservoirs": recs}, separators=(",", ":")))
            print(f"CDEC: {len(r)} reservoirs, as of {r_as_of}; wrote", out / "data" / "reservoirs.json")
        else:
            print(f"CDEC: only {len(r)} reservoirs parsed - skipped")
    except Exception as e:
        print("CDEC FAIL", e)


if __name__ == "__main__":
    main()
