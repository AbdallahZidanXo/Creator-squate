"""Data sources. Live = real platform APIs (need keys in .env). Demo = generated data with ~10% dirty rows."""
import random, re, time, datetime as dt, requests
import config

def R(kind, data):
    return {"kind": kind, "data": data}

def _get(url, token=None, params=None, json_body=None):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    r = requests.post(url, headers=h, params=params, json=json_body, timeout=30) if json_body is not None \
        else requests.get(url, headers=h, params=params, timeout=30)
    r.raise_for_status()
    return r.json()

# ---------------- OAuth helpers ----------------
def ensure_token(db, acc):
    """Refresh expired tokens when a refresh_token exists (Google, TikTok)."""
    if acc["mode"] != "live" or not acc["refresh_token"] or (acc["expires_at"] or 0) > time.time() + 60:
        return acc["access_token"]
    p = acc["platform"]; cid, sec = config.creds(p); c = config.PLATFORMS[p]
    r = requests.post(c["token_url"], data={c["id_param"]: cid, "client_secret": sec, "grant_type": "refresh_token",
                                            "refresh_token": acc["refresh_token"]}, timeout=30)
    r.raise_for_status(); j = r.json()
    tok = j["access_token"]
    db.execute("UPDATE accounts SET access_token=?, expires_at=? WHERE id=?",
               (tok, time.time() + int(j.get("expires_in", 3600)), acc["id"]))
    db.commit()
    return tok

# ---------------- Live fetchers (return records, external_id, display_name) ----------------
def fetch(platform, token):
    return {"youtube": _yt, "facebook": _fb, "instagram": _ig, "tiktok": _tt}[platform](token)

def _today(): return dt.date.today()

def _yt(tok):
    ch = _get("https://www.googleapis.com/youtube/v3/channels", tok,
              {"part": "snippet,statistics,contentDetails", "mine": "true"})["items"][0]
    recs = [R("daily", {"day": _today().isoformat(), "subscriberCount": ch["statistics"].get("subscriberCount")})]
    up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = _get("https://www.googleapis.com/youtube/v3/playlistItems", tok,
                 {"part": "contentDetails", "playlistId": up, "maxResults": 50}).get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    if ids:
        for v in _get("https://www.googleapis.com/youtube/v3/videos", tok, {"part": "snippet,statistics", "id": ",".join(ids)})["items"]:
            s = v["statistics"]
            recs.append(R("content", {"id": v["id"], "title": v["snippet"]["title"], "publishedAt": v["snippet"]["publishedAt"],
                                      "viewCount": s.get("viewCount"), "likeCount": s.get("likeCount"), "commentCount": s.get("commentCount")}))
    for metrics in ("views,likes,comments",):
        try:
            rep = _get("https://youtubeanalytics.googleapis.com/v2/reports", tok,
                       {"ids": "channel==MINE", "startDate": (_today() - dt.timedelta(days=90)).isoformat(),
                        "endDate": _today().isoformat(), "metrics": metrics, "dimensions": "day", "sort": "day"})
            cols = [c["name"] for c in rep["columnHeaders"]]
            recs += [R("daily", dict(zip(cols, row))) for row in rep.get("rows", [])]
            break
        except requests.HTTPError:
            continue
    return recs, ch["id"], ch["snippet"]["title"]

def yt_public(key, ref):
    """Public channel data with a plain API key (no login). ref = @handle, channel URL or channel id (UC...)."""
    ref = ref.strip()
    p = {"part": "snippet,statistics,contentDetails", "key": key}
    m, h = re.search(r"(UC[\w-]{20,})", ref), re.search(r"@([\w.\-]+)", ref)
    if m: p["id"] = m.group(1)
    else: p["forHandle"] = "@" + (h.group(1) if h else ref.strip("/ @"))
    items = _get("https://www.googleapis.com/youtube/v3/channels", None, p).get("items")
    if not items:
        raise RuntimeError("Channel not found. Use the @handle or the full channel URL.")
    ch = items[0]; k = {"key": key}
    recs = [R("daily", {"day": _today().isoformat(), "subscriberCount": ch["statistics"].get("subscriberCount")})]
    up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [i["contentDetails"]["videoId"] for i in _get("https://www.googleapis.com/youtube/v3/playlistItems", None,
           {"part": "contentDetails", "playlistId": up, "maxResults": 50, **k}).get("items", [])]
    if ids:
        for v in _get("https://www.googleapis.com/youtube/v3/videos", None, {"part": "snippet,statistics", "id": ",".join(ids), **k})["items"]:
            s = v["statistics"]
            recs.append(R("content", {"id": v["id"], "title": v["snippet"]["title"], "publishedAt": v["snippet"]["publishedAt"],
                                      "viewCount": s.get("viewCount"), "likeCount": s.get("likeCount"), "commentCount": s.get("commentCount")}))
    return recs, ch["id"], ch["snippet"]["title"]

def _fb_page(tok, fields):
    pages = _get(f"https://graph.facebook.com/{config.FB_V}/me/accounts", params={"access_token": tok, "fields": fields}).get("data", [])
    if not pages:
        raise RuntimeError("No Facebook Page found for this account")
    return pages[0]

def _fb(tok):
    pg = _fb_page(tok, "id,name,access_token,followers_count,fan_count")
    pt, pid = pg["access_token"], pg["id"]
    recs = [R("daily", {"date": _today().isoformat(), "followers_count": pg.get("followers_count", pg.get("fan_count"))})]
    posts = _get(f"https://graph.facebook.com/{config.FB_V}/{pid}/posts", params={
        "access_token": pt, "limit": 50,
        "fields": "id,message,created_time,shares,comments.summary(true).limit(0),reactions.summary(true).limit(0)"}).get("data", [])
    for p in posts:
        recs.append(R("content", {"id": p["id"], "message": p.get("message", ""), "created_time": p["created_time"],
                                  "shares": p.get("shares", {}).get("count", 0),
                                  "comments": p.get("comments", {}).get("summary", {}).get("total_count", 0),
                                  "reactions": p.get("reactions", {}).get("summary", {}).get("total_count", 0)}))
    try:  # metric names change often at Meta: configurable via FB_VIEWS_METRIC in .env
        ins = _get(f"https://graph.facebook.com/{config.FB_V}/{pid}/insights", params={
            "access_token": pt, "metric": config.FB_VIEWS_METRIC, "period": "day",
            "since": int(time.time()) - 86400 * 90, "until": int(time.time())}).get("data", [])
        for m in ins:
            for v in m.get("values", []):
                recs.append(R("daily", {"date": v["end_time"], config.FB_VIEWS_METRIC: v["value"]}))
    except requests.HTTPError:
        pass
    return recs, pid, pg["name"]

def _ig(tok):
    pg = _fb_page(tok, "id,name,access_token,instagram_business_account{id,username,followers_count}")
    ig = pg.get("instagram_business_account")
    if not ig:
        raise RuntimeError("No Instagram Business account linked to your Facebook Page")
    pt, iid = pg["access_token"], ig["id"]
    recs = [R("daily", {"date": _today().isoformat(), "followers_count": ig.get("followers_count")})]
    media = _get(f"https://graph.facebook.com/{config.FB_V}/{iid}/media", params={
        "access_token": pt, "limit": 25, "fields": "id,caption,timestamp,like_count,comments_count"}).get("data", [])
    for m in media:
        rec = {"id": m["id"], "caption": m.get("caption", ""), "timestamp": m["timestamp"],
               "like_count": m.get("like_count", 0), "comments_count": m.get("comments_count", 0)}
        try:
            for x in _get(f"https://graph.facebook.com/{config.FB_V}/{m['id']}/insights",
                          params={"access_token": pt, "metric": "views"}).get("data", []):
                rec["views"] = x["values"][0]["value"]
        except requests.HTTPError:
            pass
        recs.append(R("content", rec))
    try:
        for m in _get(f"https://graph.facebook.com/{config.FB_V}/{iid}/insights", params={
                "access_token": pt, "metric": "views", "period": "day",
                "since": int(time.time()) - 86400 * 30, "until": int(time.time())}).get("data", []):
            for v in m.get("values", []):
                recs.append(R("daily", {"date": v["end_time"], "views": v["value"]}))
    except requests.HTTPError:
        pass
    return recs, iid, ig.get("username", pg["name"])

def _tt(tok):
    u = _get("https://open.tiktokapis.com/v2/user/info/", tok,
             {"fields": "open_id,display_name,follower_count,likes_count,video_count"})["data"]["user"]
    recs = [R("daily", {"date": _today().isoformat(), "follower_count": u.get("follower_count")})]
    vids = _get("https://open.tiktokapis.com/v2/video/list/", tok,
                {"fields": "id,title,create_time,view_count,like_count,comment_count,share_count"},
                json_body={"max_count": 20}).get("data", {}).get("videos", [])
    recs += [R("content", v) for v in vids]
    return recs, u.get("open_id"), u.get("display_name")

# ---------------- Demo data ----------------
NAT = {  # native field names per platform (same names the real APIs use)
    "youtube": (("id", "title", "publishedAt", "viewCount", "likeCount", "commentCount", None), ("day", "subscriberCount", "views", "likes", "comments")),
    "facebook": (("id", "message", "created_time", "impressions", "reactions", "comments", "shares"), ("date", "followers_count", "page_media_view", "reactions", "comments")),
    "instagram": (("id", "caption", "timestamp", "views", "like_count", "comments_count", "shares"), ("date", "followers_count", "views", "likes", "comments")),
    "tiktok": (("id", "title", "create_time", "view_count", "like_count", "comment_count", "share_count"), ("date", "follower_count", "views", "likes", "comments")),
}
PROFILE = {"youtube": (52000, 9000), "facebook": (31000, 5200), "instagram": (68000, 11000), "tiktok": (120000, 26000)}
TOPICS = ["How I grew my channel", "5 editing tricks", "Behind the scenes", "Q&A with you", "My daily setup", "Mistakes beginners make",
          "Trying viral trends", "Studio tour", "Collab day", "Honest gear review", "Weekly vlog", "Free tools I use"]

def _dirty(rec, rng, date_key, text_key, rate=0.10):
    if rng.random() >= rate:
        return [rec]
    r = dict(rec); kind = rng.choice(["str", "neg", "null", "date", "title", "dup"])
    nums = [k for k, v in r.items() if isinstance(v, (int, float)) and k != date_key]
    big = [k for k in nums if r[k] >= 1000]
    if kind == "str" and big:
        k = rng.choice(big); r[k] = f"{r[k] / 1000:.1f}K"
    elif kind == "neg" and nums:
        k = rng.choice(nums); r[k] = -abs(r[k]) - 1
    elif kind == "null" and nums:
        r[rng.choice(nums)] = None
    elif kind == "date":
        r[date_key] = "unknown" if rng.random() < 0.5 else dt.date.fromisoformat(str(r[date_key])[:10]).strftime("%d/%m/%Y") if "-" in str(r[date_key]) else "unknown"
    elif kind == "title" and text_key:
        r[text_key] = "   " + str(r.get(text_key, "")) + "  " if rng.random() < 0.5 else ""
    elif kind == "dup":
        return [r, dict(r)]
    return [r]

def demo(platform, user_id):
    rng = random.Random(f"{user_id}-{platform}-{_today().isoformat()}")
    (ci, ct, cp, cv, cl, cc, cs), (di, df, dv, dl, dc) = NAT[platform][0], NAT[platform][1]
    f0, v0 = PROFILE[platform]; f = f0; recs = []
    for i in range(90, -1, -1):
        d = _today() - dt.timedelta(days=i)
        v = int(v0 * (1 + 0.25 * (i % 7 in (5, 6)) + 0.002 * (90 - i)) * rng.uniform(0.7, 1.35))
        f += int(rng.gauss(f0 * 0.0012, f0 * 0.0006))
        row = {di: d.isoformat(), df: f, dv: v, dl: int(v * rng.uniform(0.04, 0.09)), dc: int(v * rng.uniform(0.004, 0.012))}
        recs += [R("daily", x) for x in _dirty(row, rng, di, None)]
    for n in range(26):
        d = _today() - dt.timedelta(days=rng.randint(1, 88)); v = int(rng.lognormvariate(10.2, 0.8) * v0 / 15000 + 500)
        row = {ci: f"{platform[:2]}_{n:03d}", ct: f"{rng.choice(TOPICS)} #{n + 1}",
               cp: int(dt.datetime.combine(d, dt.time(12)).timestamp()) if platform == "tiktok" else d.isoformat() + "T12:00:00Z",
               cv: v, cl: int(v * rng.uniform(0.03, 0.12)), cc: int(v * rng.uniform(0.003, 0.02))}
        if cs:
            row[cs] = int(v * rng.uniform(0.005, 0.03))
        recs += [R("content", x) for x in _dirty(row, rng, cp, ct)]
    return recs
