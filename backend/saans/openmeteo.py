"""Open-Meteo clients: CAMS air-quality forecasts and weather forecasts.

Both APIs accept many coordinates in one call, so the hourly job fetches all
monitors in a handful of requests. No key needed (non-commercial use).
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

AQ = "https://air-quality-api.open-meteo.com/v1/air-quality"
WX = "https://api.open-meteo.com/v1/forecast"
WX_HIST = "https://historical-forecast-api.open-meteo.com/v1/forecast"
GEO = "https://geocoding-api.open-meteo.com/v1/search"
UA = {"User-Agent": "Saans/1.0 (+https://github.com/piyush0213/saans)"}

WX_VARS = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m",
           "boundary_layer_height", "precipitation", "visibility", "apparent_temperature"]


def _get(url: str, params: dict, timeout=60, retries=4):
    q = urllib.parse.urlencode(params, safe=",")
    last = None
    for a in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{url}?{q}", headers=UA), timeout=timeout) as r:
                return json.load(r)
        except Exception as e:  # network blips, 429s
            last = e
            time.sleep(2 * (a + 1))
    raise RuntimeError(f"open-meteo failed: {last}")


def _batched(points, n):
    for i in range(0, len(points), n):
        yield points[i:i + n]


def _multi(url, points, params, batch=50):
    out = []
    for chunk in _batched(points, batch):
        p = dict(params)
        p["latitude"] = ",".join(f"{la:.4f}" for la, lo in chunk)
        p["longitude"] = ",".join(f"{lo:.4f}" for la, lo in chunk)
        r = _get(url, p)
        out.extend(r if isinstance(r, list) else [r])
    return out


def air_forecast(points, past_days=1, forecast_days=4):
    """CAMS PM2.5 (and PM10) hourly, local time, for each (lat, lon)."""
    return _multi(AQ, points, {"hourly": "pm2_5,pm10", "past_days": past_days,
                               "forecast_days": forecast_days, "timezone": "Asia/Kolkata"})


def weather_forecast(points, past_days=1, forecast_days=4):
    return _multi(WX, points, {"hourly": ",".join(WX_VARS), "past_days": past_days,
                               "forecast_days": forecast_days, "timezone": "Asia/Kolkata"})


def air_history(lat, lon, start, end):
    return _get(AQ, {"latitude": lat, "longitude": lon, "hourly": "pm2_5,pm10",
                     "start_date": start, "end_date": end, "timezone": "Asia/Kolkata"}, timeout=120)


def weather_history(lat, lon, start, end):
    return _get(WX_HIST, {"latitude": lat, "longitude": lon, "hourly": ",".join(WX_VARS),
                          "start_date": start, "end_date": end, "timezone": "Asia/Kolkata"}, timeout=120)


def geocode(name: str, count=5):
    r = _get(GEO, {"name": name, "count": count, "countryCode": "IN", "language": "en", "format": "json"}, retries=2)
    return [{"name": g["name"], "admin": ", ".join(x for x in [g.get("admin2"), g.get("admin1")] if x),
             "lat": g["latitude"], "lon": g["longitude"]} for g in r.get("results", [])]
