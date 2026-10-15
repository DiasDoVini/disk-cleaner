"""Varredura de unidades para o banco SQLite.

Cada unidade é percorrida numa thread própria; as linhas vão para uma fila
consumida por uma única thread escritora (o SQLite aceita um escritor por vez).
"""
import os
import queue
import shutil
import sqlite3
import sys
import threading
import time

from categories import category_of

FILE_ATTRIBUTE_REPARSE_POINT = 0x400
FILE_ATTRIBUTE_OFFLINE = 0x1000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x40000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x400000
CLOUD_MASK = FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS

FLAG_LINK = 1    # junction / symlink (não seguido)
FLAG_CLOUD = 2   # arquivo só na nuvem (OneDrive): não ocupa disco
FLAG_ERROR = 4   # pasta que não pôde ser lida

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    parent_id INTEGER,
    name TEXT NOT NULL,
    ext TEXT,
    is_dir INTEGER NOT NULL,
    size INTEGER NOT NULL,
    file_count INTEGER NOT NULL,
    mtime REAL,
    drive TEXT NOT NULL,
    depth INTEGER NOT NULL,
    category TEXT,
    flags INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS marks (
    path TEXT PRIMARY KEY,
    mark TEXT NOT NULL CHECK (mark IN ('keep', 'delete')),
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS scans (
    drive TEXT PRIMARY KEY,
    started REAL, finished REAL,
    files INTEGER, dirs INTEGER, bytes INTEGER, errors INTEGER,
    used_at_scan INTEGER
);
CREATE TABLE IF NOT EXISTS scan_errors (drive TEXT, path TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS destinations (
    path TEXT PRIMARY KEY,
    target TEXT NOT NULL,
    note TEXT,
    updated REAL NOT NULL
);
"""

INDEXES = """
CREATE INDEX IF NOT EXISTS ix_parent ON entries(parent_id, size DESC);
CREATE INDEX IF NOT EXISTS ix_path ON entries(path);
CREATE INDEX IF NOT EXISTS ix_size ON entries(is_dir, size DESC);
CREATE INDEX IF NOT EXISTS ix_name ON entries(name);
CREATE INDEX IF NOT EXISTS ix_ext ON entries(ext);
"""


def connect(db_path, cache_kb=200000):
    conn = sqlite3.connect(db_path, timeout=60, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute(f"PRAGMA cache_size=-{int(cache_kb)}")
    conn.executescript(SCHEMA)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(scans)")]
    if "used_at_scan" not in cols:  # bancos criados antes desta coluna
        conn.execute("ALTER TABLE scans ADD COLUMN used_at_scan INTEGER")
    return conn


class ScanJob:
    """Varre uma ou mais unidades em paralelo e grava no banco."""

    def __init__(self, db_path, drives):
        self.db_path = db_path
        self.drives = [d.upper().rstrip(':\\') for d in drives]
        self.progress = {d: {"status": "aguardando", "files": 0, "dirs": 0, "bytes": 0,
                             "errors": 0, "current": "", "started": None, "finished": None}
                         for d in self.drives}
        self.rows = queue.Queue(maxsize=50)
        self.done = False
        self.phase = "varrendo"

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        writer = threading.Thread(target=self._writer, daemon=True)
        writer.start()
        threading.stack_size(64 * 1024 * 1024)  # recursão profunda em pastas aninhadas
        workers = [threading.Thread(target=self._scan_drive, args=(d,), daemon=True) for d in self.drives]
        threading.stack_size(0)
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        self.rows.put(None)
        writer.join()
        self.done = True

    # ---- escrita -----------------------------------------------------------
    def _writer(self):
        conn = connect(self.db_path)
        conn.execute("DROP INDEX IF EXISTS ix_parent")
        conn.execute("DROP INDEX IF EXISTS ix_path")
        conn.execute("DROP INDEX IF EXISTS ix_size")
        conn.execute("DROP INDEX IF EXISTS ix_name")
        conn.execute("DROP INDEX IF EXISTS ix_ext")
        for d in self.drives:
            conn.execute("DELETE FROM entries WHERE drive = ?", (d,))
            conn.execute("DELETE FROM scan_errors WHERE drive = ?", (d,))
        conn.commit()
        while True:
            item = self.rows.get()
            if item is None:
                break
            kind, payload = item
            if kind == "rows":
                conn.executemany("INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", payload)
            elif kind == "errors":
                conn.executemany("INSERT INTO scan_errors VALUES (?,?,?)", payload)
            elif kind == "scan":
                conn.execute("INSERT OR REPLACE INTO scans VALUES (?,?,?,?,?,?,?,?)", payload)
            conn.commit()
        self.phase = "indexando"
        conn.executescript(INDEXES)
        conn.execute("ANALYZE")
        conn.commit()
        conn.close()
        self.phase = "concluido"

    # ---- varredura ---------------------------------------------------------
    def _scan_drive(self, drive):
        p = self.progress[drive]
        p["status"] = "varrendo"
        p["started"] = time.time()
        base_id = (ord(drive) - 64) * 10_000_000_000
        counter = [base_id]
        batch, errors = [], []

        def next_id():
            counter[0] += 1
            return counter[0]

        def flush(force=False):
            if len(batch) >= 20000 or (force and batch):
                self.rows.put(("rows", batch[:]))
                batch.clear()
            if len(errors) >= 500 or (force and errors):
                self.rows.put(("errors", errors[:]))
                errors.clear()

        prefix = "\\\\?\\"  # caminhos longos (> 260 caracteres)

        def walk(path, my_id, depth):
            total = count = 0
            try:
                it = os.scandir(prefix + path)
            except OSError as e:
                p["errors"] += 1
                errors.append((drive, path, str(e.strerror or e)))
                return 0, 0, True
            with it:
                for de in it:
                    name = de.name
                    full = path + name if path.endswith("\\") else path + "\\" + name
                    try:
                        st = de.stat(follow_symlinks=False)
                    except OSError as e:
                        p["errors"] += 1
                        errors.append((drive, full, str(e.strerror or e)))
                        continue
                    attrs = getattr(st, "st_file_attributes", 0)
                    if de.is_dir(follow_symlinks=False) or (attrs & 0x10):
                        cid = next_id()
                        if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
                            batch.append((cid, full, my_id, name, "", 1, 0, 0, st.st_mtime, drive, depth + 1, None, FLAG_LINK))
                            continue
                        p["current"] = full
                        s, c, failed = walk(full, cid, depth + 1)
                        p["dirs"] += 1
                        batch.append((cid, full, my_id, name, "", 1, s, c, st.st_mtime, drive, depth + 1, None,
                                      FLAG_ERROR if failed else 0))
                        total += s
                        count += c
                    else:
                        size = st.st_size
                        flags = 0
                        if attrs & CLOUD_MASK:
                            flags |= FLAG_CLOUD
                            size = 0
                        elif attrs & FILE_ATTRIBUTE_REPARSE_POINT:
                            flags |= FLAG_LINK
                        dot = name.rfind(".")
                        ext = name[dot + 1:].lower() if dot > 0 and len(name) - dot <= 12 else ""
                        batch.append((next_id(), full, my_id, name, ext, 0, size, 1, st.st_mtime, drive,
                                      depth + 1, category_of(ext, name), flags))
                        total += size
                        count += 1
                        p["files"] += 1
                        p["bytes"] += size
                    if len(batch) >= 20000 or len(errors) >= 500:
                        flush()
            return total, count, False

        root = drive + ":\\"
        root_id = base_id
        try:
            mtime = os.stat(root).st_mtime
        except OSError:
            mtime = None
        size, count, failed = walk(root, root_id, 0)
        batch.append((root_id, root, None, root, "", 1, size, count, mtime, drive, 0, None, FLAG_ERROR if failed else 0))
        flush(force=True)
        p["status"] = "concluido"
        p["finished"] = time.time()
        p["current"] = ""
        try:
            used = shutil.disk_usage(root).used
        except OSError:
            used = None
        self.rows.put(("scan", (drive, p["started"], p["finished"], p["files"], p["dirs"], p["bytes"], p["errors"], used)))

    def snapshot(self):
        return {"phase": self.phase if not self.done else "concluido", "drives": self.progress}


if __name__ == "__main__":
    sys.setrecursionlimit(100000)
    job = ScanJob(sys.argv[1], sys.argv[2:])
    job.start()
    while not job.done:
        time.sleep(2)
        print(job.snapshot())
