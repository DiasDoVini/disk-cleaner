"""Disk Cleaner — servidor local (somente biblioteca padrão).

Uso:  py server.py   →  http://127.0.0.1:4567
"""
import json
import mimetypes
import os
import queue
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import distribution
import rules
from categories import COMPRESSION_RATIO, LABELS
from scanner import FLAG_CLOUD, ScanJob, connect

sys.setrecursionlimit(100000)

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
STATIC = os.path.join(HERE, "static")
DB_PATH = os.path.join(DATA, "scan.db")
PORT = int(os.environ.get("PORT", "4567"))
os.makedirs(DATA, exist_ok=True)

state = {"job": None, "suggestions": None, "suggestions_at": 0, "lock": threading.Lock()}
_local = threading.local()

# O servidor cria uma thread por requisição: as conexões vêm de um pool fixo e são
# devolvidas no fim de cada requisição (o Python pode ser 32 bits, com ~2 GB de memória).
POOL_SIZE = 4
_pool = queue.Queue()
connect(DB_PATH).close()
for _ in range(POOL_SIZE):
    _pool.put(connect(DB_PATH, cache_kb=32000))


class using_db:
    """Empresta uma conexão do pool para a thread atual (reentrante)."""

    def __enter__(self):
        self.owner = getattr(_local, "conn", None) is None
        if self.owner:
            _local.conn = _pool.get()
        return _local.conn

    def __exit__(self, *exc):
        if self.owner:
            _pool.put(_local.conn)
            _local.conn = None


def db():
    conn = getattr(_local, "conn", None)
    if conn is None:
        raise RuntimeError("db() fora de using_db()")
    return conn


# ---------------------------------------------------------------- marcações
def load_marks():
    return {p: m for p, m in db().execute("SELECT path, mark FROM marks")}


def effective_mark(path, marks):
    """Marca da própria entrada ou do ancestral mais próximo."""
    p = path
    while True:
        m = marks.get(p)
        if m:
            return m, p
        if len(p) <= 3:
            return None, None
        cut = p.rstrip("\\").rfind("\\")
        if cut < 0:
            return None, None
        p = p[:cut] if cut > 2 else p[:3]


def save_marks_backup():
    rows = db().execute("SELECT path, mark, updated FROM marks ORDER BY path").fetchall()
    with open(os.path.join(DATA, "marks.json"), "w", encoding="utf-8") as f:
        json.dump([{"path": p, "mark": m, "updated": u} for p, m, u in rows], f, ensure_ascii=False, indent=1)


def set_marks(paths, mark):
    conn = db()
    now = time.time()
    if mark in ("keep", "delete"):
        conn.executemany("INSERT OR REPLACE INTO marks VALUES (?,?,?)", [(p, mark, now) for p in paths])
    else:
        conn.executemany("DELETE FROM marks WHERE path = ?", [(p,) for p in paths])
    conn.commit()
    save_marks_backup()


# ---------------------------------------------------------------- consultas
def row_dict(r, marks):
    (id_, path, name, ext, is_dir, size, count, mtime, drive, category, flags) = r
    mark, mark_from = effective_mark(path, marks)
    return {"id": id_, "path": path, "name": name, "ext": ext, "is_dir": bool(is_dir), "size": size,
            "count": count, "mtime": mtime, "drive": drive, "category": category, "flags": flags,
            "mark": mark, "mark_inherited": bool(mark and mark_from != path)}


COLS = "id, path, name, ext, is_dir, size, file_count, mtime, drive, category, flags"


def drives_info():
    out = []
    scans = {r[0]: r[1:] for r in db().execute(
        "SELECT drive, started, finished, files, dirs, bytes, errors, used_at_scan FROM scans")}
    for letter in ("C", "D"):
        try:
            u = shutil.disk_usage(letter + ":\\")
            info = {"drive": letter, "total": u.total, "used": u.used, "free": u.free}
        except OSError:
            info = {"drive": letter, "total": 0, "used": 0, "free": 0}
        if letter in scans:
            s, f, files, dirs, b, e, used_at = scans[letter]
            info["scan"] = {"started": s, "finished": f, "files": files, "dirs": dirs, "bytes": b, "errors": e,
                            "used_at_scan": used_at}
        out.append(info)
    return out


def warm_caches():
    """Pré-calcula categorias e sugestões (consultas lentas sobre milhões de linhas)."""
    try:
        with using_db():
            for key in ("", "C", "D"):
                api_categories({"drive": key})
            api_suggestions({})
    except sqlite3.Error:
        pass  # banco ainda vazio


def api_status(_q):
    job = state["job"]
    if job and job.done and not getattr(job, "warmed", False):
        job.warmed = True
        threading.Thread(target=warm_caches, daemon=True).start()
    return {"drives": drives_info(), "job": job.snapshot() if job else None,
            "scanning": bool(job and not job.done)}


def api_children(q):
    marks = load_marks()
    conn = db()
    if "id" in q:
        node = conn.execute(f"SELECT {COLS}, parent_id FROM entries WHERE id = ?", (int(q["id"]),)).fetchone()
    else:
        path = q.get("path", "C:\\")
        node = conn.execute(f"SELECT {COLS}, parent_id FROM entries WHERE path = ? ORDER BY depth LIMIT 1", (path,)).fetchone()
    if not node:
        return {"error": "não encontrado (faça a varredura primeiro)"}
    limit = int(q.get("limit", 500))
    kids = conn.execute(f"SELECT {COLS} FROM entries WHERE parent_id = ? ORDER BY size DESC LIMIT ?",
                        (node[0], limit)).fetchall()
    total_kids = conn.execute("SELECT COUNT(*) FROM entries WHERE parent_id = ?", (node[0],)).fetchone()[0]
    crumbs, pid = [], node[-1]
    while pid:
        r = conn.execute("SELECT id, name, parent_id FROM entries WHERE id = ?", (pid,)).fetchone()
        if not r:
            break
        crumbs.append({"id": r[0], "name": r[1]})
        pid = r[2]
    crumbs.reverse()
    return {"node": row_dict(node[:-1], marks), "children": [row_dict(r, marks) for r in kids],
            "total_children": total_kids, "breadcrumb": crumbs}


SORTS = {"size": "size", "name": "name COLLATE NOCASE", "mtime": "mtime", "ext": "ext", "path": "path COLLATE NOCASE",
         "count": "file_count"}


def api_files(q):
    conn = db()
    where, args = [], []
    kind = q.get("kind", "files")
    if kind == "files":
        where.append("is_dir = 0")
    elif kind == "dirs":
        where.append("is_dir = 1")
    if q.get("drive"):
        where.append("drive = ?"); args.append(q["drive"].upper())
    if q.get("under"):
        lo, hi = rules._range(q["under"])
        where.append("path >= ? AND path < ?"); args += [lo, hi]
    if q.get("q"):
        for term in q["q"].split():
            where.append("path LIKE ?"); args.append(f"%{term}%")
    if q.get("category"):
        cats = q["category"].split(",")
        where.append(f"category IN ({','.join('?' * len(cats))})"); args += cats
    if q.get("ext"):
        exts = [e.strip().lstrip(".").lower() for e in q["ext"].split(",") if e.strip()]
        where.append(f"ext IN ({','.join('?' * len(exts))})"); args += exts
    if q.get("min_size"):
        where.append("size >= ?"); args.append(int(float(q["min_size"]) * 1048576))
    if q.get("max_size"):
        where.append("size <= ?"); args.append(int(float(q["max_size"]) * 1048576))
    if q.get("before"):
        where.append("mtime < ?"); args.append(time.mktime(time.strptime(q["before"], "%Y-%m-%d")))
    if q.get("after"):
        where.append("mtime >= ?"); args.append(time.mktime(time.strptime(q["after"], "%Y-%m-%d")))
    marks = load_marks()
    mark_filter = q.get("mark")
    if mark_filter in ("keep", "delete"):
        prefixes = [p for p, m in marks.items() if m == mark_filter]
        if not prefixes:
            return {"items": [], "total": 0, "total_size": 0}
        ors = []
        for p in prefixes:
            lo, hi = rules._range(p)
            ors.append("(path = ? OR (path >= ? AND path < ?))"); args += [p, lo, hi]
        where.append("(" + " OR ".join(ors) + ")")
    sql_where = (" WHERE " + " AND ".join(where)) if where else ""
    sort = SORTS.get(q.get("sort", "size"), "size")
    order = "ASC" if q.get("order") == "asc" else "DESC"
    limit = min(int(q.get("limit", 100)), 2000)
    offset = int(q.get("offset", 0))
    total, total_size = conn.execute(f"SELECT COUNT(*), COALESCE(SUM(size),0) FROM entries{sql_where}", args).fetchone()
    rows = conn.execute(f"SELECT {COLS} FROM entries{sql_where} ORDER BY {sort} {order} LIMIT ? OFFSET ?",
                        args + [limit, offset]).fetchall()
    items = [row_dict(r, marks) for r in rows]
    if mark_filter in ("keep", "delete"):  # descarta itens cuja marca efetiva foi sobrescrita por uma mais específica
        items = [i for i in items if i["mark"] == mark_filter]
    elif mark_filter == "none":
        items = [i for i in items if not i["mark"]]
    return {"items": items, "total": total, "total_size": total_size}


def api_categories(q):
    key = q.get("drive") or ""
    cache = state.setdefault("categories", {})
    if key not in cache:
        cache[key] = _categories(key)
    return cache[key]


def _categories(drive):
    conn = db()
    cond, args = ("WHERE is_dir = 0 AND drive = ?", [drive]) if drive else ("WHERE is_dir = 0", [])
    cats = [{"category": c, "label": LABELS.get(c, c), "size": s, "count": n} for c, s, n in conn.execute(
        f"SELECT category, SUM(size), COUNT(*) FROM entries {cond} GROUP BY category ORDER BY 2 DESC", args)]
    exts = [{"ext": e, "size": s, "count": n} for e, s, n in conn.execute(
        f"SELECT ext, SUM(size), COUNT(*) FROM entries {cond} GROUP BY ext ORDER BY 2 DESC LIMIT 40", args)]
    return {"categories": cats, "extensions": exts}


def api_suggestions(q):
    with state["lock"]:
        if state["suggestions"] is None or q.get("refresh"):
            state["suggestions"] = rules.compute_all(db())
            state["suggestions_at"] = time.time()
    marks = load_marks()
    if q.get("id"):
        for s in state["suggestions"]:
            if s["id"] == q["id"]:
                items = []
                for it in s["items"][: int(q.get("limit", 1000))]:
                    m, src = effective_mark(it["path"], marks)
                    e = db().execute("SELECT id, is_dir FROM entries WHERE path = ?", (it["path"],)).fetchone()
                    items.append({**it, "id": e and e[0], "is_dir": bool(e and e[1]), "mark": m,
                                  "mark_inherited": bool(m and src != it["path"])})
                return {**{k: v for k, v in s.items() if k != "items"}, "items": items, "count": len(s["items"])}
        return {"error": "regra desconhecida"}
    return {"computed_at": state["suggestions_at"],
            "rules": [{**{k: v for k, v in s.items() if k != "items"}, "count": len(s["items"])}
                      for s in state["suggestions"]]}


def api_marks(_q):
    marks = db().execute("SELECT m.path, m.mark, m.updated, e.size, e.file_count, e.is_dir FROM marks m "
                         "LEFT JOIN entries e ON e.path = m.path ORDER BY m.path").fetchall()
    return {"marks": [{"path": p, "mark": m, "updated": u, "size": s, "count": c, "is_dir": bool(d)}
                      for p, m, u, s, c, d in marks]}


def subtree_by_category(conn, path, is_dir):
    if not is_dir:
        r = conn.execute("SELECT category, size FROM entries WHERE path = ?", (path,)).fetchone()
        return {r[0]: r[1]} if r else {}
    lo, hi = rules._range(path)
    return {c: s for c, s in conn.execute(
        "SELECT category, SUM(size) FROM entries WHERE is_dir = 0 AND path >= ? AND path < ? GROUP BY category", (lo, hi))}


SYSTEM_ROOT_ITEMS = {"pagefile.sys", "swapfile.sys", "hiberfil.sys", "System Volume Information", "$RECYCLE.BIN",
                     "DumpStack.log", "DumpStack.log.tmp", "bootTel.dat"}


def build_plan(drive="D"):
    """Plano de migração: o que será mantido (compactado para C:) e o que será perdido."""
    conn = db()
    marks = load_marks()
    prefix = drive + ":\\"
    keeps = sorted(p for p, m in marks.items() if m == "keep" and p.startswith(prefix))
    top_keeps = []
    for p in keeps:  # só os mais externos
        if not any(p.lower().startswith(k.lower().rstrip("\\") + "\\") for k in top_keeps):
            top_keeps.append(p)
    items, total, est = [], 0, 0
    for p in top_keeps:
        e = conn.execute("SELECT size, file_count, is_dir FROM entries WHERE path = ?", (p,)).fetchone()
        if not e:
            items.append({"path": p, "size": 0, "count": 0, "missing": True, "excluded": []})
            continue
        size, count, is_dir = e
        cats = subtree_by_category(conn, p, is_dir)
        excluded = []
        if is_dir:  # pastas marcadas como excluir dentro de uma pasta mantida
            for q_, m in marks.items():
                if m == "delete" and q_.lower().startswith(p.lower().rstrip("\\") + "\\") and effective_mark(q_, marks)[1] == q_:
                    r = conn.execute("SELECT size, file_count, is_dir FROM entries WHERE path = ?", (q_,)).fetchone()
                    if r:
                        excluded.append({"path": q_, "size": r[0], "count": r[1]})
                        for c, s in subtree_by_category(conn, q_, r[2]).items():
                            cats[c] = cats.get(c, 0) - s
            size -= sum(x["size"] for x in excluded)
            count -= sum(x["count"] for x in excluded)
        estimate = sum(max(s, 0) * COMPRESSION_RATIO.get(c or "outros", 0.7) for c, s in cats.items())
        items.append({"path": p, "size": size, "count": count, "is_dir": bool(is_dir), "excluded": excluded,
                      "estimate": int(estimate), "categories": cats})
        total += size
        est += estimate
    # o que NÃO está coberto por "manter" (será perdido)
    lost = []
    keeps_low = [k.lower() for k in keeps]

    def visit(entry_id, level):
        for r in conn.execute(f"SELECT {COLS} FROM entries WHERE parent_id = ? AND size > 0 ORDER BY size DESC",
                              (entry_id,)):
            d = row_dict(r, marks)
            if d["mark"] == "keep" or (level == 1 and d["name"] in SYSTEM_ROOT_ITEMS):
                continue
            inside = d["path"].lower().rstrip("\\") + "\\"
            if any(k.startswith(inside) for k in keeps_low):
                if level < 4 and d["is_dir"]:
                    visit(d["id"], level + 1)  # parcialmente mantido: detalha os filhos
                continue
            lost.append(d)

    root = conn.execute("SELECT id FROM entries WHERE path = ?", (prefix,)).fetchone()
    if root:
        visit(root[0], 1)
    lost.sort(key=lambda x: x["size"], reverse=True)
    try:
        c_free = shutil.disk_usage("C:\\").free
    except OSError:
        c_free = 0
    return {"drive": drive, "items": items, "total": total, "estimate": int(est), "c_free": c_free,
            "fits": est < c_free - 20 * 1024 ** 3, "lost": lost[:300],
            "lost_total": sum(x["size"] for x in lost)}


def api_plan(q):
    return build_plan(q.get("drive", "D"))


def _topmost_paths(paths):
    out = []
    for p in sorted(paths, key=str.lower):
        if not any(p.lower().startswith(t.lower().rstrip("\\") + "\\") for t in out):
            out.append(p)
    return out


def deletes_summary(drive):
    """Quanto as marcas Excluir liberam numa unidade (descontando o que foi marcado Manter dentro delas)."""
    conn = db()
    marks = load_marks()
    prefix = drive + ":\\"
    tops = _topmost_paths([p for p, m in marks.items() if m == "delete" and p.upper().startswith(prefix)])
    keeps = [p for p, m in marks.items() if m == "keep" and p.upper().startswith(prefix)]
    items, total = [], 0
    for p in tops:
        e = conn.execute("SELECT size, file_count, is_dir FROM entries WHERE path = ?", (p,)).fetchone()
        if not e:
            continue
        size, count = e[0], e[1]
        inner = _topmost_paths([k for k in keeps if k.lower().startswith(p.lower().rstrip("\\") + "\\")])
        for k in inner:
            r = conn.execute("SELECT size, file_count FROM entries WHERE path = ?", (k,)).fetchone()
            if r:
                size -= r[0]
                count -= r[1]
        items.append({"path": p, "size": size, "count": count, "is_dir": bool(e[2]), "kept_inside": len(inner)})
        total += size
    items.sort(key=lambda x: x["size"], reverse=True)
    return {"total": total, "items": items}


def api_projection(q):
    """Como fica o espaço de C: e D: em cada fase do plano."""
    margin = int(float(q.get("margin_gb", 20)) * 1024 ** 3)
    drives = {d["drive"]: d for d in drives_info()}
    c, d = drives["C"], drives["D"]
    plan = build_plan("D")
    c_del = deletes_summary("C")
    archive_est, archive_max = plan["estimate"], plan["total"]  # max = sem compressão nenhuma

    # Fase 1: exclusões do C: aplicadas + pacote compactado do D: gravado no C:
    c_free_1 = c["free"] + c_del["total"] - archive_est
    c_free_1_worst = c["free"] + c_del["total"] - archive_max
    # Fase 2: D: formatado e restaurado; pacote removido do C:
    c_free_2 = c["free"] + c_del["total"]
    d_used_2 = plan["total"]
    d_free_2 = d["total"] - d_used_2

    if c_free_1_worst >= margin:
        verdict, msg = "folgado", "Cabe mesmo se a compactação não reduzir nada."
    elif c_free_1 >= margin:
        verdict, msg = "suficiente", "Cabe pela estimativa de compactação, mas sem folga para o pior caso."
    else:
        verdict, msg = "insuficiente", "O pacote compactado não cabe no C: com a margem de segurança."
    scan_drift = {}
    for letter, info in drives.items():
        sc = info.get("scan") or {}
        if sc:
            # sem used_at_scan (varreduras antigas) compara com o total lido, que ignora pastas protegidas
            base = sc.get("used_at_scan") or sc.get("bytes", 0)
            scan_drift[letter] = {"scanned_at": sc.get("finished"), "used_now": info["used"],
                                  "delta": info["used"] - base, "approx": not sc.get("used_at_scan")}
    return {
        "margin": margin, "verdict": verdict, "message": msg,
        "missing": max(0, margin - c_free_1), "missing_worst": max(0, margin - c_free_1_worst),
        "scan_drift": scan_drift,
        "C": {"total": c["total"], "used_now": c["used"], "free_now": c["free"],
              "delete_total": c_del["total"], "delete_items": c_del["items"][:15], "delete_count": len(c_del["items"]),
              "archive_estimate": archive_est, "archive_max": archive_max,
              "free_phase1": c_free_1, "free_phase1_worst": c_free_1_worst,
              "used_phase1": c["total"] - c_free_1, "free_final": c_free_2, "used_final": c["total"] - c_free_2},
        "D": {"total": d["total"], "used_now": d["used"], "free_now": d["free"], "keep_total": plan["total"],
              "keep_count": len(plan["items"]), "lost_total": plan["lost_total"],
              "used_final": d_used_2, "free_final": d_free_2},
    }


def api_export(_q):
    plan = build_plan("D")
    out = os.path.join(DATA, "plano-D.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"generated": time.strftime("%Y-%m-%d %H:%M:%S"), **plan}, f, ensure_ascii=False, indent=1)
    deletes = [{"path": p, "mark": m} for p, m in load_marks().items() if m == "delete"]
    with open(os.path.join(DATA, "excluir.json"), "w", encoding="utf-8") as f:
        json.dump(deletes, f, ensure_ascii=False, indent=1)
    return {"ok": True, "file": out, "deletes_file": os.path.join(DATA, "excluir.json")}


def api_scan(body):
    job = state["job"]
    if job and not job.done:
        return {"error": "já existe uma varredura em andamento"}
    drives = body.get("drives") or ["C", "D"]
    state["job"] = ScanJob(DB_PATH, drives)
    state["suggestions"] = None
    state["categories"] = {}
    state["job"].start()
    return {"ok": True}


def api_set_marks(body):
    paths = body.get("paths") or []
    mark = body.get("mark")
    if mark not in ("keep", "delete", None):
        return {"error": "marca inválida"}
    set_marks(paths, mark)
    return {"ok": True, "count": len(paths)}


EXEC_STATE = os.path.join(DATA, "executor-state.json")
EXEC_LOG = os.path.join(DATA, "executor.log")


def api_executor(_q):
    st = None
    if os.path.exists(EXEC_STATE):
        for _ in range(3):  # o executor substitui o arquivo atomicamente; tenta de novo se pegar no meio
            try:
                with open(EXEC_STATE, "rb") as f:  # lê tudo de uma vez e fecha logo (o executor não consegue
                    raw = f.read()                 # substituir o arquivo enquanto ele está aberto)
                st = json.loads(raw.decode("utf-8"))
                break
            except (OSError, ValueError):
                time.sleep(0.1)
    lines = []
    if os.path.exists(EXEC_LOG):
        with open(EXEC_LOG, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()[-120:]
    if st and st.get("plan"):  # o plano congelado é grande; a tela só precisa do resumo
        p = st["plan"]
        st["plan"] = {k: p[k] for k in ("frozen_at", "keep_total", "estimate", "lost_total") if k in p}
        st["plan"]["deletes_total"] = sum(d["size"] for d in p.get("deletes", []))
        st["plan"]["keep"] = [{"path": k["path"], "size": k["size"]} for k in p.get("keep", [])]
    return {"state": st, "log": [l.rstrip("\n") for l in lines], "now": time.time()}


def api_executor_launch(body):
    import ctypes
    script = os.path.join(HERE, "executor.py")
    sim = bool(body.get("simular"))
    params = f'"{script}"' + (" --simular" if sim else "")
    # "runas" mostra o UAC; a simulação não precisa de administrador
    rc = ctypes.windll.shell32.ShellExecuteW(None, "open" if sim else "runas", sys.executable, params, HERE, 1)
    if rc <= 32:
        return {"error": "O executor não foi aberto (permissão de administrador negada?)"}
    return {"ok": True}


def api_reveal(body):
    path = body.get("path", "")
    if os.path.exists(path):
        subprocess.Popen(["explorer", "/select,", path])
        return {"ok": True}
    return {"error": "caminho não existe"}


def api_destinations(_q):
    return {"items": distribution.list_destinations(db())}


def api_set_destinations(body):
    n = distribution.set_destinations(db(), body.get("items") or [])
    return {"ok": True, "count": n}


def api_preview_distribution(q):
    margin = int(float(q.get("margin_gb", 50)) * 1024 ** 3)
    drives = {d["drive"]: {"total": d["total"], "used": d["used"], "free": d["free"]} for d in drives_info()}
    return distribution.preview(db(), drives, margin)


def api_distribution_script(body):
    run = bool(body.get("run"))
    script = distribution.robocopy_script(distribution.list_destinations(db()), run)
    name = "distribuicao-real.cmd" if run else "distribuicao-ensaio.cmd"
    path = os.path.join(DATA, name)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(script)
    return {"ok": True, "path": path, "script": script}


GET_ROUTES = {"/api/status": api_status, "/api/children": api_children, "/api/files": api_files,
              "/api/categories": api_categories, "/api/suggestions": api_suggestions, "/api/marks": api_marks,
              "/api/plan": api_plan, "/api/projection": api_projection, "/api/executor": api_executor,
              "/api/destinations": api_destinations, "/api/preview-distribution": api_preview_distribution}
POST_ROUTES = {"/api/scan": api_scan, "/api/marks": api_set_marks, "/api/export": api_export, "/api/reveal": api_reveal,
               "/api/executor/launch": api_executor_launch,
               "/api/destinations": api_set_destinations, "/api/distribution-script": api_distribution_script}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _safe(self, fn, arg):
        try:
            with using_db():
                result = fn(arg)
        except Exception as e:  # noqa: BLE001 — o erro vai para a interface
            result, code = {"error": f"{type(e).__name__}: {e}"}, 500
        else:
            code = 200
        try:
            self._json(result, code)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass  # a página foi fechada/recarregada antes da resposta

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in GET_ROUTES:
            q = {k: v[-1] for k, v in parse_qs(u.query).items()}
            return self._safe(GET_ROUTES[u.path], q)
        rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        full = os.path.normpath(os.path.join(STATIC, rel))
        if not full.startswith(STATIC) or not os.path.isfile(full):
            self.send_error(404)
            return
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(full)[0] or "application/octet-stream") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path not in POST_ROUTES:
            self.send_error(404)
            return
        # só aceita requisições da própria página (evita que outro site acione a API)
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            self.send_error(403)
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError as e:
            return self._json({"error": f"JSON inválido: {e}"}, 400)
        self._safe(POST_ROUTES[u.path], body)


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Disk Cleaner em http://127.0.0.1:{PORT}")
    threading.Thread(target=warm_caches, daemon=True).start()
    srv.serve_forever()
