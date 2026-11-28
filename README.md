# Creator Square

Unified analytics for creators (YouTube, Facebook, Instagram, TikTok). Flask + SQLite, Bronze/Silver/Gold pipeline.

## Run
    python -m venv venv && venv\Scripts\activate      (Windows)   |   source venv/bin/activate
    pip install -r requirements.txt
    copy .env.example .env      (then edit it)
    python app.py               -> http://localhost:5000

## Add a real API (no code change)
Put the keys in `.env`, restart. The Connect page switches that platform from "demo" to real OAuth.
Redirect URIs to register in each developer console: `BASE_URL/callback/<platform>`
(youtube, facebook, instagram, tiktok). Example: http://localhost:5000/callback/youtube

## Layers
- Bronze `etl/bronze.py`  -> table `bronze_raw` (raw JSON)
- Silver `etl/silver.py`  -> `silver_content`, `silver_daily`, `dq_log` (clean, typed, deduped)
- Gold   `etl/gold.py`    -> `dim_*`, `fact_*` + views `gold_daily_obt`, `gold_content_obt`
- `analytics.py` reads Gold only. `connectors.py` = live APIs + demo generator (10% dirty rows).

## Test
    python run_test.py
