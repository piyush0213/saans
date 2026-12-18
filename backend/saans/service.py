"""Read side shared by the HTTP API and the agent's tools."""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from . import aqi, store
from .geo import km
from .windows import blend, windows

_cache = {"t": 0, "fc": None}


def forecast():
    if not _cache["fc"] or time.time() - _cache["t"] > 300:
        fc = store.get("live/forecast.json")
        if fc:
            _cache.update(t=time.time(), fc=fc)
    return _cache["fc"]


def stations_now():
    fc = forecast()
    return {"generated": fc["generated"], "start": fc["start"],
            "stations": [{"id": s["id"], "name": s["name"], "city": s["city"], "operator": s.get("operator"),
                          "lat": s["lat"], "lon": s["lon"], "now": s["last_value"], "age_h": s["age_h"],
                          "last_time": s["last_time"], "band": aqi.band(s["last_value"]),
                          "next6": s["q50"][:6]} for s in fc["stations"]]}


def _weather_at(fc, lat, lon):
    s = min(fc["stations"], key=lambda s: km(lat, lon, s["lat"], s["lon"]))
    return {"temp": [t if t is not None else 20 for t in s["temp"]], "visibility": [v if v is not None else 20000 for v in s["vis"]]}


def plan(lat: float, lon: float, activity="walk", profile="adult", duration=1, usual_hour=None, place=None):
    fc = forecast()
    b = blend(lat, lon, fc["stations"], None)
    wx = _weather_at(fc, lat, lon)
    w = windows(b, fc["start"], activity, profile, duration, usual_hour, days=3, weather=wx)
    start = datetime.fromisoformat(fc["start"])
    series = [{"t": (start + timedelta(hours=i)).isoformat(timespec="minutes"), "p10": round(b["q10"][i]),
               "p50": round(b["q50"][i]), "p90": round(b["q90"][i]), "temp": wx["temp"][i],
               "fog": wx["visibility"][i] < 1000} for i in range(len(b["q50"]))]
    return {"place": place or {"lat": lat, "lon": lon}, "generated": fc["generated"], "confidence": b["confidence"],
            "near": b["near"], "regional": b.get("regional"), "plan": w, "series": series,
            "now": b["near"][0]["now"] if b["near"] else None}


def compare(places: list[dict], activity="sport", profile="adult", duration=2, day_offset=0):
    rows = []
    for p in places:
        r = plan(p["lat"], p["lon"], activity, profile, duration, place=p)
        days = r["plan"]["days"]
        d = days[min(day_offset, len(days) - 1)] if days else None
        rows.append({"place": p, "confidence": r["confidence"], "best": d and d["best"], "avoid": d and d["avoid"],
                     "date": d and d["date"]})
    ranked = sorted([r for r in rows if r["best"]], key=lambda r: (r["best"]["pm25"], -r["confidence"]["score"]))
    return {"activity": activity, "profile": profile, "duration_h": duration, "ranking": ranked}


def city_summary(limit=12):
    """Worst / cleanest cities right now (median of monitors)."""
    fc = forecast()
    by = {}
    for s in fc["stations"]:
        # readings under 3 ug/m3 in an Indian winter are almost always a faulty sensor
        if s["age_h"] <= 3 and s.get("city") and s["last_value"] >= 3:
            by.setdefault(s["city"], []).append(s["last_value"])
    rows = [{"city": c, "pm25": round(sorted(v)[len(v) // 2]), "monitors": len(v)} for c, v in by.items()]
    rows.sort(key=lambda r: -r["pm25"])
    return {"worst": rows[:limit], "cleanest": rows[::-1][:limit]}
