"""Feature builder shared by training (ml/train.py) and the hourly Lambda.

Everything is on an hourly integer grid. For one station we hold aligned arrays:
  y     observed PM2.5 (nan when missing)
  cams  Copernicus CAMS PM2.5 forecast at the station
  wx    weather columns (boundary layer height, wind, ...)
A sample is (T, k, h): "now" is hour T, the newest reading is k hours old
(L = T - k) and we predict hour T + h. Training draws k at random so the model
learns how much to trust a stale monitor; live, k is the real age.
"""
import numpy as np

WX_COLS = ["boundary_layer_height", "wind_speed_10m", "wind_direction_10m", "temperature_2m",
           "relative_humidity_2m", "precipitation", "visibility"]

FEATURES = ["age_h", "h", "hour_tgt", "hour_now", "dow_tgt",
            "y0", "y_m3", "y_m24", "y_samehour", "y_trend",
            "cams_tgt", "cams_now", "bias0", "bias24", "cams_delta",
            "blh_tgt", "blh_now", "wind_tgt", "wind_now", "wdir_sin", "wdir_cos",
            "temp_tgt", "rh_tgt", "precip_tgt", "vis_tgt"]


def clean_obs(y: np.ndarray) -> np.ndarray:
    """Drop sentinels (99999), zeros and values stuck for 6+ hours (a dead sensor)."""
    y = np.where((y > 0.5) & (y < 1000), y, np.nan).astype(float)
    run = 1
    for i in range(1, len(y)):
        run = run + 1 if (y[i] == y[i - 1] and not np.isnan(y[i])) else 1
        if run >= 6:
            y[i - run + 1:i + 1] = np.nan
    return y


def _rolling_mean(a, w):
    v = np.where(np.isnan(a), 0.0, a)
    n = (~np.isnan(a)).astype(float)
    cs, cn = np.concatenate([[0], np.cumsum(v)]), np.concatenate([[0], np.cumsum(n)])
    out = np.full(len(a), np.nan)
    for_end = np.arange(len(a)) + 1
    st = np.maximum(for_end - w, 0)
    cnt = cn[for_end] - cn[st]
    ok = cnt >= max(1, w // 2)
    out[ok] = (cs[for_end] - cs[st])[ok] / cnt[ok]
    return out


def build(y, cams, wx: dict, hours: np.ndarray, dows: np.ndarray, T, k, h):
    """Vectorised features. T, k, h are int arrays of equal length (positions)."""
    T, k, h = np.asarray(T), np.asarray(k), np.asarray(h)
    L, tgt = T - k, T + h
    lg = lambda a: np.log1p(np.clip(a, 0, None))
    ym3, ym24 = _rolling_mean(y, 3), _rolling_mean(y, 24)
    cm24 = _rolling_mean(cams, 24)
    # newest reading at or before L that has the target's hour of day
    back = (hours[L] - hours[tgt]) % 24
    sh = L - back
    y_sh = np.where(sh >= 0, y[np.clip(sh, 0, None)], np.nan)
    y_prev = np.where(L - 3 >= 0, y[np.clip(L - 3, 0, None)], np.nan)
    wd = np.deg2rad(wx["wind_direction_10m"][tgt])
    f = {
        "age_h": k, "h": h, "hour_tgt": hours[tgt], "hour_now": hours[T], "dow_tgt": dows[tgt],
        "y0": lg(y[L]), "y_m3": lg(ym3[L]), "y_m24": lg(ym24[L]), "y_samehour": lg(y_sh),
        "y_trend": lg(y[L]) - lg(y_prev),
        "cams_tgt": lg(cams[tgt]), "cams_now": lg(cams[L]),
        "bias0": lg(y[L]) - lg(cams[L]), "bias24": lg(ym24[L]) - lg(cm24[L]),
        "cams_delta": lg(cams[tgt]) - lg(cams[L]),
        "blh_tgt": wx["boundary_layer_height"][tgt], "blh_now": wx["boundary_layer_height"][L],
        "wind_tgt": wx["wind_speed_10m"][tgt], "wind_now": wx["wind_speed_10m"][L],
        "wdir_sin": np.sin(wd), "wdir_cos": np.cos(wd),
        "temp_tgt": wx["temperature_2m"][tgt], "rh_tgt": wx["relative_humidity_2m"][tgt],
        "precip_tgt": wx["precipitation"][tgt], "vis_tgt": wx["visibility"][tgt],
    }
    return np.column_stack([np.asarray(f[c], dtype=float) for c in FEATURES])
