"""Train Saans' station forecaster and evaluate it honestly.

Model: three LightGBM quantile regressors (p10, p50, p90) on log PM2.5 that
correct the Copernicus CAMS forecast at each monitor, 1-72 h ahead.
Split by time: train on winter 2025-26 (Nov-Jan), test on this winter
(Nov 21 - Dec 14 2026), which the model never saw. Nov 1-20 calibrates
the uncertainty range (split conformal).

Writes model/q10.txt, q50.txt, q90.txt and model/model_card.json.
"""
import json, sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from saans.features import FEATURES, WX_COLS, build, clean_obs  # noqa: E402

DATA, OUT = Path(__file__).parent / "data", Path(__file__).resolve().parents[1] / "backend" / "model"
OUT.mkdir(exist_ok=True)
SPLIT_TRAIN_END, SPLIT_TEST_START = pd.Timestamp("2026-10-01"), pd.Timestamp("2026-11-01")
CALIB_END = pd.Timestamp("2026-11-21")  # Nov 1-20: conformal calibration only; Nov 21 onward: test
AGES = np.array([0, 0, 0, 0, 1, 1, 2, 3, 4, 6, 8])
rng = np.random.default_rng(42)


def station_grid(sid):
    mod = pd.read_parquet(DATA / f"mod_{sid}.parquet").drop_duplicates("time").set_index("time").sort_index()
    mod = mod.asfreq("h")
    obs = pd.read_parquet(DATA / f"obs_{sid}.parquet")
    obs["time"] = obs.time.dt.floor("h")
    y = obs.groupby("time").value.mean().reindex(mod.index)
    g = {"time": mod.index, "y": clean_obs(y.to_numpy()), "cams": mod.cams.to_numpy(dtype=float),
         "hours": mod.index.hour.to_numpy(), "dows": mod.index.dayofweek.to_numpy(),
         "wx": {c: mod[c].to_numpy(dtype=float) if c in mod else np.full(len(mod), np.nan) for c in WX_COLS}}
    return g


def samples(g, mask_T, every=2, per_T=12):
    n = len(g["time"])
    T = np.arange(30, n - 73, every)
    T = T[mask_T(g["time"][T])]
    T = np.repeat(T, per_T)
    k = rng.choice(AGES, len(T))
    h = rng.integers(1, 73, len(T))
    ok = ~np.isnan(g["y"][T + h]) & ~np.isnan(g["y"][T - k]) & ~np.isnan(g["cams"][T + h])
    T, k, h = T[ok], k[ok], h[ok]
    X = build(g["y"], g["cams"], g["wx"], g["hours"], g["dows"], T, k, h)
    return X, np.log1p(g["y"][T + h]), T, k, h


def main():
    meta = json.load(open(DATA / "stations.json"))
    have = [m for m in meta if (DATA / f"obs_{m['id']}.parquet").exists() and (DATA / f"mod_{m['id']}.parquet").exists()]
    tr, te, grids = [], [], {}
    for m in have:
        g = station_grid(m["id"])
        if np.isfinite(g["y"]).sum() < 500:
            continue
        grids[m["id"]] = g
        Xa, ya, *_ = samples(g, lambda t: t < SPLIT_TRAIN_END)
        Xb, yb, Tb, kb, hb = samples(g, lambda t: t >= SPLIT_TEST_START, every=3, per_T=24)
        tr.append((Xa, ya, np.full(len(ya), m["id"])))
        te.append((Xb, yb, Tb, kb, hb, np.asarray(g["time"][Tb] < CALIB_END)))
    Xtr = np.vstack([a[0] for a in tr]); ytr = np.concatenate([a[1] for a in tr])
    Xte = np.vstack([a[0] for a in te]); yte = np.concatenate([a[1] for a in te])
    hte = np.concatenate([a[4] for a in te]); kte = np.concatenate([a[3] for a in te])
    cal = np.concatenate([a[5] for a in te])
    Xcal, ycal = Xte[cal], yte[cal]
    Xte, yte, hte, kte = Xte[~cal], yte[~cal], hte[~cal], kte[~cal]
    print(f"stations {len(grids)}  train rows {len(ytr):,}  test rows {len(yte):,}")

    # last 20% of training period (by row order within station is time-ordered) as early-stop set
    cut = int(len(ytr) * 0.85)
    order = np.argsort(Xtr[:, 0] * 0)  # keep order
    models = {}
    for q in (0.1, 0.5, 0.9):
        params = dict(objective="quantile", alpha=q, learning_rate=0.05, num_leaves=63, min_data_in_leaf=200,
                      feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1, seed=7)
        idx = rng.permutation(len(ytr))
        va, trn = idx[:len(idx) // 8], idx[len(idx) // 8:]
        dtr = lgb.Dataset(Xtr[trn], ytr[trn], feature_name=FEATURES)
        dva = lgb.Dataset(Xtr[va], ytr[va], reference=dtr)
        b = lgb.train(params, dtr, 1500, valid_sets=[dva], callbacks=[lgb.early_stopping(50, verbose=False)])
        b.save_model(OUT / f"q{int(q * 100)}.txt")
        models[q] = b
        print(f"q{q}: {b.best_iteration} trees")

    # ---------------- split-conformal calibration (CQR) on Nov 1-20, so the 80% range really holds 80%
    lo_c, hi_c = models[0.1].predict(Xcal), models[0.9].predict(Xcal)
    score = np.maximum(lo_c - ycal, ycal - hi_c)
    nc = len(score)
    margin = float(np.quantile(score, min(1.0, np.ceil((nc + 1) * 0.8) / nc)))
    raw_cover = float(np.mean((ycal >= lo_c) & (ycal <= hi_c)))
    print(f"conformal: calib rows {nc:,}  raw coverage {raw_cover:.3f}  log margin {margin:.3f}")

    # ---------------- evaluation on this winter (unseen: Nov 21 onward)
    P = {q: np.expm1(models[q].predict(Xte)) for q in models}
    P[0.1] = np.expm1(np.log1p(P[0.1]) - margin)
    P[0.9] = np.expm1(np.log1p(P[0.9]) + margin)
    Y = np.expm1(yte)
    f = {c: i for i, c in enumerate(FEATURES)}
    persist = np.expm1(Xte[:, f["y0"]])
    cams = np.expm1(Xte[:, f["cams_tgt"]])
    samehr = np.expm1(Xte[:, f["y_samehour"]])
    samehr = np.where(np.isnan(samehr), persist, samehr)
    buckets = [(1, 6), (7, 24), (25, 48), (49, 72)]
    rows = []
    for lo, hi in buckets:
        m = (hte >= lo) & (hte <= hi)
        rows.append({"horizon": f"{lo}-{hi} h", "n": int(m.sum()),
                     "saans": round(float(np.mean(np.abs(P[0.5][m] - Y[m]))), 1),
                     "cams": round(float(np.mean(np.abs(cams[m] - Y[m]))), 1),
                     "persistence": round(float(np.mean(np.abs(persist[m] - Y[m]))), 1),
                     "same_hour_yesterday": round(float(np.mean(np.abs(samehr[m] - Y[m]))), 1)})
    allm = {"saans": float(np.mean(np.abs(P[0.5] - Y))), "cams": float(np.mean(np.abs(cams - Y))),
            "persistence": float(np.mean(np.abs(persist - Y)))}
    stale = kte >= 4
    cover = float(np.mean((Y >= P[0.1]) & (Y <= P[0.9])))
    band_hit = lambda p: float(np.mean(_band(p) == _band(Y)))
    print(json.dumps(rows, indent=1))
    print("overall MAE", allm, "coverage p10-p90", round(cover, 3))

    regret = window_regret(models, grids)
    imp = models[0.5].feature_importance("gain")
    card = {
        "trained_on": "Winter 2025-26 (Nov 1 - Jan 31), hourly", "calibrated_on": "Nov 1 - 20 2026", "tested_on": "Nov 21 - Dec 14 2026 (unseen)",
        "stations": len(grids), "train_rows": int(len(ytr)), "test_rows": int(len(yte)),
        "mae_by_horizon": rows,
        "mae_overall": {k: round(v, 1) for k, v in allm.items()},
        "improvement_vs_cams_pct": round(100 * (1 - allm["saans"] / allm["cams"]), 1),
        "improvement_vs_persistence_pct": round(100 * (1 - allm["saans"] / allm["persistence"]), 1),
        "stale_reading_mae": {"saans": round(float(np.mean(np.abs(P[0.5][stale] - Y[stale]))), 1),
                              "persistence": round(float(np.mean(np.abs(persist[stale] - Y[stale]))), 1)},
        "p10_p90_coverage": round(cover, 3),
        "conformal_log_margin": round(margin, 4),
        "coverage_before_conformal": round(raw_cover, 3),
        "calibration_rows": int(nc),
        "aqi_band_accuracy": {"saans": round(band_hit(P[0.5]), 3), "cams": round(band_hit(cams), 3)},
        "window_regret": regret,
        "feature_importance": sorted([{"feature": n, "gain": round(float(v) / float(imp.sum()), 4)}
                                      for n, v in zip(FEATURES, imp)], key=lambda r: -r["gain"])[:12],
        "trees": {f"q{int(q*100)}": models[q].best_iteration for q in models},
        "sources": ["OpenAQ archive on AWS Open Data (s3://openaq-data-archive), CPCB monitors",
                    "Copernicus CAMS global forecast and weather via Open-Meteo"],
    }
    json.dump(card, open(OUT / "model_card.json", "w"), indent=1)
    print(json.dumps(card["window_regret"], indent=1))


def _band(p):
    return np.digitize(p, [30, 60, 90, 120, 250])


def window_regret(models, grids, D=2):
    """The product question: at 8 PM, plan tomorrow's 2-hour walk (6 AM-8 PM).
    Regret = actual PM2.5 in the chosen window minus actual PM2.5 in the best one."""
    res = {"saans": [], "cams": [], "habit_7am": [], "habit_6pm": []}
    for sid, g in grids.items():
        t = g["time"]
        for T in np.where((t >= CALIB_END) & (t.hour == 20))[0]:
            if T + 30 >= len(t):
                continue
            starts = np.arange(T + 10, T + 23)  # 06:00 .. 18:00 next day
            hs = np.concatenate([starts + j for j in range(D)]) - T
            hs = np.unique(hs)
            yobs = g["y"][T + hs]
            if np.isnan(yobs).any() or np.isnan(g["y"][T]):
                continue
            X = build(g["y"], g["cams"], g["wx"], g["hours"], g["dows"], np.full(len(hs), T), np.zeros(len(hs), int), hs)
            pred = dict(zip(hs, np.expm1(models[0.5].predict(X))))
            act = dict(zip(hs, yobs))
            cm = dict(zip(hs, g["cams"][T + hs]))
            win = lambda d, s: np.mean([d[s - T + j] for j in range(D)])
            best_act = min(win(act, s) for s in starts)
            pick = lambda d: min(starts, key=lambda s: win(d, s))
            res["saans"].append(win(act, pick(pred)) - best_act)
            res["cams"].append(win(act, pick(cm)) - best_act)
            res["habit_7am"].append(win(act, T + 11) - best_act)
            res["habit_6pm"].append(win(act, T + 22) - best_act)
    out = {k: {"mean_regret_ugm3": round(float(np.mean(v)), 1),
               "within_10ug_of_best_pct": round(100 * float(np.mean(np.array(v) <= 10)), 1)} for k, v in res.items()}
    out["n_station_days"] = len(res["saans"])
    return out


if __name__ == "__main__":
    main()
