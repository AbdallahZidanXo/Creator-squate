"""BRONZE: store raw records exactly as received (JSON), no cleaning."""
import json, datetime as dt

def load(db, user_id, platform, source, records):
    now = dt.datetime.now().isoformat(timespec="seconds")
    db.executemany(
        "INSERT INTO bronze_raw(user_id,platform,source,kind,payload,ingested_at) VALUES(?,?,?,?,?,?)",
        [(user_id, platform, source, r["kind"], json.dumps(r["data"], ensure_ascii=False, default=str), now) for r in records])
    db.commit()
