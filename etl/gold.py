"""GOLD: star schema (dim_*, fact_*) built from Silver. Dashboard reads only Gold."""
from db import ensure_dates

def run(db, u):
    dates = {r[0] for r in db.execute(
        "SELECT date FROM silver_daily WHERE user_id=? UNION SELECT published_at FROM silver_content WHERE user_id=?", (u, u))}
    ensure_dates(db, dates)
    db.execute("DELETE FROM fact_content WHERE content_key IN (SELECT content_key FROM dim_content WHERE user_id=?)", (u,))
    db.execute("DELETE FROM dim_content WHERE user_id=?", (u,))
    db.execute("DELETE FROM fact_daily WHERE user_id=?", (u,))
    db.execute("""INSERT INTO dim_content(user_id,platform_key,content_id,title,published_at)
      SELECT s.user_id,p.platform_key,s.content_id,s.title,s.published_at FROM silver_content s
      JOIN dim_platform p ON p.platform=s.platform WHERE s.user_id=?""", (u,))
    db.execute("""INSERT INTO fact_content(content_key,date_key,views,likes,comments,shares)
      SELECT c.content_key,CAST(strftime('%Y%m%d',c.published_at) AS INT),s.views,s.likes,s.comments,s.shares
      FROM dim_content c JOIN dim_platform p ON p.platform_key=c.platform_key
      JOIN silver_content s ON s.user_id=c.user_id AND s.platform=p.platform AND s.content_id=c.content_id
      WHERE c.user_id=?""", (u,))
    db.execute("""INSERT INTO fact_daily(user_id,platform_key,date_key,followers,views,likes,comments)
      SELECT s.user_id,p.platform_key,CAST(strftime('%Y%m%d',s.date) AS INT),s.followers,s.views,s.likes,s.comments
      FROM silver_daily s JOIN dim_platform p ON p.platform=s.platform WHERE s.user_id=?""", (u,))
    # Platforms whose API gives no daily series (TikTok, YouTube public key, ...): build the daily view from content,
    # attributing each post's numbers to its publish date (approximation, labelled in the docs).
    for (pk,) in db.execute("""SELECT DISTINCT c.platform_key FROM dim_content c WHERE c.user_id=? AND NOT EXISTS
        (SELECT 1 FROM fact_daily d WHERE d.user_id=c.user_id AND d.platform_key=c.platform_key AND d.views>0)""", (u,)).fetchall():
        for dk, v, l, cm in db.execute("""SELECT f.date_key, SUM(f.views), SUM(f.likes), SUM(f.comments) FROM fact_content f
            JOIN dim_content c ON c.content_key=f.content_key WHERE c.user_id=? AND c.platform_key=? GROUP BY f.date_key""", (u, pk)).fetchall():
            cur = db.execute("UPDATE fact_daily SET views=?,likes=?,comments=? WHERE user_id=? AND platform_key=? AND date_key=?", (v, l, cm, u, pk, dk))
            if cur.rowcount == 0:
                db.execute("INSERT INTO fact_daily(user_id,platform_key,date_key,followers,views,likes,comments) VALUES(?,?,?,0,?,?,?)", (u, pk, dk, v, l, cm))
