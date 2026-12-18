"""Turn station forecasts into an answer for one place and one person.

Two steps:
1. blend()   : estimate the hourly PM2.5 distribution (p10/p50/p90) at a point
               from nearby monitors, weighting each by distance and by how stale
               its last reading is, and say how far the estimate can be trusted.
2. windows() : find the cleanest blocks of time for an activity, with the chance
               that air stays under the person's limit and the dose they avoid.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from . import aqi
from .geo import km


# ---------------------------------------------------------------- blending
def _station_weight(d_km: float, age_h: float) -> float:
    return 1.0 / (d_km + 1.0) ** 2 * math.exp(-max(age_h, 0.0) / 6.0)


def confidence(near: list[tuple[float, dict]]) -> dict:
    """Plain-language trust for an estimate, from the closest usable monitor."""
    if not near:
        return {"level": "low", "score": 0.15,
                "why": "No monitor within 30 km. Using the Copernicus satellite model, corrected by the nearest stations in the region."}
    d, s = near[0]
    age = s.get("age_h", 0.0)
    score = math.exp(-d / 10.0) * math.exp(-age / 6.0)
    when = "just now" if age < 1.5 else f"{age:.0f} h ago"
    why = f"Nearest monitor: {s['name']}, {d:.1f} km away, last reported {when}."
    if len(near) > 1:
        why += f" {len(near)} monitors within 30 km."
    if age > 3:
        why += " Its reading is old, so the forecast leans more on the weather model."
    level = "high" if score >= 0.6 else "medium" if score >= 0.3 else "low"
    return {"level": level, "score": round(score, 2), "why": why}


def blend(lat: float, lon: float, stations: list[dict], cams_here: list[float] | None,
          radius_km: float = 30.0, k: int = 6) -> dict:
    """Weighted estimate at (lat, lon). Each station dict carries q10/q50/q90/cams lists."""
    near = []
    for s in stations:
        d = km(lat, lon, s["lat"], s["lon"])
        if d <= radius_km:
            near.append((d, s))
    near.sort(key=lambda x: x[0])
    near = near[:k]
    H = len(stations[0]["q50"]) if stations else len(cams_here or [])

    if not near:
        # Regional fallback: carry the stations' average correction of the
        # satellite model (ratio forecast/cams) over to this point.
        regional = sorted(((km(lat, lon, s["lat"], s["lon"]), s) for s in stations), key=lambda x: x[0])[:5]
        out = {q: [] for q in ("q10", "q50", "q90")}
        for t in range(H):
            c = (cams_here or [None] * H)[t]
            ratios = [s["q50"][t] / max(s["cams"][t], 1.0) for d, s in regional if d < 300] or [1.0]
            r = sorted(ratios)[len(ratios) // 2]
            base = (c if c is not None else 60.0) * min(max(r, 0.5), 2.5)
            out["q50"].append(base)
            out["q10"].append(base * 0.6)
            out["q90"].append(base * 1.6)
        return {**out, "near": [], "confidence": confidence([]),
                "regional": [{"id": s["id"], "name": s["name"], "km": round(d, 1)} for d, s in regional]}

    out = {q: [0.0] * H for q in ("q10", "q50", "q90")}
    for t in range(H):
        wsum = 0.0
        for d, s in near:
            w = _station_weight(d, s.get("age_h", 0.0))
            # A station a few km away sits in a different part of the smog;
            # the satellite model's spatial gradient nudges its forecast.
            r = 1.0
            if cams_here is not None and d > 2.0 and s.get("cams"):
                r = min(max(cams_here[t] / max(s["cams"][t], 1.0), 0.7), 1.4)
            for q in out:
                out[q][t] += w * s[q][t] * r
            wsum += w
        for q in out:
            out[q][t] /= wsum
    return {**out, "confidence": confidence(near),
            "near": [{"id": s["id"], "name": s["name"], "city": s.get("city"), "km": round(d, 1),
                      "lat": s["lat"], "lon": s["lon"],
                      "age_h": round(s.get("age_h", 0.0), 1), "now": s.get("last_value"),
                      "weight": round(_station_weight(d, s.get("age_h", 0.0)), 4)} for d, s in near]}


# ---------------------------------------------------------------- windows
def p_under(limit: float, q10: float, q50: float, q90: float) -> float:
    """P(PM2.5 < limit) from three quantiles, piecewise-linear CDF."""
    pts = [(q10 - (q50 - q10) * 1.5, 0.0), (q10, 0.1), (q50, 0.5), (q90, 0.9), (q90 + (q90 - q50) * 1.5, 1.0)]
    if limit <= pts[0][0]:
        return 0.0
    for (x0, p0), (x1, p1) in zip(pts, pts[1:]):
        if limit <= x1:
            return p0 + (p1 - p0) * (limit - x0) / max(x1 - x0, 1e-6)
    return 1.0


def windows(series: dict, start_iso: str, activity_key="walk", profile_key="adult",
            duration_h: int = 1, usual_hour: int | None = None, days: int = 3,
            weather: dict | None = None) -> dict:
    act, prof = aqi.activity(activity_key), aqi.profile(profile_key)
    limit, vent = prof["limit"], act["ventilation"]
    t0 = datetime.fromisoformat(start_iso)
    H = len(series["q50"])
    D = max(1, int(duration_h))
    times = [t0 + timedelta(hours=i) for i in range(H)]
    prob = [p_under(limit, series["q10"][i], series["q50"][i], series["q90"][i]) for i in range(H)]

    cand = []
    for i in range(0, H - D + 1):
        hrs = times[i:i + D]
        if not all(h.hour in act["hours"] for h in hrs) or hrs[0].date() != hrs[-1].date():
            continue
        m50 = sum(series["q50"][i:i + D]) / D
        c = {"i": i, "start": hrs[0].isoformat(), "end": (hrs[-1] + timedelta(hours=1)).isoformat(),
             "date": hrs[0].date().isoformat(), "hour": hrs[0].hour,
             "pm25": round(m50), "p90": round(max(series["q90"][i:i + D])),
             "chance_ok": round(sum(prob[i:i + D]) / D, 2),
             "dose_ug": round(m50 * vent * D, 1), "band": aqi.band(m50)}
        if weather:
            c["temp_c"] = round(min(weather["temp"][i:i + D]), 1)
            vis = weather.get("visibility")
            if vis:
                c["fog"] = min(vis[i:i + D]) < 1000
        cand.append(c)

    out_days = []
    for day in sorted({c["date"] for c in cand})[:days]:
        cs = [c for c in cand if c["date"] == day]
        if not cs:
            continue
        best = min(cs, key=lambda c: (c["pm25"], -c["chance_ok"]))
        worst = max(cs, key=lambda c: c["pm25"])
        alts = []
        for c in sorted(cs, key=lambda c: c["pm25"]):
            ok = c["pm25"] <= max(best["pm25"] * 1.25, best["pm25"] + 10) and abs(c["i"] - worst["i"]) >= D
            if ok and abs(c["i"] - best["i"]) >= D + 1 and all(abs(c["i"] - a["i"]) >= D + 1 for a in alts):
                alts.append(c)
            if len(alts) == 2:
                break
        entry = {"date": day, "best": best, "also_ok": alts, "avoid": worst,
                 "hourly": [{"hour": times[i].hour, "pm25": round(series["q50"][i]), "chance_ok": round(prob[i], 2)}
                            for i in range(H) if times[i].date().isoformat() == day]}
        if usual_hour is not None:
            u = next((c for c in cs if c["hour"] == usual_hour), None)
            if u:
                entry["usual"] = u
                entry["saved_pct"] = round(100 * (1 - best["dose_ug"] / max(u["dose_ug"], 1e-6)))
        out_days.append(entry)

    return {"activity": {"key": activity_key, **{k: v for k, v in act.items() if k != "hours"}},
            "profile": {"key": profile_key, **prof}, "duration_h": D, "days": out_days,
            "worst_vs_best": [round(d["avoid"]["pm25"] / max(d["best"]["pm25"], 1), 1) for d in out_days]}
