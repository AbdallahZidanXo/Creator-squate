"""Dashboard numbers. Reads ONLY from the Gold layer (gold_daily_obt / gold_content_obt)."""
import datetime as dt

def dashboard(db, u, platform="all", days=30):
    pf = "" if platform == "all" else " AND platform=?"
    pa = [] if platform == "all" else [platform]
    cut = (dt.date.today() - dt.timedelta(days=days)).isoformat() if days else "2000-01-01"
    rows = db.execute(f"SELECT platform,platform_name,date,followers,views,likes,comments FROM gold_daily_obt "
                      f"WHERE user_id=?{pf} AND date>=? ORDER BY date", [u, *pa, cut]).fetchall()
    dates = sorted({r["date"] for r in rows})
    per, series = {}, {}
    for r in rows:
        p = per.setdefault(r["platform"], {"platform": r["platform"], "name": r["platform_name"], "views": 0, "likes": 0, "comments": 0,
                                           "first_f": None, "last_f": 0})
        p["views"] += r["views"]; p["likes"] += r["likes"]; p["comments"] += r["comments"]
        if r["followers"] > 0:
            p["first_f"] = p["first_f"] or r["followers"]; p["last_f"] = r["followers"]
        s = series.setdefault(r["platform"], {"views": {}, "followers": {}})
        s["views"][r["date"]] = r["views"]
        if r["followers"] > 0:
            s["followers"][r["date"]] = r["followers"]
    cnt = {r["platform"]: r["n"] for r in db.execute(
        f"SELECT platform,COUNT(*) n FROM gold_content_obt WHERE user_id=?{pf} GROUP BY platform", [u, *pa])}
    plats = []
    for k, p in per.items():
        p["engagement"] = round(100 * (p["likes"] + p["comments"]) / p["views"], 2) if p["views"] else 0
        p["growth"] = round(100 * (p["last_f"] - p["first_f"]) / p["first_f"], 2) if p["first_f"] else 0
        p["followers"] = p["last_f"]; p["posts"] = cnt.get(k, 0)
        del p["first_f"], p["last_f"]
        plats.append(p)
    tot = lambda k: sum(p[k] for p in plats)
    kpi = {"followers": tot("followers"), "views": tot("views"), "likes": tot("likes"), "comments": tot("comments"),
           "posts": tot("posts"),
           "engagement": round(100 * (tot("likes") + tot("comments")) / tot("views"), 2) if tot("views") else 0}
    byd = {}
    for r in rows:
        byd.setdefault(r["date"], []).append(r)
    lastf, spark = {}, {k: [] for k in ("followers", "views", "likes", "comments")}
    for d in dates:
        for r in byd[d]:
            if r["followers"] > 0:
                lastf[r["platform"]] = r["followers"]
        spark["followers"].append(sum(lastf.values()))
        for m in ("views", "likes", "comments"):
            spark[m].append(sum(r[m] for r in byd[d]))
    pct = lambda x, y: round(100 * (x - y) / y, 1) if y else None
    delta = {}
    if days:
        pc = (dt.date.today() - dt.timedelta(days=2 * days)).isoformat()
        pr = db.execute(f"SELECT COALESCE(SUM(views),0) v, COALESCE(SUM(likes),0) l, COALESCE(SUM(comments),0) c "
                        f"FROM gold_daily_obt WHERE user_id=?{pf} AND date>=? AND date<?", [u, *pa, pc, cut]).fetchone()
        delta = {"views": pct(kpi["views"], pr["v"]), "likes": pct(kpi["likes"], pr["l"]),
                 "comments": pct(kpi["comments"], pr["c"])}
        pe = 100 * (pr["l"] + pr["c"]) / pr["v"] if pr["v"] else None
        delta["engagement"] = round(kpi["engagement"] - pe, 2) if pe is not None else None
    fl = spark["followers"]
    delta["followers"] = pct(fl[-1], fl[0]) if len(fl) > 1 else None
    top = [dict(r) for r in db.execute(
        f"SELECT platform,platform_name,title,published_date,views,likes,comments,shares,engagement_rate FROM gold_content_obt "
        f"WHERE user_id=?{pf} ORDER BY views DESC, interactions DESC LIMIT 10", [u, *pa])]
    wd = [dict(r) for r in db.execute(
        f"SELECT weekday_name d, ROUND(AVG(views)) v, COUNT(*) n FROM gold_content_obt WHERE user_id=?{pf} "
        f"GROUP BY weekday_name HAVING n>=2 ORDER BY v DESC", [u, *pa])]
    trend = {"dates": dates, "platforms": {k: {m: [series[k][m].get(d) for d in dates] for m in series[k]} for k in series}}
    return {"delta": delta, "spark": spark, "kpi": kpi, "platforms": plats, "trend": trend, "top": top, "insights": insights(plats, top, wd, kpi)}

def insights(plats, top, wd, kpi):
    out = []
    if not plats:
        return ["Connect a platform (or use demo data) to see insights."]
    f = lambda n: f"{int(n):,}"
    b = max(plats, key=lambda p: p["views"])
    if kpi["views"]:
        out.append(f"{b['name']} drives {round(100 * b['views'] / kpi['views'])}% of your views ({f(b['views'])}).")
    g = max(plats, key=lambda p: p["growth"])
    if g["growth"] > 0:
        out.append(f"{g['name']} is your fastest-growing audience: +{g['growth']}% followers in this period.")
    e = max(plats, key=lambda p: p["engagement"])
    if len(plats) > 1 and e["engagement"] > 0:
        out.append(f"Your audience engages most on {e['name']} ({e['engagement']}% vs {kpi['engagement']}% overall).")
    if wd:
        out.append(f"Posts published on {wd[0]['d']} get the most views on average ({f(wd[0]['v'])}); {wd[-1]['d']} the least.")
    if top:
        out.append(f"Top content: \"{top[0]['title']}\" on {top[0]['platform_name']} with {f(top[0]['views'])} views.")
    return out
