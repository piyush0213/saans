import math

R_KM = 6371.0088


def km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_KM * math.asin(math.sqrt(a))


def nearest(stations, lat, lon, radius_km=30.0, k=6):
    out = []
    for s in stations:
        d = km(lat, lon, s["lat"], s["lon"])
        if d <= radius_km:
            out.append((d, s))
    out.sort(key=lambda x: x[0])
    return out[:k]
