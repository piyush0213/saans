# Saans (साँस) · the cleanest hours to breathe this winter

**Live:** http://saans-sitebucket-3xwwd4jlitjx.s3-website.ap-south-1.amazonaws.com · **Demo video:** _VIDEO_URL_

Every winter, North India's air gets trapped under a cold lid of air. The worst hours are often early morning,
exactly when grandparents go for their walk, kids go to school and teams practise. Saans reads **every government
PM2.5 monitor in India every hour**, forecasts the next **72 hours** with a machine-learning model, and tells you the
cleanest window for *the person* going out and *what they are doing*, plus how sure it is.

> Built for WeMakeDevs × AWS **Winter Hacks** (Bharat Builds Tour). Theme fit: winter smog season in India.
> This is the brief's "Clear Air Window" idea, built for real: live data, a model tested on unseen days, and honest uncertainty.

## What it does

| Feature | What you get |
|---|---|
| **Plan my outing** | Pick a place, a person (elder, kids, asthma/COPD, pregnant, adult) and an activity (walk, run, cricket, kids' play, airing the house, two-wheeler). Get the best window for today, tomorrow and the day after, the window to avoid, the chance it stays under that person's limit, and how much less PM2.5 they breathe than at their usual time. |
| **How sure are we?** | Every answer shows which monitors it used, how far away they are, how old their last reading is, and a confidence level. A distant or hours-old reading counts for less, and the weather model takes over. |
| **Compare places** | Two to four grounds or parks, ranked by their cleanest window and how sure each one is. For captains, schools and families. |
| **Live map** | All ~578 monitors, coloured by band; faded if the reading is stale. |
| **Ask Saans** | A Strands agent on **Amazon Bedrock (Nova)** that calls the same forecast tools. Hindi, Hinglish or English. |
| **8 PM alerts** | Tomorrow's best window by email through **Amazon SNS**. |
| **Live scoreboard** | Every hour Saans grades its own past forecasts against what the monitors later read, next to Copernicus CAMS and "same as now". |

## The model and how it was tested

- **Data:** hourly PM2.5 from CPCB and state-board monitors, from the **OpenAQ archive on the AWS Open Data Registry**
  (`s3://openaq-data-archive`), plus the Copernicus CAMS air-quality forecast and weather (boundary-layer height,
  wind, humidity, temperature, visibility, rain) from Open-Meteo.
- **Model:** three LightGBM quantile regressors (p10, p50, p90) on log PM2.5 that correct CAMS at each monitor,
  1 to 72 hours ahead. Features include the latest readings, 3 h and 24 h means, the same hour yesterday, CAMS now and
  at the target hour, CAMS' recent bias at this monitor, and weather at the target hour.
- **Stale readings:** training samples pretend the latest reading is 0 to 8 hours old, so the model learns to lean
  on the weather model when a monitor goes quiet (that is the brief's hard part).
- **Honest split by time:** trained on winter 2025-26; the 80% range calibrated with split-conformal on Nov 1-20 2026;
  tested on **Nov 21 - Dec 14 2026**, which the model never saw.

### Results on unseen days (90 monitors, 249,217 test forecasts)

Mean absolute error in µg/m³ (lower is better):

| Hours ahead | Saans | Copernicus CAMS (raw) | "Same as now" | Same hour yesterday |
|---|---|---|---|---|
| 1-6 h | **14.5** | 37.3 | 20.1 | 18.2 |
| 7-24 h | **16.3** | 38.0 | 23.7 | 19.4 |
| 25-48 h | **18.8** | 38.6 | 26.9 | 23.6 |
| 49-72 h | **19.6** | 38.6 | 29.3 | 25.9 |

- **52.9% lower error** than the raw Copernicus forecast, 31.3% lower than "same as now".
- **When the monitor's last reading is 4+ hours old:** error 18.5 vs 27.1 for trusting the stale reading.
- **Right AQI band:** 56% vs 35% for raw CAMS.
- **80% range** holds 86% of real readings (was 69% before conformal calibration).
- **The product question**: at 8 PM, pick tomorrow's 2-hour walk (6 AM-8 PM). Over 1,012 station-days, Saans' pick was within
  10 µg/m³ of the truly cleanest window on **81.8%** of days (CAMS 72.1%,
  a fixed 7 AM walk 33.6%). Average excess PM2.5 vs the best window: 6.0 vs 27.0 µg/m³ for 7 AM.

Full card: [`backend/model/model_card.json`](backend/model/model_card.json). A live, self-updating scoreboard is on the site.

## AWS architecture

![architecture](frontend/public/architecture.svg)

| Service | Role |
|---|---|
| **Amazon EventBridge Scheduler** | Runs ingest every hour, the alert digest at 8 PM IST |
| **AWS Lambda** (container image) | `ingest`: pull readings, update 48 h history, forecast 72 h, grade past forecasts. `api`: plans, comparisons, map. `agent`: Strands + Bedrock. `alerts`: evening digest |
| **Amazon Bedrock** (Nova Pro) | The Ask Saans agent's model |
| **Amazon S3** | Forecasts, history, scoreboard; the website |
| **Amazon CloudFront** | Serves the site, caches `/api` responses per query, routes `/agent` to a Lambda Function URL |
| **Amazon API Gateway** (HTTP API) | `/api/*` to the api Lambda |
| **Amazon DynamoDB** | Alert subscribers |
| **Amazon SNS** | Alert emails, one filter policy per subscriber |
| **AWS Secrets Manager** | The OpenAQ API key |
| **Amazon ECR** | The Lambda image |
| **AWS Open Data Registry** | OpenAQ archive used for training |

Everything is in [`infra/template.yaml`](infra/template.yaml) (CloudFormation + SAM transform);
[`infra/deploy.sh`](infra/deploy.sh) builds, pushes and deploys.

## Run it locally

```bash
pip install -r backend/requirements.txt pandas pyarrow
export OPENAQ_API_KEY=...            # free key from explore.openaq.org
cd backend && python -c "from saans import pipeline; print(pipeline.run(force_met=True))"
python dev_server.py                 # API on :8787
cd ../frontend && npm install && npm run dev
```

Retrain: `python ml/fetch_history.py && python ml/train.py`.

## Limits, said plainly

- PM2.5 only; ozone and PM10 are not modelled yet.
- A monitor measures its street, not your park. The confidence level is there to say so.
- A planning aid, not medical advice.

## AI tools used

Built with **Claude** (Anthropic) as a coding assistant, through the OpenBot agent app, for code, data pipeline and
docs. **Amazon Bedrock (Nova)** powers the in-app agent.

## Data credits

OpenAQ (CC BY 4.0) and CPCB / state pollution control boards; Copernicus Atmosphere Monitoring Service via Open-Meteo
(CC BY 4.0); map tiles © OpenStreetMap contributors, © CARTO.
