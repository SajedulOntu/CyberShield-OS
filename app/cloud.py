"""Opt-in local outbox and private Supabase REST transport.

No cloud credentials persisted. No raw traces, process inventories, names or paths sent.
"""
from __future__ import annotations
import json
import math
import re
import time
import urllib.request
import urllib.error
import uuid
from contextlib import closing
from datetime import datetime, timezone
from app.core import database, BENCH_CONFIG

VERSION = "0.5.2"
BATCH_SIZE = 20

class CloudError(RuntimeError):
    pass

def config(url, key):
    url = url.strip().rstrip("/")
    key = key.strip()
    if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", url):
        raise CloudError("Enter the HTTPS project URL ending in .supabase.co.")
    if not key.startswith("sb_publishable_") or len(key) < 24 or not re.fullmatch(r"[A-Za-z0-9_-]+", key):
        raise CloudError("Use the project's sb_publishable_ key only (not a secret or service-role key).")
    return url, key

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Client:
    def __init__(self, url, key):
        self.url, self.key = config(url, key)
        self.opener = urllib.request.build_opener(NoRedirect())

    def request(self, method, path, body=None, token=None, prefer=None):
        headers = {"apikey": self.key, "Accept": "application/json"}
        if token: headers["Authorization"] = "Bearer " + token
        if prefer: headers["Prefer"] = prefer
        raw = None
        if body is not None:
            raw = json.dumps(body, allow_nan=False, separators=(",", ":")).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url + path, data=raw, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=8) as res:
                data = res.read(1000001)
                if len(data) > 1000000: raise CloudError("Cloud response too large.")
                return json.loads(data) if data else None
        except urllib.error.HTTPError as e:
            code = e.code
            if code == 401: msg = "Authentication failed or session expired. Check credentials and sign in again."
            elif code == 403: msg = "Access denied. Check the SQL schema and row-level security."
            elif code == 404: msg = "Endpoint not found. Run schema.sql and check project URL."
            elif code == 429: msg = "Cloud rate limit reached. Retry later."
            elif 500 <= code: msg = "Supabase is temporarily unavailable."
            else: msg = "Cloud request was rejected. Check project settings, confirmed user and schema."
            raise CloudError(f"HTTP {code}: {msg}") from None
        except (OSError, ValueError):
            raise CloudError("Cloud connection unavailable or invalid response. Your queued data stays local.") from None

    def _session(self, data):
        try:
            return {"token": data["access_token"], "refresh": data["refresh_token"],
                    "owner": str(uuid.UUID(data["user"]["id"])),
                    "expires": time.time()+max(0, float(data["expires_in"])-60)}
        except (KeyError, TypeError, ValueError):
            raise CloudError("Unexpected authentication response.") from None

    def sign_in(self, email, password):
        return self._session(self.request("POST", "/auth/v1/token?grant_type=password",
                                             {"email": email, "password": password}))

    def refresh_if_needed(self, session):
        if time.time() < session["expires"]:
            return session
        updated = self._session(self.request("POST", "/auth/v1/token?grant_type=refresh_token",
                                             {"refresh_token": session["refresh"]}))
        if updated["owner"] != session["owner"]:
            raise CloudError("Unexpected account change. Sign in again.")
        return updated

    def upload(self, rows, session):
        # Idempotent inserts with primary key scoped by owner. No update privilege needed.
        self.request("POST", "/rest/v1/cybershield_records?on_conflict=owner_id,record_id",
                     rows, session["token"], "resolution=ignore-duplicates,return=minimal")

    def recent(self, session):
        return self.request("GET", "/rest/v1/cybershield_records?select=record_id,kind,created_at,received_at&order=created_at.desc&limit=50",
                            token=session["token"]) or []

def number(value):
    if isinstance(value, bool) or not isinstance(value, (int,float)) or not math.isfinite(value) or value < 0:
        raise ValueError("Invalid numeric measurement")
    return value

def sanitize(record):
    """Allow-list only known metrics, never free-form strings from benchmark payloads."""
    kind = record["kind"]
    payload = record["payload"]
    if kind in BENCH_CONFIG:
        cfg = BENCH_CONFIG[kind]
        metrics = {}
        for label, k in zip(("baseline", "optimized"), cfg["keys"]):
            item = payload["untraced"][k]
            metrics[label] = {field:number(item[field]) for field in ("ms","cpu_ms","calls")}
        rows = payload.get("trace_call_comparison", [])
        if rows:
            metrics["traced_totals"] = {name:sum(number(row[i]) for row in rows) for i,name in
                enumerate(("baseline_calls","baseline_errors","optimized_calls","optimized_errors"),1)}
            metrics["trace_scope"] = "read_write" if kind in ("file","pipe") else "all_syscalls"
        safe = {"work":cfg["work"],"unit":cfg["unit"], "trials_per_strategy":5, **metrics}
    elif kind == "io_study":
        from app.research import CHUNKS, COUNTERS, TIMES, SUMMARY_KEYS, config
        mode=payload["mode"];size=payload["bytes"];trials=payload["trials"]
        config(mode,size,trials)
        safe={"mode":mode,"bytes":size,"trials":trials,"buffers":{}}
        for chunk in CHUNKS:
            r=payload["results"][str(chunk)]
            safe["buffers"][str(chunk)]={**{k:number(r[k]) for k in COUNTERS+("mib_s",)},
                **{k:{v:number(r[k][v]) for v in SUMMARY_KEYS} for k in TIMES}}
        for k in ("fastest","candidate"):
            if payload[k] not in CHUNKS:raise ValueError("Invalid buffer selection")
            safe[k]=payload[k]
        for k in ("1","4096"):
            row=payload.get("trace",{}).get(k)
            if row:safe.setdefault("traced_totals",{})[k]={field:number(row[field]) for field in ("calls","errors")}
    elif kind == "collector":
        safe = {}
        for name in ("direct","batched","native"):
            runs = payload.get(name, [])
            if runs:
                safe[name] = [{k:number(x[k]) for k in ("ms","visible","complete")} for x in runs]
    else:
        raise ValueError("Unsupported record kind")
    dt = datetime.fromisoformat(record["created_at"])
    if dt.tzinfo is None: raise ValueError("Missing timestamp timezone")
    src_version = record.get("version", "")
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", src_version): raise ValueError("Invalid version")
    return {"record_id":str(uuid.UUID(record["record_id"])), "created_at":dt.isoformat(),
            "kind":kind,"version":src_version,"payload":safe}

def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS cloud_outbox (
       project TEXT NOT NULL, owner TEXT NOT NULL, record_id TEXT NOT NULL,
       body TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
       PRIMARY KEY(project, owner, record_id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS benchmarks (
       record_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, kind TEXT NOT NULL,
       payload TEXT NOT NULL, synced INTEGER NOT NULL DEFAULT 0)""")

def local_records():
    with closing(database()) as db, db:
        init(db)
        rows = db.execute("SELECT payload FROM benchmarks ORDER BY created_at DESC LIMIT 300").fetchall()
    safe = []
    for (raw,) in rows:
        try: safe.append(sanitize(json.loads(raw)))
        except (KeyError,TypeError,ValueError,IndexError,OverflowError): pass
    return safe

def event_summary():
    with closing(database()) as db:
        rows = db.execute("SELECT category, COUNT(*) FROM events GROUP BY category").fetchall()
    # Unknown categories combined without uploading arbitrary strings.
    allowed = {"Native lab","Benchmark","Lab error","CPU warning","Resource warning","Security"}
    counts = {}
    for name,count in rows:
        cat = name if name in allowed else "Other"
        counts[cat] = counts.get(cat,0) + count
    return {"record_id":str(uuid.uuid4()),"created_at":datetime.now(timezone.utc).isoformat(),
            "kind":"event_summary","version":VERSION,"payload":{"counts":counts,"scope":"all_local_events_at_snapshot"}}

def enqueue(project, owner, records):
    with closing(database()) as db, db:
        init(db)
        for r in records:
            body = {**r,"owner_id":owner}
            db.execute("INSERT OR IGNORE INTO cloud_outbox(project,owner,record_id,body) VALUES(?,?,?,?)",
                       (project,owner,r["record_id"],json.dumps(body,allow_nan=False)))

def pending(project, owner):
    with closing(database()) as db, db:
        init(db)
        return [json.loads(x[0]) for x in db.execute(
            "SELECT body FROM cloud_outbox WHERE project=? AND owner=? AND state='pending' ORDER BY rowid LIMIT ?",
            (project,owner,BATCH_SIZE)).fetchall()]

def mark_sent(project, owner, rows):
    with closing(database()) as db, db:
        init(db)
        db.executemany("UPDATE cloud_outbox SET state='sent' WHERE project=? AND owner=? AND record_id=?",
                        [(project,owner,r["record_id"]) for r in rows])

def stats(project,owner):
    with closing(database()) as db, db:
        init(db)
        return dict(db.execute("SELECT state, COUNT(*) FROM cloud_outbox WHERE project=? AND owner=? GROUP BY state",
                               (project,owner)).fetchall())

def discard_pending(project,owner):
    with closing(database()) as db, db:
        init(db)
        db.execute("DELETE FROM cloud_outbox WHERE project=? AND owner=? AND state='pending'", (project,owner))
