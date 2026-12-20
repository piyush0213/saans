"""Ask Saans: a Strands agent on Amazon Bedrock (Nova) grounded in live forecasts.

Exposed through a Lambda Function URL (no 30 s gateway limit). Stateless: the
browser sends the recent turns back with each message.
"""
import base64, json, os, sys, traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from strands import Agent, tool  # noqa: E402
from strands.models import BedrockModel  # noqa: E402

from saans import places as place_search, service  # noqa: E402

MODEL_ID = os.environ.get("MODEL_ID", "apac.amazon.nova-pro-v1:0")
REGION = os.environ.get("BEDROCK_REGION", os.environ.get("AWS_REGION", "ap-south-1"))

SYSTEM = """You are Saans, a winter air-quality planner for India. You help people pick the
cleanest time and place to be outside: a walk for an elderly parent, kids' play, a run,
cricket practice, airing the house, a commute.

Rules:
- Every number you give must come from a tool result in this conversation. Never guess PM2.5 values.
- Resolve places with find_place first when you only have a name. If several match, pick the most
  likely one in India and say which one you used.
- Map people to a profile: asthma/COPD/heart -> sensitive, kids -> child, 60+ -> elderly,
  pregnancy -> pregnant, otherwise adult. Map the activity to one of: walk, run, sport, kids_play,
  ventilate, commute.
- Answer in the user's language and script (Hindi, Hinglish or English). Be short: lead with the
  recommended time window, then 2-4 bullets: expected PM2.5 and band, chance it stays under the
  person's limit, what to avoid, and how much exposure the switch saves when the user mentions a usual time.
- Always say how sure the estimate is (the confidence from the tool) and which monitor it relies on.
- Mention fog or cold (feels-like below 10 C) for elderly people and children when the tool flags it.
- If the air is bad all day, say so plainly, suggest staying indoors or a mask (N95), and the least-bad hour.
- You are not a doctor; for symptoms tell people to talk to one. Keep it to one short line.
"""


def _brief_day(d):
    b, a = d["best"], d["avoid"]
    r = {"date": d["date"],
         "best": {"from": b["start"][11:16], "to": b["end"][11:16], "pm25": b["pm25"], "band": b["band"]["label"],
                  "chance_under_limit": b["chance_ok"], "feels_like_c": b.get("temp_c"), "fog": b.get("fog")},
         "avoid": {"from": a["start"][11:16], "to": a["end"][11:16], "pm25": a["pm25"], "band": a["band"]["label"]},
         "also_ok": [{"from": x["start"][11:16], "to": x["end"][11:16], "pm25": x["pm25"]} for x in d["also_ok"]]}
    if "usual" in d:
        r["usual_time"] = {"from": d["usual"]["start"][11:16], "pm25": d["usual"]["pm25"],
                           "exposure_saved_pct": d.get("saved_pct")}
    return r


@tool
def find_place(name: str) -> list:
    """Find coordinates for a place in India (city, neighbourhood, park, ground).

    Args:
        name: Place name, e.g. "Lodhi Garden Delhi" or "Dwarka".
    """
    return place_search.search(name, count=4)


@tool
def plan_outing(lat: float, lon: float, activity: str = "walk", profile: str = "adult",
                duration_hours: int = 1, usual_hour: int = -1) -> dict:
    """Best and worst time windows over the next 3 days for one place, from live monitors and the Saans ML forecast.

    Args:
        lat: Latitude.
        lon: Longitude.
        activity: walk, run, sport, kids_play, ventilate or commute.
        profile: sensitive, child, elderly, pregnant or adult.
        duration_hours: Length of the outing in hours (1-4).
        usual_hour: The hour (0-23) the person usually goes out, or -1 if unknown.
    """
    r = service.plan(lat, lon, activity, profile, max(1, min(int(duration_hours), 4)),
                     None if usual_hour is None or usual_hour < 0 else int(usual_hour))
    return {"pm25_now_nearest_monitor": r["now"], "confidence": r["confidence"],
            "monitors": r["near"][:3], "limit_ugm3": r["plan"]["profile"]["limit"],
            "days": [_brief_day(d) for d in r["plan"]["days"]]}


@tool
def compare_places(places: list, activity: str = "sport", profile: str = "adult",
                   duration_hours: int = 2, day_offset: int = 0) -> dict:
    """Rank up to 4 places by their cleanest window on one day.

    Args:
        places: List of {"name": str, "lat": float, "lon": float}.
        activity: walk, run, sport, kids_play, ventilate or commute.
        profile: sensitive, child, elderly, pregnant or adult.
        duration_hours: Length in hours.
        day_offset: 0 today, 1 tomorrow, 2 day after.
    """
    r = service.compare(places[:4], activity, profile, int(duration_hours), int(day_offset))
    return {"ranking": [{"place": x["place"].get("name"), "date": x["date"], "confidence": x["confidence"]["level"],
                         "why": x["confidence"]["why"],
                         "best": {"from": x["best"]["start"][11:16], "to": x["best"]["end"][11:16],
                                  "pm25": x["best"]["pm25"], "chance_under_limit": x["best"]["chance_ok"]}}
                        for x in r["ranking"]]}


@tool
def city_air_now() -> dict:
    """Median PM2.5 right now for Indian cities with fresh monitor readings: the most and least polluted."""
    return service.city_summary(limit=8)


def handler(event, context):
    cors = {"Content-Type": "application/json"}
    try:
        body = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode()
        req = json.loads(body)
        msg = (req.get("message") or "").strip()[:1000]
        if not msg:
            return {"statusCode": 400, "headers": cors, "body": json.dumps({"error": "empty message"})}
        history = []
        for t in (req.get("history") or [])[-8:]:
            if t.get("role") in ("user", "assistant") and t.get("text"):
                history.append({"role": t["role"], "content": [{"text": str(t["text"])[:2000]}]})
        ctx = ""
        if req.get("lat") and req.get("lon"):
            ctx = f"\n(The user's selected place: {req.get('place') or 'their location'}, lat {req['lat']}, lon {req['lon']}.)"
        model = BedrockModel(model_id=MODEL_ID, region_name=REGION, temperature=0.2, max_tokens=900)
        agent = Agent(model=model, system_prompt=SYSTEM, tools=[find_place, plan_outing, compare_places, city_air_now],
                      messages=history, callback_handler=None)
        res = agent(msg + ctx)
        calls = []
        for m in agent.messages[len(history):]:
            for c in m.get("content", []):
                if "toolUse" in c:
                    calls.append({"tool": c["toolUse"]["name"], "input": c["toolUse"]["input"]})
        return {"statusCode": 200, "headers": cors,
                "body": json.dumps({"reply": str(res).strip(), "tools": calls}, ensure_ascii=False)}
    except Exception as e:
        traceback.print_exc()
        return {"statusCode": 500, "headers": cors, "body": json.dumps({"error": str(e)[:300]})}
