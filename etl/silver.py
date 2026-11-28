"""SILVER: parse, clean, type-cast, validate, de-duplicate. Rebuilt from Bronze (idempotent).
Also records WHAT was fixed and WHAT was rejected, so the Pipeline page can show the cleaning."""
import json, re, datetime as dt
import config

CAND = {
    "content_id": ["id", "video_id", "media_id", "post_id"],
    "title": ["title", "caption", "message", "video_description", "name"],
    "published": ["publishedAt", "timestamp", "created_time", "create_time", "published_at", "date"],
    "views": ["viewCount", "views", "view_count", "video_views", "play_count", "impressions", "page_media_view", "page_impressions"],
    "likes": ["likeCount", "like_count", "likes", "reactions"],
    "comments": ["commentCount", "comments_count", "comment_count", "comments"],
    "shares": ["shareCount", "share_count", "shares"],
    "date": ["day", "date", "end_time"],
    "followers": ["followers", "subscriberCount", "followers_count", "follower_count"],
}
RULES = {"text": "Text number (like 1.2K) converted to a real number", "date": "Date format normalized to YYYY-MM-DD",
         "ts": "Unix timestamp converted to a date", "trim": "Extra spaces removed from title",
         "untitled": "Empty title replaced with 'Untitled'", "null": "Missing (null) value filled with 0",
         "dup": "Duplicate rows merged (latest one wins)"}

def pick(d, key):
    for k in CAND[key]:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None

def had_null(d, key):
    return pick(d, key) is None and any(k in d and d[k] in (None, "") for k in CAND[key])

def num(v, f=False):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        x = float(v)
    else:
        s = str(v).strip().lower().replace(",", "").replace("$", "")
        m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*([kmb]?)", s)
        if not m:
            raise ValueError(f"not a valid number: {v!r}")
        x = float(m.group(1)) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[m.group(2)]
    if x < 0:
        raise ValueError(f"negative number: {v!r}")
    return round(x, 2) if f else int(round(x))

def day(v):
    if v is None or v == "":
        raise ValueError("missing date")
    s = str(v).strip()
    if re.fullmatch(r"\d{9,11}(\.\d+)?", s):
        out = dt.datetime.fromtimestamp(float(s), dt.timezone.utc).date()
    elif re.match(r"\d{4}-\d{2}-\d{2}", s):
        out = dt.date.fromisoformat(s[:10])
    else:
        for f in ("%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y", "%b %d, %Y"):
            try:
                out = dt.datetime.strptime(s, f).date(); break
            except ValueError:
                pass
        else:
            raise ValueError(f"invalid date: {v!r}")
    if out > dt.date.today() + dt.timedelta(days=1) or out.year < 2005:
        raise ValueError(f"date out of range: {v!r}")
    return out.isoformat()

def merge(store, key, new):
    cur = store.setdefault(key, {})
    cur.update({k: v for k, v in new.items() if v is not None})

def run(db, user_id):
    rows = db.execute("SELECT * FROM bronze_raw WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
    content, daily, rejects, fx, n_rej = {}, {}, [], {}, 0

    def note(rule, raw, clean):
        e = fx.setdefault(rule, {"n": 0, "ex": []}); e["n"] += 1
        if len(e["ex"]) < 3:
            e["ex"].append([str(raw)[:70], str(clean)[:70]])

    def cnum(v, f=False):
        r = num(v, f)
        if r is not None and isinstance(v, str) and not re.fullmatch(r"\d+(\.\d+)?", v.strip()):
            note(RULES["text"], v, r)
        return r

    def cday(v):
        out = day(v); s = str(v).strip()
        if re.fullmatch(r"\d{9,11}(\.\d+)?", s):
            note(RULES["ts"], s, out)
        elif out != s[:10]:
            note(RULES["date"], s, out)
        return out

    def nulls(d, keys):
        for k in keys:
            if had_null(d, k):
                note(RULES["null"], f"{k} = null", 0)

    for r in rows:
        p = r["platform"]
        try:
            if p not in config.PLATFORMS:
                raise ValueError(f"unknown platform: {p!r}")
            d = json.loads(r["payload"])
            if r["kind"] == "content":
                cid = pick(d, "content_id")
                if cid is None:
                    raise ValueError("missing content id")
                t = pick(d, "title"); tt = str(t).strip() if t is not None else ""
                if t is not None and tt and str(t) != tt:
                    note(RULES["trim"], repr(str(t)), repr(tt))
                if not tt:
                    note(RULES["untitled"], repr(str(t)) if t is not None else "(empty)", "Untitled")
                nulls(d, ("views", "likes", "comments"))
                merge(content, (p, str(cid)), {
                    "title": tt[:200] or None, "published_at": cday(pick(d, "published")),
                    "views": cnum(pick(d, "views")), "likes": cnum(pick(d, "likes")),
                    "comments": cnum(pick(d, "comments")), "shares": cnum(pick(d, "shares"))})
            else:
                nulls(d, ("views", "likes", "comments", "followers"))
                merge(daily, (p, cday(pick(d, "date"))), {
                    "followers": cnum(pick(d, "followers")), "views": cnum(pick(d, "views")),
                    "likes": cnum(pick(d, "likes")), "comments": cnum(pick(d, "comments"))})
        except (ValueError, TypeError, KeyError) as e:
            n_rej += 1
            if len(rejects) < 100:
                rejects.append((user_id, p, r["kind"], str(e)[:120], r["payload"][:300]))
    db.execute("DELETE FROM silver_content WHERE user_id=?", (user_id,))
    db.execute("DELETE FROM silver_daily WHERE user_id=?", (user_id,))
    db.execute("DELETE FROM silver_rejects WHERE user_id=?", (user_id,))
    db.executemany("INSERT INTO silver_rejects(user_id,platform,kind,reason,payload) VALUES(?,?,?,?,?)", rejects)
    db.executemany("INSERT INTO silver_content VALUES(?,?,?,?,?,?,?,?,?)", [
        (user_id, p, cid, v.get("title") or "Untitled", v.get("published_at"), v.get("views", 0), v.get("likes", 0),
         v.get("comments", 0), v.get("shares", 0)) for (p, cid), v in content.items() if v.get("published_at")])
    db.executemany("INSERT INTO silver_daily(user_id,platform,date,followers,views,likes,comments) VALUES(?,?,?,?,?,?,?)", [
        (user_id, p, dd, v.get("followers", 0), v.get("views", 0), v.get("likes", 0), v.get("comments", 0))
        for (p, dd), v in daily.items()])
    clean = len(content) + len(daily)
    dup = max(len(rows) - n_rej - clean, 0)
    if dup:
        note(RULES["dup"], f"{dup} repeated rows", "merged")
        fx[RULES["dup"]]["n"] = dup
    db.execute("INSERT INTO dq_log(user_id,run_at,rows_in,rows_clean,rows_rejected,rows_duplicate,fixes) VALUES(?,?,?,?,?,?,?)",
               (user_id, dt.datetime.now().isoformat(timespec="seconds"), len(rows), clean, n_rej, dup, json.dumps(fx)))
