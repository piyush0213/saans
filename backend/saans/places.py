"""Place search: Amazon Location Service for parks, grounds and neighbourhoods,
Open-Meteo's gazetteer for towns, and as the fallback if Location is unavailable."""
import functools, unicodedata
from concurrent.futures import ThreadPoolExecutor

from . import openmeteo

CENTRE = [78.0, 25.0]  # bias towards the smog belt; results still cover all of India
SKIP = ("-gate", " gate ", "-entrance", "parking", "atm", "bus stop")


def _norm(s):
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


@functools.lru_cache(maxsize=1)
def _client():
    import boto3
    from botocore.config import Config
    return boto3.client("geo-places", config=Config(connect_timeout=2, read_timeout=4, retries={"max_attempts": 1}))


def _amazon(q):
    r = _client().suggest(QueryText=q, MaxResults=12, BiasPosition=CENTRE, Filter={"IncludeCountries": ["IND"]},
                          AdditionalFeatures=["Core"])
    out = []
    for i in r.get("ResultItems", []):
        p = i.get("Place") or {}
        if not p.get("Position") or p.get("PlaceType") == "Street" or any(x in _norm(i["Title"]) for x in SKIP):
            continue
        a = p.get("Address") or {}
        admin = ", ".join(x for x in [a.get("Locality"), (a.get("Region") or {}).get("Name")] if x)
        out.append({"name": i["Title"].split(",")[0][:80], "admin": admin, "lat": p["Position"][1], "lon": p["Position"][0]})
    return out


def _safe(fn, q):
    try:
        return fn(q)
    except Exception as e:
        print("place search failed:", fn.__name__, str(e)[:200])
        return []


@functools.lru_cache(maxsize=2000)
def _search(q):
    with ThreadPoolExecutor(2) as ex:
        towns, spots = ex.submit(_safe, openmeteo.geocode, q), ex.submit(_safe, _amazon, q)
        towns, spots = towns.result(), spots.result()
    if not towns and not spots:
        raise LookupError("no results")
    exact = [t for t in towns if _norm(t["name"]) == _norm(q)]
    out = []
    for p in exact[:3] + spots + towns:
        if all(abs(p["lat"] - o["lat"]) > 0.02 or abs(p["lon"] - o["lon"]) > 0.02 for o in out):
            out.append(p)
    return out


def search(q, count=6):
    q = " ".join((q or "").split())[:100]
    if len(q) < 2:
        return []
    try:
        return _search(q)[:count]
    except LookupError:  # not cached, so a brief outage does not stick
        return []
