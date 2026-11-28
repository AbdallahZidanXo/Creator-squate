import csv, hmac, io, json, secrets, time, urllib.parse, requests
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, g, abort
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import config, db as dbm, connectors, analytics, mailer
from etl import bronze, run_pipeline

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.teardown_appcontext(dbm.close_db)
dbm.init_db()
ser = URLSafeTimedSerializer(config.SECRET_KEY, salt="email-verify")

def seed_default_user():
    """Verified default account with demo data on every platform, so the dashboard is usable without email setup."""
    if not config.ENABLE_DEFAULT_USER:
        return
    with app.app_context():
        db = dbm.get_db()
        u = db.execute("SELECT id FROM users WHERE email=?", (config.DEFAULT_USER,)).fetchone()
        if u:
            return
        uid = db.execute("INSERT INTO users(name,email,password_hash,verified) VALUES(?,?,?,1)",
                         ("Admin", config.DEFAULT_USER, generate_password_hash(config.DEFAULT_PASSWORD))).lastrowid
        db.commit()
        if config.ALLOW_DEMO:
            for p in config.PLATFORMS:
                upsert_account(uid, p, "demo"); sync(uid, p)

# ---------- helpers ----------
def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if "uid" not in session:
            return redirect(url_for("login"))
        return f(*a, **k)
    return w

@app.before_request
def same_host():
    """Cookies are per-host: 127.0.0.1 and localhost are different sites. Keep the user on BASE_URL's host."""
    bh = urllib.parse.urlparse(config.BASE_URL).hostname
    rh = request.host.split(":")[0]
    if request.method == "GET" and rh != bh and {rh, bh} <= {"localhost", "127.0.0.1"}:
        return redirect(config.BASE_URL + request.full_path.rstrip("?"))

@app.errorhandler(400)
def bad_request(e):
    flash("Your session expired or the form was invalid. Please try again.")
    return redirect(request.referrer or url_for("home"))

@app.before_request
def csrf():
    if request.method == "POST":
        if not session.get("csrf") or request.form.get("csrf") != session["csrf"]:
            abort(400, "Bad CSRF token")

@app.context_processor
def ctx():
    session.setdefault("csrf", secrets.token_hex(16))
    return {"csrf": session["csrf"], "user_name": session.get("name"), "P": config.PLATFORMS, "NAMES": {k: v["name"] for k, v in config.PLATFORMS.items()}, "COLORS": {k: v["color"] for k, v in config.PLATFORMS.items()}}

def accounts(uid):
    return {a["platform"]: a for a in dbm.get_db().execute("SELECT * FROM accounts WHERE user_id=?", (uid,))}

def sync(uid, platform):
    db = dbm.get_db()
    acc = db.execute("SELECT * FROM accounts WHERE user_id=? AND platform=?", (uid, platform)).fetchone()
    if acc["mode"] == "demo":
        db.execute("DELETE FROM bronze_raw WHERE user_id=? AND platform=? AND source='demo'", (uid, platform))
        bronze.load(db, uid, platform, "demo", connectors.demo(platform, uid))
    elif acc["mode"] == "public":
        recs, ext, name = connectors.yt_public(config.YOUTUBE_API_KEY, acc["external_id"])
        bronze.load(db, uid, platform, "api", recs)
        db.execute("UPDATE accounts SET external_id=?, display_name=? WHERE id=?", (ext, name, acc["id"]))
    else:
        tok = connectors.ensure_token(db, acc)
        recs, ext, name = connectors.fetch(platform, tok)
        bronze.load(db, uid, platform, "api", recs)
        db.execute("UPDATE accounts SET external_id=?, display_name=? WHERE id=?", (ext, name, acc["id"]))
    run_pipeline(db, uid)
    db.execute("UPDATE accounts SET last_sync=datetime('now') WHERE id=?", (acc["id"],))
    db.commit()

def upsert_account(uid, platform, mode, **kw):
    db = dbm.get_db()
    db.execute("INSERT OR IGNORE INTO accounts(user_id,platform,mode) VALUES(?,?,?)", (uid, platform, mode))
    sets = ", ".join(f"{k}=?" for k in kw)
    db.execute(f"UPDATE accounts SET mode=?{', ' + sets if sets else ''} WHERE user_id=? AND platform=?", [mode, *kw.values(), uid, platform])
    db.commit()

seed_default_user()

# ---------- auth ----------
@app.route("/")
def home():
    return render_template("home.html")

def _hash_code(email, code):
    return hmac.new(config.SECRET_KEY.encode(), f"{email}:{code}".encode(), "sha256").hexdigest()

def send_verification(email):
    """Make a fresh 6-digit code (valid 10 min, 5 tries), store only its hash, and email it."""
    code = f"{secrets.randbelow(10**6):06d}"
    db = dbm.get_db()
    db.execute("UPDATE users SET code_hash=?, code_expires=?, code_tries=0 WHERE email=?", (_hash_code(email, code), time.time() + 600, email))
    db.commit()
    text = f"Your Creator Square verification code is: {code}\n\nIt is valid for 10 minutes. If you did not sign up, ignore this email."
    html = (f'<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;border:1px solid #e3e6ee;border-radius:12px">'
            f'<h2 style="margin:0 0 12px;color:#1c2536">Your verification code</h2><p style="color:#4a5568">Enter this code in Creator Square to confirm your email:</p>'
            f'<p style="font-size:34px;letter-spacing:8px;font-weight:700;color:#1c2536;margin:16px 0">{code}</p>'
            f'<p style="color:#8b95ab;font-size:12px">Valid for 10 minutes. If you did not sign up, ignore this email.</p></div>')
    return mailer.send(email, f"{code} is your Creator Square code", text, html)

def try_send(email):
    try:
        if send_verification(email) is False:
            flash("Email sending is not set up yet (see SMTP_* in .env), so the code was printed in the terminal where the app runs.")
        else:
            flash(f"We sent a 6-digit code to {email}. Check your inbox (and Spam).")
    except Exception as ex:
        flash(f"Could not send the email: {ex}")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        n, e, p = request.form["name"].strip(), request.form["email"].strip().lower(), request.form["password"]
        db = dbm.get_db()
        old = db.execute("SELECT * FROM users WHERE email=?", (e,)).fetchone()
        if not n or "@" not in e or len(p) < 6:
            flash("Enter a name, a valid email and a password of 6+ characters.")
        elif old and old["verified"]:
            flash("This email is already registered. Please log in.")
        else:
            if old:   # registered before but never confirmed: refresh the details
                db.execute("UPDATE users SET name=?, password_hash=? WHERE id=?", (n, generate_password_hash(p), old["id"]))
                uid = old["id"]
            else:
                uid = db.execute("INSERT INTO users(name,email,password_hash,verified) VALUES(?,?,?,?)",
                                 (n, e, generate_password_hash(p), 0 if config.REQUIRE_VERIFY else 1)).lastrowid
            db.commit()
            session.clear()
            if not config.REQUIRE_VERIFY:
                session.update(uid=uid, name=n)
                return redirect(url_for("connect"))
            session["pending_email"] = e; session["last_sent"] = time.time()
            try_send(e)
            return redirect(url_for("verify_sent"))
    return render_template("register.html")

@app.route("/verify-sent")
def verify_sent():
    if not session.get("pending_email"):
        return redirect(url_for("login"))
    return render_template("verify.html", email=session["pending_email"])

@app.route("/resend", methods=["POST"])
def resend():
    e = session.get("pending_email")
    if not e:
        return redirect(url_for("login"))
    if time.time() - session.get("last_sent", 0) < 60:
        flash("Please wait a minute before asking for another code.")
    else:
        session["last_sent"] = time.time(); try_send(e)
    return redirect(url_for("verify_sent"))

@app.route("/verify-code", methods=["POST"])
def verify_code():
    e = session.get("pending_email")
    if not e:
        return redirect(url_for("login"))
    db = dbm.get_db()
    u = db.execute("SELECT * FROM users WHERE email=?", (e,)).fetchone()
    code = "".join(ch for ch in request.form.get("code", "") if ch.isdigit())
    if not u:
        flash("Account not found. Please register again.")
        return redirect(url_for("register"))
    if not u["code_hash"] or (u["code_expires"] or 0) < time.time():
        flash("The code expired. Press 'Send a new code'.")
    elif (u["code_tries"] or 0) >= 5:
        flash("Too many wrong attempts. Press 'Send a new code'.")
    elif not hmac.compare_digest(u["code_hash"], _hash_code(e, code)):
        db.execute("UPDATE users SET code_tries=COALESCE(code_tries,0)+1 WHERE id=?", (u["id"],)); db.commit()
        flash("Wrong code. Try again.")
    else:
        db.execute("UPDATE users SET verified=1, code_hash=NULL, code_expires=NULL, code_tries=0 WHERE id=?", (u["id"],)); db.commit()
        session.clear(); session.update(uid=u["id"], name=u["name"])
        flash("Email confirmed. Welcome to Creator Square!")
        return redirect(url_for("connect"))
    return redirect(url_for("verify_sent"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        e = request.form["email"].strip().lower()
        u = dbm.get_db().execute("SELECT * FROM users WHERE email=?", (e,)).fetchone()
        if u and check_password_hash(u["password_hash"], request.form["password"]):
            if not u["verified"]:
                session.clear(); session["pending_email"] = e; session["last_sent"] = time.time()
                try_send(e)
                return redirect(url_for("verify_sent"))
            session.clear(); session.update(uid=u["id"], name=u["name"])
            return redirect(url_for("dashboard"))
        flash("Wrong email or password.")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))

# ---------- connect / sync ----------
@app.route("/connect")
@login_required
def connect():
    live = {p: config.is_live(p) for p in config.PLATFORMS}
    return render_template("connect.html", acc=accounts(session["uid"]), live=live, allow_demo=config.ALLOW_DEMO, yt_key=bool(config.YOUTUBE_API_KEY), setup=config.setup_info())

@app.route("/connect/<p>", methods=["POST"])
@login_required
def connect_start(p):
    if p not in config.PLATFORMS:
        abort(404)
    mode = request.form.get("mode")
    if mode == "demo" and config.ALLOW_DEMO:
        try:
            upsert_account(session["uid"], p, "demo")
            sync(session["uid"], p)
        except Exception as ex:
            flash(f"Could not load demo data for {config.PLATFORMS[p]['name']}: {ex}")
            return redirect(url_for("connect"))
        flash(f"{config.PLATFORMS[p]['name']} connected with demo data.")
        return redirect(url_for("dashboard"))
    if not config.is_live(p):
        flash(f"Add the {p} API keys to .env first.")
        return redirect(url_for("connect"))
    c = config.PLATFORMS[p]; cid, _ = config.creds(p)
    session["oauth_state"] = state = secrets.token_urlsafe(16)
    q = {c["id_param"]: cid, "redirect_uri": f"{config.BASE_URL}/callback/{p}", "response_type": "code", "state": state,
         "scope": ("," if p in ("tiktok", "facebook", "instagram") else " ").join(c["scopes"]), **c["extra"]}
    return redirect(c["auth_url"] + "?" + urllib.parse.urlencode(q))

@app.route("/connect/youtube/public", methods=["POST"])
@login_required
def connect_youtube_public():
    if not config.YOUTUBE_API_KEY:
        flash("Add YOUTUBE_API_KEY to .env first.")
        return redirect(url_for("connect"))
    try:
        _, ext, name = connectors.yt_public(config.YOUTUBE_API_KEY, request.form.get("ref", ""))
        upsert_account(session["uid"], "youtube", "public", external_id=ext, display_name=name)
        sync(session["uid"], "youtube")
        flash(f"Connected {name} (public data).")
    except requests.HTTPError as ex:
        flash(f"YouTube refused the request: {ex.response.text[:220]}")
        return redirect(url_for("connect"))
    except Exception as ex:
        flash(f"Could not connect: {ex}")
        return redirect(url_for("connect"))
    return redirect(url_for("dashboard"))

@app.route("/callback/<p>")
@login_required
def callback(p):
    if p not in config.PLATFORMS:
        abort(404)
    c = config.PLATFORMS[p]
    if request.args.get("error"):
        flash(f"{c['name']} said: {request.args.get('error_description') or request.args['error']}")
        return redirect(url_for("connect"))
    if request.args.get("state") != session.pop("oauth_state", None) or "code" not in request.args:
        flash("The login session was lost. Open the site only through the same address as BASE_URL in .env, then try again.")
        return redirect(url_for("connect"))
    cid, sec = config.creds(p)
    try:
        r = requests.post(c["token_url"], data={c["id_param"]: cid, "client_secret": sec, "code": request.args["code"],
                          "grant_type": "authorization_code", "redirect_uri": f"{config.BASE_URL}/callback/{p}"}, timeout=30)
        r.raise_for_status(); j = r.json()
        if p in ("facebook", "instagram"):  # swap the short-lived Meta token for a ~60-day one
            lr = requests.get(c["token_url"], params={"grant_type": "fb_exchange_token", "client_id": cid, "client_secret": sec,
                                                      "fb_exchange_token": j["access_token"]}, timeout=30)
            if lr.ok: j = lr.json()
        upsert_account(session["uid"], p, "live", access_token=j["access_token"], refresh_token=j.get("refresh_token"),
                       expires_at=time.time() + int(j.get("expires_in", 3600)))
        sync(session["uid"], p)
        flash(f"{c['name']} connected.")
    except requests.HTTPError as ex:
        flash(f"Could not connect {c['name']}: {ex.response.text[:200]}")
        return redirect(url_for("connect"))
    except Exception as ex:
        flash(f"Could not connect {c['name']}: {ex}")
        return redirect(url_for("connect"))
    return redirect(url_for("dashboard"))

@app.route("/sync/<p>", methods=["POST"])
@login_required
def sync_route(p):
    uid = session["uid"]
    targets = list(accounts(uid)) if p == "all" else [p]
    for t in targets:
        try:
            sync(uid, t)
        except Exception as e:
            flash(f"Sync failed for {t}: {e}")
    flash("Data refreshed.")
    return redirect(request.referrer or url_for("dashboard"))

@app.route("/disconnect/<p>", methods=["POST"])
@login_required
def disconnect(p):
    db = dbm.get_db(); uid = session["uid"]
    db.execute("DELETE FROM accounts WHERE user_id=? AND platform=?", (uid, p))
    db.execute("DELETE FROM bronze_raw WHERE user_id=? AND platform=?", (uid, p))
    run_pipeline(db, uid)
    return redirect(url_for("connect"))

@app.route("/upload", methods=["POST"])
@login_required
def upload():
    """CSV columns: platform,content_id,title,published_at,views,likes,comments,shares -> Bronze (source=csv)."""
    f = request.files.get("file")
    if not f:
        flash("Choose a CSV file.")
        return redirect(url_for("connect"))
    rows = list(csv.DictReader(io.StringIO(f.read().decode("utf-8-sig"))))
    db = dbm.get_db(); uid = session["uid"]
    for plat in {(r.get("platform") or "").strip().lower() for r in rows}:
        part = [{"kind": "content", "data": {"id": r.get("content_id"), "title": r.get("title"), "published_at": r.get("published_at"),
                 "views": r.get("views"), "likes": r.get("likes"), "comments": r.get("comments"), "shares": r.get("shares")}}
                for r in rows if (r.get("platform") or "").strip().lower() == plat]
        bronze.load(db, uid, plat, "csv", part)
    run_pipeline(db, uid)
    flash(f"Imported {len(rows)} rows (invalid rows are dropped in Silver).")
    return redirect(url_for("dashboard"))

# ---------- dashboard ----------
@app.route("/dashboard")
@login_required
def dashboard():
    acc = accounts(session["uid"])
    if not acc:
        return redirect(url_for("connect"))
    dq = dbm.get_db().execute("SELECT * FROM dq_log WHERE user_id=? ORDER BY id DESC LIMIT 1", (session["uid"],)).fetchone()
    return render_template("dashboard.html", acc=acc, dq=dq)

@app.route("/pipeline")
@login_required
def pipeline():
    db = dbm.get_db(); u = session["uid"]
    one = lambda q, *a: db.execute(q, a).fetchone()[0]
    dq = db.execute("SELECT * FROM dq_log WHERE user_id=? ORDER BY id DESC LIMIT 1", (u,)).fetchone()
    fixes = json.loads(dq["fixes"]) if dq and dq["fixes"] else {}
    rejects = db.execute("SELECT * FROM silver_rejects WHERE user_id=? LIMIT 50", (u,)).fetchall()
    src = db.execute("SELECT source, COUNT(*) n FROM bronze_raw WHERE user_id=? GROUP BY source", (u,)).fetchall()
    gold = [("dim_platform", one("SELECT COUNT(*) FROM dim_platform")), ("dim_date", one("SELECT COUNT(*) FROM dim_date")),
            ("dim_content", one("SELECT COUNT(*) FROM dim_content WHERE user_id=?", u)),
            ("fact_content", one("SELECT COUNT(*) FROM fact_content f JOIN dim_content c ON c.content_key=f.content_key WHERE c.user_id=?", u)),
            ("fact_daily", one("SELECT COUNT(*) FROM fact_daily WHERE user_id=?", u))]
    return render_template("pipeline.html", dq=dq, fixes=fixes, rejects=rejects, src=src, gold=gold)

@app.route("/api/dashboard")
@login_required
def api_dashboard():
    p = request.args.get("platform", "all")
    d = int(request.args.get("days", 30)) if request.args.get("days", "30").isdigit() else 30
    return jsonify(analytics.dashboard(dbm.get_db(), session["uid"], p if p in config.PLATFORMS else "all", d))

if __name__ == "__main__":
    app.run(debug=True)
