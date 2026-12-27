"""SQLite 持久化：文件记录 / 规则 / 文件夹档案 / 记忆 / 白名单 / 回退批次"""
import json
import os
import re
import shutil
import sqlite3
import threading
import time

from . import config

_LOCAL = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    src_path TEXT NOT NULL,
    file_name TEXT NOT NULL,
    domain TEXT NOT NULL,
    size INTEGER DEFAULT 0,
    mtime REAL DEFAULT 0,
    category TEXT,
    confidence REAL DEFAULT 0,
    reason TEXT DEFAULT '',
    source_mode TEXT DEFAULT '',
    status TEXT DEFAULT 'pending',
    target_path TEXT DEFAULT '',
    created_at REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_files_status ON files(status);

CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    category TEXT NOT NULL,
    match_type TEXT NOT NULL,       -- ext | keyword | regex | content
    pattern TEXT NOT NULL,
    priority INTEGER DEFAULT 10,
    enabled INTEGER DEFAULT 1,
    source TEXT DEFAULT 'preset',  -- preset | learned | user | ai
    note TEXT DEFAULT '',
    created_at REAL DEFAULT 0,
    updated_at REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_rules_domain ON rules(domain, enabled);

CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    name TEXT NOT NULL,
    path TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    created_at REAL DEFAULT 0,
    updated_at REAL DEFAULT 0,
    UNIQUE(domain, name)
);

CREATE TABLE IF NOT EXISTS memory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    kind TEXT NOT NULL,             -- summary | prompt | correction
    content TEXT NOT NULL,
    updated_at REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_memory_domain ON memory(domain, kind);

CREATE TABLE IF NOT EXISTS undo_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,          -- 同一次归档操作共享一个批次号
    domain TEXT NOT NULL,
    src TEXT NOT NULL,               -- 归档前原路径
    dst TEXT NOT NULL,               -- 归档后路径
    file_name TEXT NOT NULL,
    status TEXT DEFAULT 'active',    -- active | undone
    created_at REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_undo_batch ON undo_log(batch_id);
CREATE INDEX IF NOT EXISTS idx_undo_status ON undo_log(status);

CREATE TABLE IF NOT EXISTS whitelist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,              -- file | folder | name | ext
    value TEXT NOT NULL,
    domain TEXT DEFAULT '',          -- 空=全局；否则仅该项目生效
    note TEXT DEFAULT '',
    created_at REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_whitelist ON whitelist(kind, domain);
"""


def conn():
    c = getattr(_LOCAL, "conn", None)
    if c is None:
        c = sqlite3.connect(config.DB_PATH, check_same_thread=False, timeout=15)
        c.row_factory = sqlite3.Row
        c.executescript(SCHEMA)
        # 旧库迁移：移除已取消的第二分类/副标签/总结报告配置表
        for old in ("split_files", "subtags", "reports"):
            c.execute(f"DROP TABLE IF EXISTS {old}")
        c.commit()
        _LOCAL.conn = c
    return c


def _row(r):
    return dict(r) if r is not None else None


# ---------- files ----------
def add_file(src_path, domain, category="", confidence=0.0, reason="", source_mode="", status="pending"):
    try:
        st = os.stat(src_path)
        size, mtime = st.st_size, st.st_mtime
    except Exception:
        size, mtime = 0, 0
    c = conn()
    cur = c.execute(
        "INSERT INTO files(src_path,file_name,domain,size,mtime,category,confidence,reason,source_mode,status,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (os.path.abspath(src_path), os.path.basename(src_path), domain, size, mtime,
         category, confidence, reason, source_mode, status, time.time()))
    c.commit()
    return cur.lastrowid


def update_file(fid, **kwargs):
    if not kwargs:
        return
    c = conn()
    sets = ",".join(f"{k}=?" for k in kwargs)
    c.execute(f"UPDATE files SET {sets} WHERE id=?", tuple(kwargs.values()) + (fid,))
    c.commit()


def get_file(fid):
    return _row(conn().execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone())


def list_files(status=None, domain=None, limit=500):
    sql = "SELECT * FROM files WHERE 1=1"
    args = []
    if status:
        sql += " AND status=?"
        args.append(status)
    if domain:
        sql += " AND domain=?"
        args.append(domain)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    return [_row(r) for r in conn().execute(sql, args).fetchall()]


def delete_file(fid):
    c = conn()
    c.execute("DELETE FROM files WHERE id=?", (fid,))
    c.commit()


def clear_pending():
    c = conn()
    c.execute("DELETE FROM files WHERE status='pending'")
    c.commit()


# ---------- rules ----------
def add_rule(domain, category, match_type, pattern, priority=10, source="user", note="", enabled=1):
    # 自动生成（学习）规则的持久规定：关键词与后缀分开，绝不混在同一条
    if source == "learned" and match_type == "keyword":
        from . import config, rules as _rules
        if config.rule_policy().get("split_keyword_and_suffix", True):
            words = _rules._split_patterns(pattern)
            kws = [w for w in words if w.lower() not in _rules.EXT_WORDS]
            sufs = [w for w in words if w.lower() in _rules.EXT_WORDS]
            if kws and sufs:
                first = add_rule(domain, category, match_type, "|".join(kws),
                                 20, source, note, enabled)
                add_rule(domain, category, match_type, "|".join(sufs),
                         8, source, note, enabled)
                return first
    c = conn()
    now = time.time()
    cur = c.execute(
        "INSERT INTO rules(domain,category,match_type,pattern,priority,enabled,source,note,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (domain, category, match_type, pattern, priority, enabled, source, note, now, now))
    c.commit()
    return cur.lastrowid


def update_rule(rid, **kwargs):
    kwargs["updated_at"] = time.time()
    c = conn()
    sets = ",".join(f"{k}=?" for k in kwargs)
    c.execute(f"UPDATE rules SET {sets} WHERE id=?", tuple(kwargs.values()) + (rid,))
    c.commit()


def delete_rule(rid):
    c = conn()
    c.execute("DELETE FROM rules WHERE id=?", (rid,))
    c.commit()


def list_rules(domain=None, enabled_only=False):
    """domain=None 返回全部规则；domain='' 只返回全局规则；具体 id 只返回该项目。"""
    sql = "SELECT * FROM rules WHERE 1=1"
    args = []
    if domain is not None:
        sql += " AND domain=?"
        args.append(domain)
    if enabled_only:
        sql += " AND enabled=1"
    sql += " ORDER BY priority DESC, id ASC"
    return [_row(r) for r in conn().execute(sql, args).fetchall()]


def delete_rules_by_source(domain, source):
    c = conn()
    c.execute("DELETE FROM rules WHERE domain=? AND source=?", (domain, source))
    c.commit()


# ---------- folders ----------
def upsert_folder(domain, name, path="", summary=""):
    c = conn()
    now = time.time()
    row = c.execute("SELECT id FROM folders WHERE domain=? AND name=?", (domain, name)).fetchone()
    if row:
        c.execute("UPDATE folders SET path=?,summary=?,updated_at=? WHERE id=?",
                  (path, summary or "", now, row["id"]))
        c.commit()
        return row["id"]
    cur = c.execute(
        "INSERT INTO folders(domain,name,path,summary,created_at,updated_at) VALUES(?,?,?,?,?,?)",
        (domain, name, path, summary, now, now))
    c.commit()
    return cur.lastrowid


def list_folders(domain=None):
    """domain=None 返回全部档案；domain='' 只返回全局档案；具体 id 只返回该项目。"""
    if domain is not None:
        rows = conn().execute("SELECT * FROM folders WHERE domain=? ORDER BY name", (domain,)).fetchall()
    else:
        rows = conn().execute("SELECT * FROM folders ORDER BY domain,name").fetchall()
    return [_row(r) for r in rows]


def delete_folder(domain, name):
    c = conn()
    c.execute("DELETE FROM folders WHERE domain=? AND name=?", (domain, name))
    c.commit()


def delete_folders(domain):
    """清空某项目的分类目录档案（重新指定归档根目录时使用）。"""
    c = conn()
    c.execute("DELETE FROM folders WHERE domain=?", (domain,))
    c.commit()


# ---------- memory ----------
def set_memory(domain, kind, content):
    c = conn()
    now = time.time()
    row = c.execute("SELECT id FROM memory WHERE domain=? AND kind=?", (domain, kind)).fetchone()
    if row:
        c.execute("UPDATE memory SET content=?,updated_at=? WHERE id=?", (content, now, row["id"]))
    else:
        c.execute("INSERT INTO memory(domain,kind,content,updated_at) VALUES(?,?,?,?)",
                  (domain, kind, content, now))
    c.commit()


def get_memory(domain, kind):
    row = conn().execute("SELECT * FROM memory WHERE domain=? AND kind=?", (domain, kind)).fetchone()
    return row["content"] if row else ""


def append_correction(domain, text, max_len=8000):
    old = get_memory(domain, "correction")
    combined = (text + "\n" + old).strip()
    set_memory(domain, "correction", combined[:max_len])



# ---------- undo（归档回退） ----------
def add_undo_batch(moves):
    """moves: [{src,dst,file_name,domain}]，同批次共享 batch_id。"""
    if not moves:
        return None
    batch_id = "B" + str(int(time.time() * 1000)) + str(threading.get_ident() % 1000)
    c = conn()
    now = time.time()
    m = moves[0]
    domain = m.get("domain", "")
    for mv in moves:
        c.execute(
            "INSERT INTO undo_log(batch_id,domain,src,dst,file_name,status,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (batch_id, mv.get("domain", domain), mv.get("src", ""), mv.get("dst", ""),
             mv.get("file_name", ""), "active", now))
    c.commit()
    return batch_id


def list_undo_batches(domain=None, limit=20):
    """按批次聚合可回退记录，返回 [{batch_id,domain,count,created_at,files:[..]}]。"""
    sql = "SELECT * FROM undo_log WHERE status='active'"
    args = []
    if domain:
        sql += " AND domain=?"
        args.append(domain)
    sql += " ORDER BY id DESC"
    rows = [_row(r) for r in conn().execute(sql, args).fetchall()]
    groups = {}
    for r in rows:
        b = groups.setdefault(r["batch_id"], {"batch_id": r["batch_id"], "domain": r["domain"],
                                              "count": 0, "created_at": r["created_at"], "files": []})
        b["count"] += 1
        if len(b["files"]) < 8:
            b["files"].append(r["file_name"])
    return list(groups.values())[:limit]


def undo_batch(batch_id, domain=None):
    """回退一个批次：把文件从归档位置移回原位置。返回 (成功列表, 失败列表)。"""
    c = conn()
    sql = "SELECT * FROM undo_log WHERE batch_id=? AND status='active'"
    args = [batch_id]
    if domain:
        sql += " AND domain=?"
        args.append(domain)
    rows = [_row(r) for r in conn().execute(sql, args).fetchall()]
    done, failed = [], []
    for r in rows:
        src, dst = r["src"], r["dst"]
        try:
            if not os.path.isfile(dst):
                failed.append((r["file_name"], "归档文件不存在"))
                continue
            if os.path.dirname(src):
                os.makedirs(os.path.dirname(src), exist_ok=True)
            final = src
            if os.path.abspath(src) == os.path.abspath(dst):
                c.execute("UPDATE undo_log SET status='undone' WHERE id=?", (r["id"],))
                continue
            if os.path.exists(src):
                base, ext = os.path.splitext(src)
                i = 1
                while os.path.exists(f"{base}_回退{i}{ext}") and i < 999:
                    i += 1
                final = f"{base}_回退{i}{ext}"
            shutil.move(dst, final)
            c.execute("UPDATE undo_log SET status='undone' WHERE id=?", (r["id"],))
            # 同步文件记录状态
            c.execute("UPDATE files SET status='undone', target_path=? WHERE target_path=? AND status='archived'",
                      (final, dst))
            done.append((r["file_name"], final))
        except Exception as e:
            failed.append((r["file_name"], str(e)))
    c.commit()
    return done, failed


def undo_last(domain=None):
    """回退最近一个可回退批次。"""
    batches = list_undo_batches(domain, limit=1)
    if not batches:
        return None, [], []
    b = batches[0]
    done, failed = undo_batch(b["batch_id"], domain)
    return b, done, failed


def pending_undo_count(domain=None):
    sql = "SELECT COUNT(*) AS n FROM undo_log WHERE status='active'"
    args = []
    if domain:
        sql += " AND domain=?"
        args.append(domain)
    return conn().execute(sql, args).fetchone()["n"]


# ---------- whitelist（白名单：托管自动分类时不识别、不归档） ----------
def add_whitelist(kind, value, domain="", note=""):
    """kind: file=具体文件 | folder=整个文件夹 | name=文件名关键词/通配 | ext=扩展名。
    domain 为空表示对所有项目生效。"""
    value = (value or "").strip()
    if not value:
        return None
    c = conn()
    cur = c.execute(
        "INSERT INTO whitelist(kind,value,domain,note,created_at) VALUES(?,?,?,?,?)",
        (kind, value, domain or "", note or "", time.time()))
    c.commit()
    return cur.lastrowid


def update_whitelist(wid, **kwargs):
    if not kwargs:
        return
    c = conn()
    sets = ",".join(f"{k}=?" for k in kwargs)
    c.execute(f"UPDATE whitelist SET {sets} WHERE id=?", tuple(kwargs.values()) + (wid,))
    c.commit()


def remove_whitelist(wid):
    c = conn()
    c.execute("DELETE FROM whitelist WHERE id=?", (wid,))
    c.commit()


def list_whitelist(domain=None):
    """列出全局规则 + 指定 domain 的规则。"""
    sql = "SELECT * FROM whitelist WHERE domain='' OR domain=?"
    rows = conn().execute(sql, (domain or "__none__",)).fetchall()
    out = [_row(r) for r in rows]
    # 全局在前、按 kind 排序，便于界面展示
    order = {"folder": 0, "file": 1, "name": 2, "ext": 3}
    out.sort(key=lambda r: (r["domain"] != "", order.get(r["kind"], 9), r["value"]))
    return out


def _whitelist_hit(rule, path):
    """判断单个白名单规则是否命中 path。返回 bool。"""
    import fnmatch
    kind, value = rule["kind"], rule["value"] or ""
    ap = os.path.abspath(path)
    name = os.path.basename(ap)
    ext = os.path.splitext(name)[1].lower()
    if kind == "file":
        return os.path.abspath(value) == ap
    if kind == "folder":
        folder = os.path.abspath(value)
        if not os.path.isdir(folder):
            return False
        try:
            return os.path.commonpath([ap, folder]) == folder
        except Exception:
            return ap.lower().startswith(folder.lower() + os.sep)
    if kind == "name":
        # 支持 * ? 通配符，否则做包含匹配
        pats = [p.strip() for p in re.split(r"[|｜,，]", value) if p.strip()]
        for p in pats:
            if any(ch in p for ch in "*?"):
                if fnmatch.fnmatch(name, p):
                    return True
            elif p.lower() in name.lower():
                return True
        return False
    if kind == "ext":
        exts = [e.strip().lower() for e in re.split(r"[|｜,，]", value) if e.strip()]
        exts = [e if e.startswith(".") else "." + e for e in exts]
        return ext in exts
    return False


def is_whitelisted(path, domain=None):
    """路径是否命中白名单（全局 + 指定项目）。托管自动分类前调用，命中则跳过不识别。"""
    try:
        for rule in list_whitelist(domain):
            if _whitelist_hit(rule, path):
                return True
    except Exception:
        pass
    return False


def whitelisted_out(paths, domain=None):
    """从路径列表中过滤出被白名单命中的部分，返回 (保留, 命中列表)。"""
    keep, hit = [], []
    for p in paths:
        (hit if is_whitelisted(p, domain) else keep).append(p)
    return keep, hit
