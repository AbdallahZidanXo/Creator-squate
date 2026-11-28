"""Database audit: integrity, orphans, duplicates, silver==gold, user isolation, live-like data (no daily series)."""
import os, sys, tempfile, datetime as dt
os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db")
import sqlite3, db as dbm, config, connectors, analytics
from etl import bronze, run_pipeline
dbm.init_db()
db = sqlite3.connect(config.DB_PATH); db.row_factory = sqlite3.Row
for uid in (1, 2):
    for p in (["youtube", "tiktok"] if uid == 2 else config.PLATFORMS):
        bronze.load(db, uid, p, "demo", connectors.demo(p, uid))
    run_pipeline(db, uid)
q = lambda s, *a: db.execute(s, a).fetchall()
n = lambda s, *a: q(s, *a)[0][0]
bad = 0
def check(name, ok, info=""):
    global bad; bad += (not ok); print(("PASS " if ok else "FAIL "), name, info)
check("sqlite integrity_check", n("PRAGMA integrity_check") == "ok")
check("fact_daily has no orphan dates", n("SELECT COUNT(*) FROM fact_daily f LEFT JOIN dim_date d ON d.date_key=f.date_key WHERE d.date_key IS NULL") == 0)
check("fact_content has no orphan dates", n("SELECT COUNT(*) FROM fact_content f LEFT JOIN dim_date d ON d.date_key=f.date_key WHERE d.date_key IS NULL") == 0)
check("fact_content has no orphan content", n("SELECT COUNT(*) FROM fact_content f LEFT JOIN dim_content c ON c.content_key=f.content_key WHERE c.content_key IS NULL") == 0)
check("dim_content platform keys valid", n("SELECT COUNT(*) FROM dim_content c LEFT JOIN dim_platform p ON p.platform_key=c.platform_key WHERE p.platform_key IS NULL") == 0)
check("no duplicate fact_daily rows", n("SELECT COUNT(*) FROM (SELECT 1 FROM fact_daily GROUP BY user_id,platform_key,date_key HAVING COUNT(*)>1)") == 0)
check("no duplicate fact_content rows", n("SELECT COUNT(*) FROM (SELECT 1 FROM fact_content GROUP BY content_key HAVING COUNT(*)>1)") == 0)
for u in (1, 2):
    check(f"user{u}: silver_daily == fact_daily", n("SELECT COUNT(*) FROM silver_daily WHERE user_id=?", u) == n("SELECT COUNT(*) FROM fact_daily WHERE user_id=?", u))
    check(f"user{u}: silver_content == dim_content == fact_content", n("SELECT COUNT(*) FROM silver_content WHERE user_id=?", u) == n("SELECT COUNT(*) FROM dim_content WHERE user_id=?", u) == n("SELECT COUNT(*) FROM fact_content f JOIN dim_content c USING(content_key) WHERE c.user_id=?", u))
    check(f"user{u}: gold views == silver views", n("SELECT SUM(views) FROM silver_daily WHERE user_id=?", u) == n("SELECT SUM(views) FROM fact_daily WHERE user_id=?", u))
check("no negative numbers in silver", n("SELECT COUNT(*) FROM silver_daily WHERE views<0 OR likes<0 OR comments<0 OR followers<0") + n("SELECT COUNT(*) FROM silver_content WHERE views<0 OR likes<0 OR comments<0 OR shares<0") == 0)
check("no NULL keys / titles", n("SELECT COUNT(*) FROM silver_content WHERE title IS NULL OR published_at IS NULL OR content_id IS NULL") == 0)
check("no future or pre-2005 dates", n("SELECT COUNT(*) FROM silver_daily WHERE date>date('now','+1 day') OR date<'2005-01-01'") == 0)
k1 = analytics.dashboard(db, 1, "all", 30)["kpi"]; k2 = analytics.dashboard(db, 2, "all", 30)["kpi"]
check("user isolation (users see different totals)", k1["views"] != k2["views"], f"u1={k1['views']} u2={k2['views']}")
# live-like platform: only a follower snapshot + videos (TikTok / Facebook / Instagram public APIs give no daily series)
today = dt.date.today()
recs = [{"kind": "daily", "data": {"date": today.isoformat(), "follower_count": 5000}}] + [
    {"kind": "content", "data": {"id": f"v{i}", "title": f"Video {i}", "create_time": int((dt.datetime.now() - dt.timedelta(days=i * 3)).timestamp()),
     "view_count": 1000 * (i + 1), "like_count": 100 * (i + 1), "comment_count": 10 * (i + 1), "share_count": 5}} for i in range(10)]
bronze.load(db, 3, "tiktok", "api", recs); run_pipeline(db, 3)
k = analytics.dashboard(db, 3, "all", 30)["kpi"]
check("live-like account (videos only) shows its views on the dashboard", k["views"] > 0, f"views={k['views']} likes={k['likes']} followers={k['followers']}")
print("\nFAILED CHECKS:", bad)
