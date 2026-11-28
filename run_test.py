import os, re, tempfile, json
os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db")
import app as A
c = A.app.test_client()
tok = lambda path: re.search(r'name="csrf" value="(\w+)"', c.get(path).get_data(as_text=True)).group(1)
print("home", c.get("/").status_code)
# register -> must NOT be logged in until verified
r = c.post("/register", data={"csrf": tok("/register"), "name": "T", "email": "a@gmail.com", "password": "secret1"}); print("register", r.status_code, r.headers["Location"])
print("dashboard before verify ->", c.get("/dashboard").headers.get("Location"))
r = c.post("/login", data={"csrf": tok("/login"), "email": "a@gmail.com", "password": "secret1"}); print("login unverified ->", r.headers["Location"])
print("verify page", c.get("/verify-sent").status_code, "| resend (too soon):", c.post("/resend", data={"csrf": tok("/verify-sent")}).status_code)
import time, re as _re
cx = A.dbm.sqlite3.connect(A.config.DB_PATH)
r = c.post("/verify-code", data={"csrf": tok("/verify-sent"), "code": "000000"}); print("wrong code ->", r.headers["Location"], "| verified:", cx.execute("select verified from users where email='a@gmail.com'").fetchone())
sent = []; A.mailer.send = lambda to, sub, text, html: sent.append(text) or False
with A.app.app_context(): A.send_verification("a@gmail.com")
code = re.search(r"code is: (\d{6})", sent[0]).group(1)
r = c.post("/verify-code", data={"csrf": tok("/verify-sent"), "code": code}); print("right code ->", r.headers["Location"], "| verified:", cx.execute("select verified from users where email='a@gmail.com'").fetchone())

for p in A.config.PLATFORMS:
    r = c.post(f"/connect/{p}", data={"csrf": tok("/connect"), "mode": "demo"}); assert r.status_code == 302, p
print("demo x4 ok; dashboard", c.get("/dashboard").status_code, "| pipeline", c.get("/pipeline").status_code)
h = c.get("/pipeline").get_data(as_text=True)
print("pipeline has fixes table:", "What the cleaning step fixed" in h, "| rejected rows:", "Rows that were rejected" in h)
con = A.dbm.sqlite3.connect(A.config.DB_PATH)
print(con.execute("select rows_in,rows_clean,rows_rejected,rows_duplicate from dq_log order by id desc limit 1").fetchone())
for k, v in json.loads(con.execute("select fixes from dq_log order by id desc limit 1").fetchone()[0]).items(): print(" -", v["n"], k, v["ex"][:1])
print(con.execute("select platform,reason from silver_rejects limit 3").fetchall())
print("bad csrf ->", c.post("/sync/all", data={}).status_code, c.post("/sync/all", data={}).headers.get("Location"))
# 127.0.0.1 vs localhost normalisation
c2 = A.app.test_client(); r = c2.get("/login", base_url="http://127.0.0.1:5000"); print("127.0.0.1 ->", r.status_code, r.headers.get("Location"))
# old DB migration
import sqlite3; p = tempfile.mktemp(); o = sqlite3.connect(p); o.executescript("create table users(id integer primary key,name text,email text unique,password_hash text,created_at text);create table dq_log(id integer primary key,user_id int,run_at text,rows_in int,rows_clean int,rows_rejected int,rows_duplicate int);insert into users(name,email,password_hash) values('Old','o@x.com','h')"); o.commit(); o.close()
A.config.DB_PATH = p; A.dbm.init_db(); o = sqlite3.connect(p); print("migrated old user verified =", o.execute("select verified from users").fetchone())
