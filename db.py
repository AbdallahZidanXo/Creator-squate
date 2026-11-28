import sqlite3, calendar
from flask import g
import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password_hash TEXT, verified INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY, user_id INTEGER, platform TEXT, external_id TEXT, display_name TEXT,
  access_token TEXT, refresh_token TEXT, expires_at REAL, mode TEXT DEFAULT 'live', last_sync TEXT, UNIQUE(user_id, platform));
-- BRONZE: raw data as received
CREATE TABLE IF NOT EXISTS bronze_raw(id INTEGER PRIMARY KEY, user_id INTEGER, platform TEXT, source TEXT, kind TEXT, payload TEXT, ingested_at TEXT);
-- SILVER: cleaned, typed, de-duplicated
CREATE TABLE IF NOT EXISTS silver_content(user_id INT, platform TEXT, content_id TEXT, title TEXT, published_at TEXT,
  views INT, likes INT, comments INT, shares INT, PRIMARY KEY(user_id, platform, content_id));
CREATE TABLE IF NOT EXISTS silver_daily(user_id INT, platform TEXT, date TEXT, followers INT, views INT, likes INT, comments INT,
  PRIMARY KEY(user_id, platform, date));
CREATE TABLE IF NOT EXISTS dq_log(id INTEGER PRIMARY KEY, user_id INT, run_at TEXT, rows_in INT, rows_clean INT, rows_rejected INT, rows_duplicate INT, fixes TEXT);
CREATE TABLE IF NOT EXISTS silver_rejects(id INTEGER PRIMARY KEY, user_id INT, platform TEXT, kind TEXT, reason TEXT, payload TEXT);
-- GOLD: star schema
CREATE TABLE IF NOT EXISTS dim_platform(platform_key INTEGER PRIMARY KEY, platform TEXT UNIQUE, name TEXT, color TEXT);
CREATE TABLE IF NOT EXISTS dim_date(date_key INTEGER PRIMARY KEY, date TEXT, year INT, month INT, day INT, weekday_name TEXT, is_weekend INT);
CREATE TABLE IF NOT EXISTS dim_content(content_key INTEGER PRIMARY KEY, user_id INT, platform_key INT, content_id TEXT, title TEXT, published_at TEXT);
CREATE TABLE IF NOT EXISTS fact_content(content_key INT, date_key INT, views INT, likes INT, comments INT, shares INT);
CREATE TABLE IF NOT EXISTS fact_daily(user_id INT, platform_key INT, date_key INT, followers INT, views INT, likes INT, comments INT);
CREATE INDEX IF NOT EXISTS ix_bronze ON bronze_raw(user_id, platform);
CREATE UNIQUE INDEX IF NOT EXISTS ux_fd ON fact_daily(user_id, platform_key, date_key);
CREATE UNIQUE INDEX IF NOT EXISTS ux_dimc ON dim_content(user_id, platform_key, content_id);
CREATE INDEX IF NOT EXISTS ix_fc ON fact_content(content_key);
CREATE INDEX IF NOT EXISTS ix_sc ON silver_content(user_id, platform);
CREATE INDEX IF NOT EXISTS ix_fd ON fact_daily(user_id, platform_key, date_key);
-- One Big Tables (views over the star schema)
CREATE VIEW IF NOT EXISTS gold_daily_obt AS
SELECT f.user_id, p.platform, p.name AS platform_name, d.date, d.year, d.month, d.weekday_name, d.is_weekend,
       f.followers, f.views, f.likes, f.comments
FROM fact_daily f JOIN dim_platform p ON p.platform_key=f.platform_key JOIN dim_date d ON d.date_key=f.date_key;
CREATE VIEW IF NOT EXISTS gold_content_obt AS
SELECT c.user_id, p.platform, p.name AS platform_name, c.content_id, c.title, d.date AS published_date, d.weekday_name,
       f.views, f.likes, f.comments, f.shares, (f.likes+f.comments+f.shares) AS interactions,
       CASE WHEN f.views>0 THEN ROUND(100.0*(f.likes+f.comments+f.shares)/f.views,2) ELSE 0 END AS engagement_rate
FROM fact_content f JOIN dim_content c ON c.content_key=f.content_key
JOIN dim_platform p ON p.platform_key=c.platform_key JOIN dim_date d ON d.date_key=f.date_key;
"""

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(config.DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

def close_db(e=None):
    d = g.pop("db", None)
    if d:
        d.close()

def init_db():
    c = sqlite3.connect(config.DB_PATH)
    c.executescript(SCHEMA)
    for i, (k, v) in enumerate(config.PLATFORMS.items(), 1):
        c.execute("INSERT OR IGNORE INTO dim_platform VALUES(?,?,?,?)", (i, k, v["name"], v["color"]))
    def addcol(t, col, ddl):
        if col not in [r[1] for r in c.execute(f"PRAGMA table_info({t})")]:
            c.execute(f"ALTER TABLE {t} ADD COLUMN {ddl}"); return True
    if addcol("users", "verified", "verified INTEGER DEFAULT 0"):
        c.execute("UPDATE users SET verified=1")   # existing users are not locked out
    addcol("dq_log", "fixes", "fixes TEXT")
    addcol("users", "code_hash", "code_hash TEXT")
    addcol("users", "code_expires", "code_expires REAL")
    addcol("users", "code_tries", "code_tries INTEGER DEFAULT 0")
    c.commit(); c.close()

def ensure_dates(db, dates):
    import datetime as dt
    rows = []
    for s in dates:
        d = dt.date.fromisoformat(s)
        rows.append((int(s.replace("-", "")), s, d.year, d.month, d.day, calendar.day_name[d.weekday()], int(d.weekday() >= 5)))
    db.executemany("INSERT OR IGNORE INTO dim_date VALUES(?,?,?,?,?,?,?)", rows)
