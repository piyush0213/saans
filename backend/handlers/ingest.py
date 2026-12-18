"""Hourly EventBridge target: refresh readings, run the model, publish forecasts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from saans import pipeline  # noqa: E402


def handler(event, context):
    return pipeline.run(force_met=bool((event or {}).get("force_met")))
