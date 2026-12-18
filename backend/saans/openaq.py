"""OpenAQ v3: India's PM2.5 monitors (CPCB and others) and their latest hourly readings."""
import json, os, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.openaq.org/v3"
INDIA = 9
PM25 = 2


def _key():
    k = os.environ.get("OPENAQ_API_KEY")
    if not k and os.environ.get("OPENAQ_SECRET_ARN"):
        import boto3
        k = boto3.client("secretsmanager").get_secret_value(SecretId=os.environ["OPENAQ_SECRET_ARN"])["SecretString"]
        os.environ["OPENAQ_API_KEY"] = k
    return k


def _get(path, params=None, retries=4):
    url = f"{API}{path}?{urllib.parse.urlencode(params or {})}"
    for a in range(retries):
        try:
            req = urllib.request.Request(url, headers={"X-API-Key": _key(), "User-Agent": "Saans/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("X-Ratelimit-Reset", "10")) + 1)
                continue
            if a == retries - 1:
                raise
            time.sleep(2 * (a + 1))
        except Exception:
            if a == retries - 1:
                raise
            time.sleep(2 * (a + 1))


def stations():
    """Active PM2.5 monitors in India with their PM2.5 sensor id."""
    out, page = [], 1
    while True:
        r = _get("/locations", {"countries_id": INDIA, "parameters_id": PM25, "limit": 1000, "page": page})
        for l in r["results"]:
            last = (l.get("datetimeLast") or {}).get("utc")
            if not last or last < (datetime.now(timezone.utc) - timedelta(days=7)).isoformat():
                continue
            sensor = next((s["id"] for s in l.get("sensors", []) if s["parameter"]["id"] == PM25), None)
            out.append({"id": l["id"], "sensor": sensor, "name": l["name"].split(" - ")[0],
                        "operator": (l["name"].split(" - ")[1] if " - " in l["name"] else l["provider"]["name"]),
                        "city": l.get("locality"), "provider": l["provider"]["name"],
                        "lat": round(l["coordinates"]["latitude"], 5), "lon": round(l["coordinates"]["longitude"], 5)})
        if len(r["results"]) < 1000:
            break
        page += 1
    return out


def latest(since_hours=6):
    """Latest PM2.5 value per location worldwide since N hours ago (about 10 pages)."""
    since = (datetime.now(timezone.utc) - timedelta(hours=since_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, page = {}, 1
    while True:
        r = _get(f"/parameters/{PM25}/latest", {"limit": 1000, "page": page, "datetime_min": since})
        for x in r["results"]:
            out[x["locationsId"]] = {"value": x["value"], "utc": x["datetime"]["utc"]}
        if len(r["results"]) < 1000:
            break
        page += 1
    return out


def sensor_hours(sensor_id, hours=48):
    """Hourly history for one sensor (used once to warm up a new station)."""
    now = datetime.now(timezone.utc)
    r = _get(f"/sensors/{sensor_id}/hours", {"datetime_from": (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                            "datetime_to": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 100})
    return {x["period"]["datetimeTo"]["utc"]: x["value"] for x in r.get("results", [])}
