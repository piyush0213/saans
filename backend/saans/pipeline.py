"""The hourly job (EventBridge -> Lambda).

1. Pull the latest PM2.5 reading of every Indian monitor from OpenAQ.
2. Keep a rolling 48 h history per monitor (warm up new monitors from OpenAQ).
3. Every 3 h, refresh Copernicus CAMS + weather forecasts, deduplicated to a
   0.2 degree grid so ~580 monitors need ~250 Open-Meteo locations.
4. Run the LightGBM quantile models: 72 hourly p10/p50/p90 per monitor.
5. Publish live/forecast.json, and score the forecasts we made earlier
   against readings that have now arrived (live/scoreboard.json).
"""
from __future__ import annotations

import json, math, os, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from . import openaq, openmeteo, store
from .features import WX_COLS, build
from .geo import km

IST = timezone(timedelta(hours=5, minutes=30))
MODEL_DIR = Path(os.environ.get("MODEL_DIR", Path(__file__).resolve().parents[1] / "model"))
H = 72
CELL = 0.2
_models = None


def models():
    global _models
    if _models is None:
        import lightgbm as lgb
        card = json.loads((MODEL_DIR / "model_card.json").read_text())
        _models = {q: lgb.Booster(model_file=str(MODEL_DIR / f"{q}.txt")) for q in ("q10", "q50", "q90")}
        _models["conformal"] = card.get("conformal_log_margin", 0.0)
    return _models


def ist_hour(utc_iso: str) -> str:
    t = datetime.fromisoformat(utc_iso.replace("Z", "+00:00")).astimezone(IST)
    return t.replace(minute=0, second=0, microsecond=0, tzinfo=None).isoformat(timespec="minutes")


def cell_of(s):
    return f"{round(s['lat'] / CELL) * CELL:.1f},{round(s['lon'] / CELL) * CELL:.1f}"


def refresh_stations(force=False):
    meta = store.get("meta/stations.json")
    if force or not meta or time.time() - meta["fetched"] > 86400:
        st = openaq.stations()
        for s in st:
            parts = [p.strip() for p in s["name"].split(",")]
            s["city"] = s["city"] or (parts[-1] if len(parts) > 1 else None)
        _fill_cities(st)
        meta = {"fetched": time.time(), "stations": st}
        store.put("meta/stations.json", meta)
    return meta["stations"]


def _fill_cities(st):
    """Some monitors come with a bare name ("Sector") and no city: borrow the nearest named monitor's city."""
    named = [s for s in st if s.get("city")]
    for s in st:
        if s.get("city") or not named:
            continue
        d, n = min((km(s["lat"], s["lon"], o["lat"], o["lon"]), i) for i, o in enumerate(named))
        if d < 25:
            s["city"] = named[n]["city"]
            if "," not in s["name"]:
                s["name"] = f"{s['name']}, {s['city']}"


def refresh_met(stations, max_age_s=3 * 3600, force=False):
    met = store.get("state/met.json")
    if not force and met and time.time() - met["fetched"] < max_age_s:
        return met
    cells = sorted({cell_of(s) for s in stations})
    pts = [tuple(map(float, c.split(","))) for c in cells]
    aq = openmeteo.air_forecast(pts, past_days=2, forecast_days=4)
    wx = openmeteo.weather_forecast(pts, past_days=2, forecast_days=4)
    out = {"fetched": time.time(), "cells": {}}
    for c, a, w in zip(cells, aq, wx):
        n = min(len(a["hourly"]["time"]), len(w["hourly"]["time"]))
        out["cells"][c] = {"time": a["hourly"]["time"][:n], "cams": a["hourly"]["pm2_5"][:n],
                           "wx": {k: w["hourly"].get(k, [None] * n)[:n] for k in WX_COLS + ["apparent_temperature"]}}
    store.put("state/met.json", out)
    return out


def _spike(h, v):
    """A sudden jump to several times the recent level (e.g. 79 -> 519) is a sensor fault, not smog."""
    prev = [x for _, x in sorted(h.items())[-6:] if x is not None]
    if v is None or not 0.5 <= v <= 1000:
        return True
    if len(prev) >= 3:
        med = sorted(prev)[len(prev) // 2]
        return v > 300 and v > 4 * med
    return False


def update_history(stations, warm_limit=40):
    hist = store.get("state/history.json") or {}
    latest = openaq.latest(since_hours=6)
    now_ist = datetime.now(IST).replace(tzinfo=None)
    cutoff = (now_ist - timedelta(hours=50)).isoformat(timespec="minutes")
    warmed = 0
    for s in stations:
        sid = str(s["id"])
        h = hist.setdefault(sid, {})
        if s["id"] in latest:
            v = latest[s["id"]]["value"]
            if not _spike(h, v):
                h[ist_hour(latest[s["id"]]["utc"])] = v
        if len(h) < 6 and warmed < warm_limit and s.get("sensor"):
            try:
                for utc, v in openaq.sensor_hours(s["sensor"], 48).items():
                    h[ist_hour(utc)] = v
            except Exception as e:  # keep going; next run retries
                print("warm-up failed", sid, e)
            warmed += 1
        for k in [k for k in h if k < cutoff]:
            del h[k]
    store.put("state/history.json", hist)
    return hist, warmed


def _arr(xs):
    return np.array([np.nan if v is None else v for v in xs], dtype=float)


def forecast(stations, hist, met):
    m = models()
    now = datetime.now(IST).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    T_iso = now.isoformat(timespec="minutes")
    out, offline = [], 0
    for s in stations:
        c = met["cells"].get(cell_of(s))
        if not c:
            continue
        times = c["time"]
        if T_iso not in times:
            continue
        T = times.index(T_iso)
        if T + H >= len(times):
            continue
        h = hist.get(str(s["id"]), {})
        y = _arr([h.get(t) for t in times])
        from .features import clean_obs
        y = clean_obs(y)
        valid = np.where(~np.isnan(y[:T + 1]))[0]
        if not len(valid) or T - valid[-1] > 24:
            offline += 1
            continue
        L = valid[-1]
        k = T - L
        cams = _arr(c["cams"])
        wx = {kk: _arr(c["wx"][kk]) for kk in WX_COLS}
        tt = [datetime.fromisoformat(t) for t in times]
        hours = np.array([t.hour for t in tt])
        dows = np.array([t.weekday() for t in tt])
        hs = np.arange(1, H + 1)
        X = build(y, cams, wx, hours, dows, np.full(H, T), np.full(H, k), hs)
        q = np.sort(np.vstack([m["q10"].predict(X), m["q50"].predict(X), m["q90"].predict(X)]), axis=0)
        q[0] -= m["conformal"]
        q[2] += m["conformal"]
        q = np.expm1(q).clip(0)
        temp = _arr(c["wx"]["apparent_temperature"])[T + 1:T + 1 + H]
        vis = _arr(c["wx"]["visibility"])[T + 1:T + 1 + H]
        out.append({**{k2: s[k2] for k2 in ("id", "name", "city", "operator", "lat", "lon")},
                    "last_value": round(float(y[L]), 1), "last_time": times[L], "age_h": int(k),
                    "q10": [int(round(v)) for v in q[0]], "q50": [int(round(v)) for v in q[1]],
                    "q90": [int(round(v)) for v in q[2]],
                    "cams": [int(round(v)) if not math.isnan(v) else None for v in cams[T + 1:T + 1 + H]],
                    "temp": [None if math.isnan(v) else round(float(v), 1) for v in temp],
                    "vis": [None if math.isnan(v) else int(v) for v in vis]})
    start = (now + timedelta(hours=1)).isoformat(timespec="minutes")
    return {"generated": datetime.now(IST).isoformat(timespec="seconds"), "start": start, "hours": H,
            "stations": out, "offline": offline}


SCORE_H = (1, 3, 6, 12, 24)


def score(fc, hist):
    """Log today's forecasts; score older ones whose hour has now been observed."""
    log = store.get("state/predlog.json") or {}
    start = datetime.fromisoformat(fc["start"])
    for s in fc["stations"]:
        for h in SCORE_H:
            tgt = (start + timedelta(hours=h - 1)).isoformat(timespec="minutes")
            log.setdefault(tgt, {}).setdefault(str(h), {})[str(s["id"])] = [s["q50"][h - 1], s["cams"][h - 1],
                                                                             s["last_value"]]
    board = store.get("live/scoreboard.json") or {"entries": []}
    done = []
    for tgt, by_h in log.items():
        if tgt >= fc["start"]:
            continue
        for h, preds in by_h.items():
            e = {"target": tgt, "h": int(h), "n": 0, "saans": 0.0, "cams": 0.0, "persistence": 0.0}
            for sid, (p, cm, last) in preds.items():
                obs = hist.get(sid, {}).get(tgt)
                if obs is None or cm is None or not (0.5 < obs < 1000):
                    continue
                e["n"] += 1
                e["saans"] += abs(p - obs)
                e["cams"] += abs(cm - obs)
                e["persistence"] += abs(last - obs)
            if e["n"]:
                board["entries"].append(e)
        done.append(tgt)
    # keep un-scored targets until 6 h after they pass (late readings)
    cutoff = (start - timedelta(hours=6)).isoformat(timespec="minutes")
    log = {k: v for k, v in log.items() if k not in done or k >= cutoff}
    log = {k: v for k, v in log.items() if k >= cutoff}
    seen = set()
    entries = []
    for e in reversed(board["entries"]):
        key = (e["target"], e["h"])
        if key not in seen:
            seen.add(key)
            entries.append(e)
    week = (start - timedelta(days=7)).isoformat(timespec="minutes")
    board["entries"] = sorted([e for e in entries if e["target"] >= week], key=lambda e: e["target"])
    summ = {}
    for h in SCORE_H:
        es = [e for e in board["entries"] if e["h"] == h]
        n = sum(e["n"] for e in es)
        if n:
            summ[str(h)] = {"n": n, **{k: round(sum(e[k] for e in es) / n, 1) for k in ("saans", "cams", "persistence")}}
    board["summary"] = summ
    board["updated"] = fc["generated"]
    store.put("state/predlog.json", log)
    store.put("live/scoreboard.json", board, public_cache=300)
    return summ


def run(force_met=False):
    t0 = time.time()
    st = refresh_stations()
    hist, warmed = update_history(st)
    met = refresh_met(st, force=force_met)
    fc = forecast(st, hist, met)
    store.put("live/forecast.json", fc, public_cache=300)
    summ = score(fc, hist)
    info = {"stations": len(st), "forecast": len(fc["stations"]), "offline": fc["offline"], "warmed": warmed,
            "cells": len(met["cells"]), "seconds": round(time.time() - t0, 1), "scoreboard": summ}
    print(json.dumps(info))
    return info
