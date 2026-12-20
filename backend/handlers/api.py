"""HTTP API (API Gateway HTTP API -> Lambda, payload v2)."""
import base64, json, os, re, sys, time, traceback, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from saans import places as place_search, service, store  # noqa: E402

TABLE = os.environ.get("TABLE")
TOPIC = os.environ.get("TOPIC_ARN")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _resp(code, body, cache=0):
    h = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
    if cache:
        h["Cache-Control"] = f"public, max-age={cache}"
    return {"statusCode": code, "headers": h, "body": json.dumps(body, ensure_ascii=False)}


def _f(q, k, d=None, cast=float):
    v = q.get(k)
    if v in (None, ""):
        return d
    return cast(v)


def subscribe(body):
    email = (body.get("email") or "").strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 120:
        return _resp(400, {"error": "Please enter a valid email."})
    lat, lon = float(body["lat"]), float(body["lon"])
    sub_id = uuid.uuid4().hex[:12]
    item = {"id": sub_id, "email": email, "lat": str(lat), "lon": str(lon),
            "place": (body.get("place") or "")[:80], "activity": body.get("activity", "walk"),
            "profile": body.get("profile", "adult"), "duration": int(body.get("duration", 1)),
            "created": int(time.time())}
    import boto3
    sns = boto3.client("sns")
    r = sns.subscribe(TopicArn=TOPIC, Protocol="email", Endpoint=email, ReturnSubscriptionArn=True,
                      Attributes={"FilterPolicy": json.dumps({"sub": [sub_id]})})
    item["subscription_arn"] = r["SubscriptionArn"]
    boto3.resource("dynamodb").Table(TABLE).put_item(Item=item)
    return _resp(200, {"ok": True, "id": sub_id,
                       "message": "Check your inbox and click the AWS confirmation link. Your first digest arrives at 8 PM."})


def handler(event, context):
    path = event.get("rawPath", "/")
    q = event.get("queryStringParameters") or {}
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    try:
        if path.endswith("/stations"):
            return _resp(200, service.stations_now(), cache=120)
        if path.endswith("/plan"):
            r = service.plan(_f(q, "lat"), _f(q, "lon"), q.get("activity", "walk"), q.get("profile", "adult"),
                             _f(q, "duration", 1, int), _f(q, "usual", None, int),
                             place={"name": q.get("name"), "lat": _f(q, "lat"), "lon": _f(q, "lon")})
            return _resp(200, r, cache=120)
        if path.endswith("/compare"):
            places = [{"name": n, "lat": float(a), "lon": float(o)} for n, a, o in
                      (p.split("|") for p in q.get("places", "").split(";") if p)][:4]
            return _resp(200, service.compare(places, q.get("activity", "sport"), q.get("profile", "adult"),
                                              _f(q, "duration", 2, int), _f(q, "day", 0, int)))
        if path.endswith("/geocode"):
            return _resp(200, {"results": place_search.search(q.get("q", ""))}, cache=86400)
        if path.endswith("/cities"):
            return _resp(200, service.city_summary(), cache=300)
        if path.endswith("/scoreboard"):
            return _resp(200, store.get("live/scoreboard.json") or {}, cache=300)
        if path.endswith("/model"):
            card = json.loads((Path(__file__).resolve().parents[1] / "model" / "model_card.json").read_text())
            return _resp(200, card, cache=3600)
        if path.endswith("/alerts") and method == "POST":
            body = event.get("body") or "{}"
            if event.get("isBase64Encoded"):
                body = base64.b64decode(body).decode()
            return subscribe(json.loads(body))
        return _resp(404, {"error": "not found"})
    except Exception as e:
        traceback.print_exc()
        return _resp(500, {"error": str(e)[:200]})
