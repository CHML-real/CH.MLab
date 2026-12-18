"""SQLite library: assets, jobs, projects and each project's timeline."""
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from .config import CFG

DB = Path(CFG["data_dir"]) / "chmlab.db"
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, name TEXT, created REAL);
CREATE TABLE IF NOT EXISTS assets(
  id TEXT PRIMARY KEY, project TEXT, kind TEXT, source TEXT, name TEXT,
  path TEXT, thumb TEXT, parent TEXT, job TEXT, meta TEXT, fav INTEGER DEFAULT 0,
  is_subject INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, project TEXT, status TEXT, prompt_id TEXT, params TEXT,
  progress REAL DEFAULT 0, step TEXT, error TEXT, result TEXT, info TEXT,
  created REAL, started REAL, finished REAL);
CREATE TABLE IF NOT EXISTS timeline(project TEXT, pos INTEGER, asset TEXT);
CREATE TABLE IF NOT EXISTS sequences(
  id TEXT PRIMARY KEY, project TEXT, status TEXT, spec TEXT, idx INTEGER DEFAULT 0,
  assets TEXT DEFAULT '[]', current_job TEXT, error TEXT, notes TEXT, result TEXT, created REAL);
"""


def conn():
    c = sqlite3.connect(DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


with _lock:
    _c = conn()
    _c.executescript(SCHEMA)
    if not _c.execute("SELECT 1 FROM projects").fetchone():
        _c.execute("INSERT INTO projects VALUES(?,?,?)", ("default", "Untitled project", time.time()))
    _c.commit()


def new_id(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _row(r, json_fields=()):
    if r is None:
        return None
    d = dict(r)
    for k in json_fields:
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except Exception:
                pass
    return d


# ---------- projects
def projects():
    with _lock:
        rows = _c.execute("""SELECT p.*, (SELECT COUNT(*) FROM assets a WHERE a.project=p.id) AS count
                             FROM projects p ORDER BY created""").fetchall()
    return [dict(r) for r in rows]


def add_project(name):
    pid = new_id("prj")
    with _lock:
        _c.execute("INSERT INTO projects VALUES(?,?,?)", (pid, name, time.time()))
        _c.commit()
    return pid


# ---------- assets
def add_asset(kind, source, name, path, project="default", thumb=None, parent=None, job=None, meta=None):
    aid = new_id("ast")
    with _lock:
        _c.execute("INSERT INTO assets(id,project,kind,source,name,path,thumb,parent,job,meta,created)"
                   " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (aid, project, kind, source, name, str(path), thumb, parent, job, json.dumps(meta or {}), time.time()))
        _c.commit()
    return aid


def asset(aid):
    with _lock:
        return _row(_c.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone(), ("meta",))


def assets(project=None, kind=None, source=None, q=None, subjects=False, limit=500):
    sql, args = "SELECT * FROM assets WHERE 1=1", []
    if project and project != "all":
        sql += " AND project=?"; args.append(project)
    if kind:
        sql += " AND kind=?"; args.append(kind)
    if source:
        sql += " AND source=?"; args.append(source)
    if subjects:
        sql += " AND is_subject=1"
    if q:
        sql += " AND (name LIKE ? OR meta LIKE ?)"; args += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY created DESC LIMIT ?"; args.append(limit)
    with _lock:
        return [_row(r, ("meta",)) for r in _c.execute(sql, args).fetchall()]


def update_asset(aid, **fields):
    if "meta" in fields:
        fields["meta"] = json.dumps(fields["meta"])
    cols = ", ".join(f"{k}=?" for k in fields)
    with _lock:
        _c.execute(f"UPDATE assets SET {cols} WHERE id=?", (*fields.values(), aid))
        _c.commit()


def delete_asset(aid):
    with _lock:
        _c.execute("DELETE FROM assets WHERE id=?", (aid,))
        _c.execute("DELETE FROM timeline WHERE asset=?", (aid,))
        _c.commit()


def lineage(aid):
    """Ancestors (oldest first) and direct children of an asset."""
    chain, cur, seen = [], asset(aid), set()
    while cur and cur.get("parent") and cur["parent"] not in seen:
        seen.add(cur["parent"])
        cur = asset(cur["parent"])
        if cur:
            chain.insert(0, cur)
    with _lock:
        kids = [_row(r, ("meta",)) for r in _c.execute("SELECT * FROM assets WHERE parent=? ORDER BY created", (aid,))]
    return {"ancestors": chain, "children": kids}


# ---------- jobs
def add_job(project, params):
    jid = new_id("job")
    with _lock:
        _c.execute("INSERT INTO jobs(id,project,status,params,created) VALUES(?,?,?,?,?)",
                   (jid, project, "queued", json.dumps(params), time.time()))
        _c.commit()
    return jid


def update_job(jid, **fields):
    for k in ("params", "result", "info"):
        if k in fields and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k])
    cols = ", ".join(f"{k}=?" for k in fields)
    with _lock:
        _c.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), jid))
        _c.commit()


def job(jid):
    with _lock:
        return _row(_c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone(), ("params", "result", "info"))


def jobs(project=None, limit=50, active=False):
    sql, args = "SELECT * FROM jobs WHERE 1=1", []
    if project and project != "all":
        sql += " AND project=?"; args.append(project)
    if active:
        sql += " AND status IN ('queued','running')"
    sql += " ORDER BY created DESC LIMIT ?"; args.append(limit)
    with _lock:
        return [_row(r, ("params", "result", "info")) for r in _c.execute(sql, args).fetchall()]


# ---------- sequences
_SEQ_JSON = ("spec", "assets", "notes")


def add_sequence(project, spec, notes=None):
    sid = new_id("seq")
    with _lock:
        _c.execute("INSERT INTO sequences(id,project,status,spec,notes,created) VALUES(?,?,?,?,?,?)",
                   (sid, project, "running", json.dumps(spec), json.dumps(notes or []), time.time()))
        _c.commit()
    return sid


def sequence(sid):
    with _lock:
        return _row(_c.execute("SELECT * FROM sequences WHERE id=?", (sid,)).fetchone(), _SEQ_JSON)


def sequences(project=None, active=False, limit=20):
    sql, args = "SELECT * FROM sequences WHERE 1=1", []
    if project and project != "all":
        sql += " AND project=?"; args.append(project)
    if active:
        sql += " AND status='running'"
    sql += " ORDER BY created DESC LIMIT ?"; args.append(limit)
    with _lock:
        return [_row(r, _SEQ_JSON) for r in _c.execute(sql, args).fetchall()]


def update_sequence(sid, **fields):
    for k in _SEQ_JSON:
        if k in fields and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k])
    cols = ", ".join(f"{k}=?" for k in fields)
    with _lock:
        _c.execute(f"UPDATE sequences SET {cols} WHERE id=?", (*fields.values(), sid))
        _c.commit()


# ---------- timeline
def timeline(project):
    with _lock:
        rows = _c.execute("SELECT asset FROM timeline WHERE project=? ORDER BY pos", (project,)).fetchall()
    return [r["asset"] for r in rows]


def set_timeline(project, asset_ids):
    with _lock:
        _c.execute("DELETE FROM timeline WHERE project=?", (project,))
        _c.executemany("INSERT INTO timeline VALUES(?,?,?)", [(project, i, a) for i, a in enumerate(asset_ids)])
        _c.commit()
