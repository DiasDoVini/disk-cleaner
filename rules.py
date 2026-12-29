"""Suggestion rules: what can probably be deleted (or should be kept).

Titles, descriptions and notes are i18n keys; they are translated when served (see server.api_suggestions)."""
import time

SAFE, REVIEW, KEEP = "safe", "review", "protect"

# (folder name, sibling/child marker confirming it is regenerable, marker kind, note i18n key)
#   kind: "sibling" = file/folder next to it; "sibling_ext" = file with that extension next to it;
#         "child" = file inside it; None = always
REGENERABLE_DIRS = [
    ("node_modules", "package.json", "sibling", "regen.node_modules"),
    (".venv", "pyvenv.cfg", "child", "regen.venv"),
    ("venv", "pyvenv.cfg", "child", "regen.venv"),
    ("__pycache__", None, None, "regen.pycache"),
    (".pytest_cache", None, None, "regen.pytest"),
    (".mypy_cache", None, None, "regen.mypy"),
    (".ruff_cache", None, None, "regen.ruff"),
    (".next", "package.json", "sibling", "regen.next"),
    (".nuxt", "package.json", "sibling", "regen.nuxt"),
    (".turbo", None, None, "regen.turbo"),
    (".parcel-cache", None, None, "regen.parcel"),
    ("target", "Cargo.toml", "sibling", "regen.cargo"),
    ("bin", "csproj", "sibling_ext", "regen.dotnet_bin"),
    ("obj", "csproj", "sibling_ext", "regen.dotnet_obj"),
    ("Library", "ProjectSettings", "sibling", "regen.unity_library"),
    ("Temp", "ProjectSettings", "sibling", "regen.unity_temp"),
    ("Logs", "ProjectSettings", "sibling", "regen.unity_logs"),
    (".godot", "project.godot", "sibling", "regen.godot"),
    (".gradle", None, None, "regen.gradle"),
    (".pio", "platformio.ini", "sibling", "regen.pio"),
    ("dist", "package.json", "sibling", "regen.dist"),
]

CACHE_DIR_NAMES = ["Cache", "Code Cache", "GPUCache", "ShaderCache", "GrShaderCache", "DawnGraphiteCache",
                   "DawnWebGPUCache", "DXCache", "GLCache", "NV_Cache", "npm-cache", "CrashDumps", "INetCache"]


def _range(prefix):
    p = prefix if prefix.endswith("\\") else prefix + "\\"
    return p, p[:-1] + "]"


def _topmost(rows):
    """Drop items that are inside another item of the list."""
    rows = sorted(rows, key=lambda r: r["path"].lower())
    out, last = [], None
    for r in rows:
        low = r["path"].lower()
        if last and low.startswith(last):
            continue
        out.append(r)
        last = low + "\\"
    return out


def _rows(cur, sql, args=(), note=None):
    res = []
    for path, size, count, mtime in cur.execute(sql, args):
        res.append({"path": path, "size": size, "count": count, "mtime": mtime, "note": note})
    return res


def rule_regenerable(conn):
    items = []
    for name, marker, kind, note in REGENERABLE_DIRS:
        base = "SELECT d.path, d.size, d.file_count, d.mtime FROM entries d WHERE d.is_dir = 1 AND d.name = ? AND d.size > 0"
        if kind == "sibling":
            sql = base + " AND EXISTS (SELECT 1 FROM entries s WHERE s.parent_id = d.parent_id AND s.name = ?)"
            args = (name, marker)
        elif kind == "sibling_ext":
            sql = base + " AND EXISTS (SELECT 1 FROM entries s WHERE s.parent_id = d.parent_id AND s.ext = ?)"
            args = (name, marker)
        elif kind == "child":
            sql = base + " AND EXISTS (SELECT 1 FROM entries s WHERE s.parent_id = d.id AND s.name = ?)"
            args = (name, marker)
        else:
            args = (name,)
            sql = base
        items += _rows(conn, sql, args, note)
    return _topmost(items)


def rule_trash(conn):
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND depth = 1 "
                       "AND name = '$RECYCLE.BIN' AND size > 0", note="note.trash")


def rule_temp(conn):
    items = _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND size > 0 AND "
                        "(path LIKE 'C:\\Users\\%\\AppData\\Local\\Temp' OR path = 'C:\\Windows\\Temp' "
                        " OR path = 'C:\\Windows\\SoftwareDistribution\\Download')",
                  note="note.temp_dir")
    items += _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 0 AND category = 'temporario' "
                         "AND size >= 1048576 AND path NOT LIKE 'C:\\Windows\\%' AND name NOT IN ('pagefile.sys','swapfile.sys','hiberfil.sys')",
                   note="note.temp_file")
    return _topmost(items)


def rule_caches(conn):
    marks = ",".join("?" * len(CACHE_DIR_NAMES))
    items = _rows(conn, f"SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND size >= 10485760 "
                        f"AND name IN ({marks}) AND path LIKE '%\\AppData\\%'", CACHE_DIR_NAMES,
                  note="note.cache_app")
    items += _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND size > 0 AND ("
                         "path LIKE 'C:\\Users\\%\\AppData\\Local\\pip\\cache' OR path LIKE 'C:\\Users\\%\\.nuget\\packages' "
                         "OR path LIKE 'C:\\Users\\%\\AppData\\Local\\uv\\cache' OR path LIKE 'C:\\Users\\%\\AppData\\Local\\Unity\\cache' "
                         "OR path LIKE 'C:\\Users\\%\\AppData\\Local\\Yarn\\Cache' OR path LIKE 'C:\\Users\\%\\AppData\\Roaming\\npm-cache' "
                         "OR (depth = 1 AND name LIKE '%-cache'))",
                   note="note.cache_pkg")
    return _topmost(items)


def rule_downloads(conn):
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 0 AND size >= 5242880 "
                       "AND path LIKE 'C:\\Users\\%\\Downloads\\%' AND category IN ('instalador','compactado') "
                       "ORDER BY size DESC", note="note.downloads")


def rule_windows_old(conn):
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE path = 'C:\\Windows.old'",
                 note="note.windows_old")


def rule_chkdsk(conn):
    items = _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND depth = 1 AND name LIKE 'found.%'",
                  note="note.chkdsk_found")
    items += _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE depth = 1 AND is_dir = 1 AND name = 'msdownld.tmp'",
                   note="note.msdownld")
    items += _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE depth = 1 AND is_dir = 0 AND name LIKE 'DumpStack.log%'",
                   note="note.dumpstack")
    return items


def rule_logs(conn):
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 0 AND category = 'log' "
                       "AND size >= 5242880 AND path NOT LIKE 'C:\\Windows\\%' ORDER BY size DESC",
                 note="note.log")


def rule_games(conn):
    return _rows(conn, "SELECT d.path, d.size, d.file_count, d.mtime FROM entries d JOIN entries p ON p.id = d.parent_id "
                       "WHERE d.is_dir = 1 AND p.name = 'common' AND p.path LIKE '%\\steamapps\\common' AND d.size > 0 "
                       "ORDER BY d.size DESC",
                 note="note.game")


def rule_duplicates(conn):
    rows = conn.execute(
        "SELECT e.name, e.size, e.path, e.mtime FROM entries e JOIN ("
        "  SELECT name, size FROM entries WHERE is_dir = 0 AND size >= 20971520 "
        "  GROUP BY name, size HAVING COUNT(*) > 1) g ON g.name = e.name AND g.size = e.size "
        "WHERE e.is_dir = 0 AND e.path NOT LIKE 'C:\\Windows\\%' AND e.path NOT LIKE 'C:\\Program Files%' "
        "AND e.path NOT LIKE '%\\steamapps\\%' ORDER BY e.size DESC, e.name, e.mtime DESC").fetchall()
    groups = {}
    for name, size, path, mtime in rows:
        groups.setdefault((name, size), []).append((path, mtime))
    items = []
    for (name, size), copies in groups.items():
        if len(copies) < 2:
            continue
        newest = copies[0][0]
        for path, mtime in copies[1:]:
            items.append({"path": path, "size": size, "count": 1, "mtime": mtime,
                          "note": "note.duplicate",
                          "note_args": {"newest": newest, "copies": len(copies)}})
    return items


def rule_big_old(conn):
    cutoff = time.time() - 365 * 86400
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 0 AND size >= 1073741824 "
                       "AND mtime < ? AND path NOT LIKE 'C:\\Windows\\%' AND path NOT LIKE 'C:\\Program Files%' "
                       "AND path NOT LIKE '%\\steamapps\\%' AND name NOT IN ('pagefile.sys','swapfile.sys','hiberfil.sys') "
                       "ORDER BY size DESC", (cutoff,), note="note.big_old")


# Top-level folders on D: that are never worth keeping (system folders and leftovers).
D_DISPOSABLE = {"$RECYCLE.BIN", "System Volume Information", "SteamLibrary", "msdownld.tmp"}


def rule_d_keep(conn):
    rows = _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE drive = 'D' AND depth = 1 AND is_dir = 1 "
                       "AND size > 0 ORDER BY size DESC")
    out = []
    for r in rows:
        name = r["path"][3:]
        if name in D_DISPOSABLE or name.lower().startswith("found."):
            continue
        r["note"] = "note.d_keep"
        out.append(r)
    return out


def _rule(rid, risk, fn):
    return (rid, f"rule.{rid}.title", risk, fn, f"rule.{rid}.desc")


RULES = [
    _rule("d_keep", KEEP, rule_d_keep),
    _rule("regenerable", SAFE, rule_regenerable),
    _rule("caches", SAFE, rule_caches),
    _rule("temp", SAFE, rule_temp),
    _rule("trash", SAFE, rule_trash),
    _rule("chkdsk", SAFE, rule_chkdsk),
    _rule("windows_old", REVIEW, rule_windows_old),
    _rule("downloads", REVIEW, rule_downloads),
    _rule("games", REVIEW, rule_games),
    _rule("duplicates", REVIEW, rule_duplicates),
    _rule("big_old", REVIEW, rule_big_old),
    _rule("logs", SAFE, rule_logs),
]


def compute_all(conn):
    out = []
    for rid, title, risk, fn, desc in RULES:
        t = time.time()
        items = fn(conn)
        items.sort(key=lambda r: r["size"] or 0, reverse=True)
        out.append({"id": rid, "title": title, "risk": risk, "description": desc, "items": items,
                    "total": sum(r["size"] or 0 for r in items), "elapsed": round(time.time() - t, 2)})
    return out
