"""India National AQI for PM2.5, health profiles and activities.

Breakpoints follow CPCB's National Air Quality Index (24-hour PM2.5, ug/m3).
We apply them to hourly concentrations as a plain-language guide, not as an
official AQI value; the UI says so.
"""

BANDS = [
    # (upper bound ug/m3, label, hindi, colour)
    (30, "Good", "अच्छी", "#2e9d5b"),
    (60, "Satisfactory", "संतोषजनक", "#9bc53d"),
    (90, "Moderate", "मध्यम", "#f2c230"),
    (120, "Poor", "खराब", "#f08a24"),
    (250, "Very poor", "बहुत खराब", "#d8432f"),
    (10_000, "Severe", "गंभीर", "#7e1f3a"),
]


def band(pm25: float) -> dict:
    for hi, label, hi_label, colour in BANDS:
        if pm25 <= hi:
            return {"label": label, "hindi": hi_label, "colour": colour}
    return {"label": "Severe", "hindi": "गंभीर", "colour": "#7e1f3a"}


# Who is going outside. `limit` is the PM2.5 level we try to stay under.
PROFILES = {
    "sensitive": {"name": "Asthma, COPD, heart condition", "limit": 60},
    "child": {"name": "Children", "limit": 60},
    "elderly": {"name": "Elderly (60+)", "limit": 60},
    "pregnant": {"name": "Pregnant", "limit": 60},
    "adult": {"name": "Healthy adult", "limit": 90},
}

# Breathing rate (m3 of air per hour, adult ranges from US EPA Exposure Factors
# Handbook ch. 6) sets how much PM2.5 an hour outside actually delivers.
# `hours` is when the activity normally makes sense (local time).
ACTIVITIES = {
    "walk": {"name": "Walk", "ventilation": 1.4, "hours": range(5, 22)},
    "run": {"name": "Run / cycle", "ventilation": 3.0, "hours": range(5, 21)},
    "sport": {"name": "Cricket / sports practice", "ventilation": 2.4, "hours": range(6, 19)},
    "kids_play": {"name": "Kids playing outside", "ventilation": 1.6, "hours": range(7, 19)},
    "ventilate": {"name": "Open windows to air the house", "ventilation": 0.6, "hours": range(0, 24)},
    "commute": {"name": "Two-wheeler commute", "ventilation": 1.0, "hours": range(5, 23)},
}


def profile(key: str) -> dict:
    return PROFILES.get(key) or PROFILES["adult"]


def activity(key: str) -> dict:
    return ACTIVITIES.get(key) or ACTIVITIES["walk"]
