"""8 PM IST digest (EventBridge Scheduler -> Lambda -> SNS email).

One SNS topic; each subscriber's email subscription carries a filter policy
{"sub": [id]}, so a publish with that attribute reaches only that person.
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import boto3  # noqa: E402

from saans import service  # noqa: E402

TABLE, TOPIC = os.environ.get("TABLE"), os.environ.get("TOPIC_ARN")
SITE = os.environ.get("SITE_URL", "")


def message(sub, r):
    days = r["plan"]["days"]
    d = days[1] if len(days) > 1 else days[0]
    b, a = d["best"], d["avoid"]
    act, prof = r["plan"]["activity"]["name"], r["plan"]["profile"]["name"]
    lines = [f"Tomorrow's cleanest time for: {act.lower()} ({prof.lower()}) near {sub.get('place') or 'your place'}", "",
             f"  BEST   {b['start'][11:16]}-{b['end'][11:16]}   PM2.5 ~{b['pm25']} ({b['band']['label']}),"
             f" {round(b['chance_ok'] * 100)}% chance under {r['plan']['profile']['limit']}",
             f"  AVOID  {a['start'][11:16]}-{a['end'][11:16]}   PM2.5 ~{a['pm25']} ({a['band']['label']})"]
    for x in d["also_ok"]:
        lines.append(f"  also ok {x['start'][11:16]}-{x['end'][11:16]}  PM2.5 ~{x['pm25']}")
    if b.get("fog"):
        lines.append("  Fog expected in that window: visibility under 1 km.")
    if b.get("temp_c") is not None and b["temp_c"] < 10:
        lines.append(f"  It will feel like {b['temp_c']} C. Dress warm.")
    lines += ["", f"How sure: {r['confidence']['level']}. {r['confidence']['why']}",
              "", f"Full forecast: {SITE}", "Saans forecasts PM2.5 from live CPCB monitors with a machine-learning model."]
    subj = f"Saans: tomorrow {b['start'][11:16]}-{b['end'][11:16]} is your cleanest window (PM2.5 ~{b['pm25']})"
    return subj[:99], "\n".join(lines)


def handler(event, context):
    t = boto3.resource("dynamodb").Table(TABLE)
    sns = boto3.client("sns")
    items, kw = [], {}
    while True:
        r = t.scan(**kw)
        items += r["Items"]
        if "LastEvaluatedKey" not in r:
            break
        kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
    sent = 0
    for s in items:
        try:
            r = service.plan(float(s["lat"]), float(s["lon"]), s.get("activity", "walk"), s.get("profile", "adult"),
                             int(s.get("duration", 1)))
            subj, body = message(s, r)
            sns.publish(TopicArn=TOPIC, Subject=subj, Message=body,
                        MessageAttributes={"sub": {"DataType": "String", "StringValue": s["id"]}})
            sent += 1
        except Exception as e:
            print("digest failed", s.get("id"), e)
    print(json.dumps({"subscribers": len(items), "sent": sent}))
    return {"sent": sent}
