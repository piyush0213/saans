"""Build the training set from real data only.

* Station PM2.5, hourly: OpenAQ archive on the AWS Open Data Registry
  (s3://openaq-data-archive, public, read with unsigned requests).
* Copernicus CAMS PM2.5 forecast and weather at each station: Open-Meteo.

Winters (Nov-Jan) 2023-24, 2024-25, 2025-26 and Nov 1 - Dec 14 2026.
Usage: OPENAQ_API_KEY=... python fetch_history.py  (key only to list stations)
"""
import gzip, io, json, os, random, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import boto3
import pandas as pd
from botocore import UNSIGNED
from botocore.config import Config

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from saans import openmeteo  # noqa: E402

OUT = Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)
SEASONS = [
           (date(2025, 11, 1), date(2026, 1, 31)), (date(2026, 11, 1), date(2026, 12, 14))]
s3 = boto3.client("s3", config=Config(signature_version=UNSIGNED, max_pool_connections=64), region_name="us-east-1")


def list_stations(n_max=90):
    key = os.environ["OPENAQ_API_KEY"]
    req = urllib.request.Request("https://api.openaq.org/v3/locations?countries_id=9&parameters_id=2&limit=1000",
                                 headers={"X-API-Key": key, "User-Agent": "Saans/1.0"})
    locs = json.load(urllib.request.urlopen(req, timeout=60))["results"]
    ok = [l for l in locs if l["provider"]["name"] == "CPCB" and (l.get("datetimeFirst") or {}).get("utc", "9") < "2023-10-01"
          and (l.get("datetimeLast") or {}).get("utc", "0") > "2026-12-10"]
    random.seed(7)
    random.shuffle(ok)
    cells, pick = {}, []
    for l in ok:  # spread across India: at most 3 per 1-degree cell
        c = (round(l["coordinates"]["latitude"]), round(l["coordinates"]["longitude"]))
        if cells.get(c, 0) < 3:
            cells[c] = cells.get(c, 0) + 1
            pick.append(l)
    pick = pick[:n_max]
    meta = [{"id": l["id"], "name": l["name"], "locality": l.get("locality"), "lat": l["coordinates"]["latitude"],
             "lon": l["coordinates"]["longitude"]} for l in pick]
    json.dump(meta, open(OUT / "stations.json", "w"), indent=1)
    print(f"{len(ok)} eligible CPCB stations, picked {len(meta)} in {len(cells)} cells")
    return meta


def days():
    for a, b in SEASONS:
        d = a
        while d <= b:
            yield d
            d += timedelta(days=1)


def one_file(lid, d):
    k = f"records/csv.gz/locationid={lid}/year={d.year}/month={d.month:02d}/location-{lid}-{d:%Y%m%d}.csv.gz"
    try:
        b = s3.get_object(Bucket="openaq-data-archive", Key=k)["Body"].read()
    except s3.exceptions.NoSuchKey:
        return None
    df = pd.read_csv(io.BytesIO(gzip.decompress(b)))
    return df[df.parameter == "pm25"][["location_id", "datetime", "value"]]


def station_obs(st):
    f = OUT / f"obs_{st['id']}.parquet"
    if f.exists():
        return
    with ThreadPoolExecutor(32) as ex:
        parts = [p for p in ex.map(lambda d: one_file(st["id"], d), list(days())) if p is not None]
    if parts:
        df = pd.concat(parts)
        df["time"] = pd.to_datetime(df.datetime.str[:19])  # local IST wall clock
        df.groupby("time", as_index=False).value.mean().to_parquet(f)
        print(f"  obs {st['id']} {st['name'][:30]}: {len(df)} rows")


def station_model(st):
    f = OUT / f"mod_{st['id']}.parquet"
    if f.exists():
        return
    frames = []
    for a, b in SEASONS:
        aq = openmeteo.air_history(st["lat"], st["lon"], a.isoformat(), b.isoformat())["hourly"]
        wx = openmeteo.weather_history(st["lat"], st["lon"], a.isoformat(), b.isoformat())["hourly"]
        df = pd.DataFrame({"time": pd.to_datetime(aq["time"]), "cams": aq["pm2_5"], "cams_pm10": aq["pm10"]})
        w = pd.DataFrame(wx)
        w["time"] = pd.to_datetime(w["time"])
        frames.append(df.merge(w, on="time", how="left"))
        time.sleep(0.5)
    pd.concat(frames).to_parquet(f)


if __name__ == "__main__":
    meta = list_stations() if not (OUT / "stations.json").exists() else json.load(open(OUT / "stations.json"))
    for i, st in enumerate(meta):
        print(i, st["id"], st["name"])
        station_obs(st)
        for a in range(5):
            try:
                station_model(st)
                break
            except Exception as e:
                print("  open-meteo retry", e)
                time.sleep(60)
