"""Regras de sugestão: o que provavelmente pode ser excluído (ou mantido)."""
import time

SAFE, REVIEW, KEEP = "seguro", "revisar", "manter"

# (nome da pasta, marcador irmão/filho que confirma que é regenerável, tipo do marcador)
#   tipo: "sibling" = arquivo/pasta ao lado; "sibling_ext" = arquivo com essa extensão ao lado;
#         "child" = arquivo dentro; None = sempre
REGENERABLE_DIRS = [
    ("node_modules", "package.json", "sibling", "Dependências npm — `npm install` recria"),
    (".venv", "pyvenv.cfg", "child", "Ambiente virtual Python — recriável"),
    ("venv", "pyvenv.cfg", "child", "Ambiente virtual Python — recriável"),
    ("__pycache__", None, None, "Bytecode Python — recriado automaticamente"),
    (".pytest_cache", None, None, "Cache do pytest"),
    (".mypy_cache", None, None, "Cache do mypy"),
    (".ruff_cache", None, None, "Cache do ruff"),
    (".next", "package.json", "sibling", "Build do Next.js — recriado no build"),
    (".nuxt", "package.json", "sibling", "Build do Nuxt — recriado no build"),
    (".turbo", None, None, "Cache do Turborepo"),
    (".parcel-cache", None, None, "Cache do Parcel"),
    ("target", "Cargo.toml", "sibling", "Build do Rust/Cargo — recriado no build"),
    ("bin", "csproj", "sibling_ext", "Saída de build .NET"),
    ("obj", "csproj", "sibling_ext", "Arquivos intermediários .NET"),
    ("Library", "ProjectSettings", "sibling", "Cache do Unity — reimportado ao abrir o projeto"),
    ("Temp", "ProjectSettings", "sibling", "Temporários do Unity"),
    ("Logs", "ProjectSettings", "sibling", "Logs do Unity"),
    (".godot", "project.godot", "sibling", "Cache do Godot — reimportado ao abrir"),
    (".gradle", None, None, "Cache do Gradle"),
    (".pio", "platformio.ini", "sibling", "Build/toolchains do PlatformIO"),
    ("dist", "package.json", "sibling", "Build de front-end (verifique se não é a única cópia publicada)"),
]

CACHE_DIR_NAMES = ["Cache", "Code Cache", "GPUCache", "ShaderCache", "GrShaderCache", "DawnGraphiteCache",
                   "DawnWebGPUCache", "DXCache", "GLCache", "NV_Cache", "npm-cache", "CrashDumps", "INetCache"]


def _range(prefix):
    p = prefix if prefix.endswith("\\") else prefix + "\\"
    return p, p[:-1] + "]"


def _topmost(rows):
    """Remove itens que estão dentro de outro item da lista."""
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
                       "AND name = '$RECYCLE.BIN' AND size > 0", note="Lixeira — esvazie pela Lixeira do Windows")


def rule_temp(conn):
    items = _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND size > 0 AND "
                        "(path LIKE 'C:\\Users\\%\\AppData\\Local\\Temp' OR path = 'C:\\Windows\\Temp' "
                        " OR path = 'C:\\Windows\\SoftwareDistribution\\Download')",
                  note="Pasta temporária do sistema")
    items += _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 0 AND category = 'temporario' "
                         "AND size >= 1048576 AND path NOT LIKE 'C:\\Windows\\%' AND name NOT IN ('pagefile.sys','swapfile.sys','hiberfil.sys')",
                   note="Arquivo temporário/backup/dump")
    return _topmost(items)


def rule_caches(conn):
    marks = ",".join("?" * len(CACHE_DIR_NAMES))
    items = _rows(conn, f"SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND size >= 10485760 "
                        f"AND name IN ({marks}) AND path LIKE '%\\AppData\\%'", CACHE_DIR_NAMES,
                  note="Cache de aplicativo — recriado automaticamente")
    items += _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND size > 0 AND ("
                         "path LIKE 'C:\\Users\\%\\AppData\\Local\\pip\\cache' OR path LIKE 'C:\\Users\\%\\.nuget\\packages' "
                         "OR path LIKE 'C:\\Users\\%\\AppData\\Local\\uv\\cache' OR path LIKE 'C:\\Users\\%\\AppData\\Local\\Unity\\cache' "
                         "OR path LIKE 'C:\\Users\\%\\AppData\\Local\\Yarn\\Cache' OR path LIKE 'C:\\Users\\%\\AppData\\Roaming\\npm-cache' "
                         "OR (depth = 1 AND name LIKE '%-cache'))",
                   note="Cache de pacotes/ferramentas — baixado de novo quando necessário")
    return _topmost(items)


def rule_downloads(conn):
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 0 AND size >= 5242880 "
                       "AND path LIKE 'C:\\Users\\%\\Downloads\\%' AND category IN ('instalador','compactado') "
                       "ORDER BY size DESC", note="Instalador/arquivo baixado — normalmente já foi usado")


def rule_windows_old(conn):
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE path = 'C:\\Windows.old'",
                 note="Instalação anterior do Windows. As sessões do Claude já foram copiadas para C:\\Users\\Vini\\Backup. "
                      "Remova pela Limpeza de Disco (\"Instalações anteriores do Windows\").")


def rule_chkdsk(conn):
    items = _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 1 AND depth = 1 AND name LIKE 'found.%'",
                  note="Fragmentos recuperados pelo chkdsk (arquivos .chk sem nome)")
    items += _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE depth = 1 AND is_dir = 1 AND name = 'msdownld.tmp'",
                   note="Restos de download de instalador")
    items += _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE depth = 1 AND is_dir = 0 AND name LIKE 'DumpStack.log%'",
                   note="Log de despejo de memória")
    return items


def rule_logs(conn):
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 0 AND category = 'log' "
                       "AND size >= 5242880 AND path NOT LIKE 'C:\\Windows\\%' ORDER BY size DESC",
                 note="Arquivo de log grande")


def rule_games(conn):
    return _rows(conn, "SELECT d.path, d.size, d.file_count, d.mtime FROM entries d JOIN entries p ON p.id = d.parent_id "
                       "WHERE d.is_dir = 1 AND p.name = 'common' AND p.path LIKE '%\\steamapps\\common' AND d.size > 0 "
                       "ORDER BY d.size DESC",
                 note="Jogo da Steam — pode ser reinstalado (mods e saves podem ficar dentro da pasta!)")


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
                          "note": f"Mesmo nome e tamanho que {newest} ({len(copies)} cópias)"})
    return items


def rule_big_old(conn):
    cutoff = time.time() - 365 * 86400
    return _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE is_dir = 0 AND size >= 1073741824 "
                       "AND mtime < ? AND path NOT LIKE 'C:\\Windows\\%' AND path NOT LIKE 'C:\\Program Files%' "
                       "AND path NOT LIKE '%\\steamapps\\%' AND name NOT IN ('pagefile.sys','swapfile.sys','hiberfil.sys') "
                       "ORDER BY size DESC", (cutoff,), note="Arquivo grande sem alteração há mais de 1 ano")


D_DISPOSABLE = {"$RECYCLE.BIN", "System Volume Information", "SteamLibrary", "msdownld.tmp", "terravania-cache",
                "terravania-unity-cache"}


def rule_d_keep(conn):
    rows = _rows(conn, "SELECT path, size, file_count, mtime FROM entries WHERE drive = 'D' AND depth = 1 AND is_dir = 1 "
                       "AND size > 0 ORDER BY size DESC")
    out = []
    for r in rows:
        name = r["path"][3:]
        if name in D_DISPOSABLE or name.lower().startswith("found."):
            continue
        r["note"] = "Pasta pessoal/de projeto no D: — será APAGADA na formatação se não for marcada como manter"
        out.append(r)
    return out


RULES = [
    ("d_keep", "D: — pastas que provavelmente você quer manter", KEEP, rule_d_keep,
     "Pastas de primeiro nível do D: com conteúdo pessoal ou de projetos. Tudo que não for marcado como Manter "
     "será perdido na formatação."),
    ("regenerable", "Dependências e builds regeneráveis", SAFE, rule_regenerable,
     "node_modules, .venv, bin/obj, Library do Unity, target do Rust… recriados pelas ferramentas."),
    ("caches", "Caches de aplicativos e ferramentas", SAFE, rule_caches,
     "Caches de navegador/Electron, pip, NuGet, Unity, shaders da GPU."),
    ("temp", "Arquivos temporários", SAFE, rule_temp, "Pastas Temp e arquivos .tmp/.bak/.dmp."),
    ("trash", "Lixeira", SAFE, rule_trash, "Conteúdo da Lixeira em cada unidade."),
    ("chkdsk", "Restos do chkdsk e de instaladores", SAFE, rule_chkdsk,
     "found.000 (fragmentos .chk), msdownld.tmp, DumpStack.log."),
    ("windows_old", "Instalação anterior do Windows", REVIEW, rule_windows_old,
     "C:\\Windows.old — o Windows apaga sozinho em ~10 dias."),
    ("downloads", "Instaladores e compactados em Downloads", REVIEW, rule_downloads,
     "Arquivos .exe/.msi/.zip/.iso baixados (≥ 5 MB)."),
    ("games", "Jogos da Steam (reinstaláveis)", REVIEW, rule_games,
     "Podem ser baixados de novo — confira mods e saves antes."),
    ("duplicates", "Arquivos duplicados (≥ 20 MB)", REVIEW, rule_duplicates,
     "Mesmo nome e tamanho em lugares diferentes; a cópia mais recente não aparece na lista."),
    ("big_old", "Arquivos grandes e antigos (≥ 1 GB, > 1 ano)", REVIEW, rule_big_old, "Candidatos para revisar."),
    ("logs", "Logs grandes (≥ 5 MB)", SAFE, rule_logs, "Arquivos .log."),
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
