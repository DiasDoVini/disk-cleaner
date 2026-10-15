"""Planejamento de distribuição: para cada pasta de origem, a pasta de destino desejada.

Nada é movido por este módulo. Ele só calcula o efeito sobre C: e D: (preview) e gera
um script robocopy para o usuário revisar e executar.
"""
import os
import time

SEP = "\\"


def norm(p):
    p = (p or "").strip().replace("/", SEP)
    while len(p) > 3 and p.endswith(SEP):
        p = p[:-1]
    return p


def drive_of(p):
    return p[:1].upper() if len(p) > 1 and p[1] == ":" else ""


def is_under(child, parent):
    c, p = child.lower(), parent.lower()
    return c != p and c.startswith(p.rstrip(SEP) + SEP)


def list_destinations(conn):
    return [{"path": r[0], "target": r[1], "note": r[2] or "", "updated": r[3]}
            for r in conn.execute("SELECT path, target, note, updated FROM destinations ORDER BY path")]


def set_destinations(conn, items):
    """items: [{path, target, note}]; target vazio remove o destino da pasta."""
    now = time.time()
    n = 0
    for it in items:
        path = norm(it.get("path"))
        if not path or drive_of(path) not in ("C", "D"):
            continue
        target = norm(it.get("target"))
        if not target:
            conn.execute("DELETE FROM destinations WHERE path = ?", (path,))
        else:
            if drive_of(target) not in ("C", "D"):
                continue
            conn.execute("INSERT OR REPLACE INTO destinations (path, target, note, updated) VALUES (?,?,?,?)",
                         (path, target, it.get("note") or "", now))
        n += 1
    conn.commit()
    return n


def _size_of(conn, path):
    r = conn.execute("SELECT size, file_count, is_dir FROM entries WHERE path = ?", (path,)).fetchone()
    return r


def preview(conn, drives, margin_bytes):
    """drives: {'C': {'total','used','free'}, 'D': {...}} (estado atual do disco)."""
    dests = list_destinations(conn)
    items, warnings = [], []
    for d in dests:
        r = _size_of(conn, d["path"])
        items.append({**d, "gross": r[0] if r else 0, "count": r[1] if r else 0, "found": bool(r),
                      "src_drive": drive_of(d["path"]), "dst_drive": drive_of(d["target"])})
    # tamanho líquido: desconta sub-itens que têm destino próprio (nearest ancestor)
    for it in items:
        it["net"] = it["gross"]
    for it in items:
        parents = [p for p in items if is_under(it["path"], p["path"])]
        if parents:
            nearest = max(parents, key=lambda p: len(p["path"]))
            nearest["net"] -= it["gross"]
    after = {k: dict(v) for k, v in drives.items()}
    moves = []
    seen_targets = {}
    for it in items:
        if not it["found"]:
            warnings.append({"path": it["path"], "msg": "origem não encontrada na varredura (re-varra ou corrija o caminho)"})
        if it["path"].lower() == it["target"].lower():
            continue
        if is_under(it["target"], it["path"]):
            warnings.append({"path": it["path"], "msg": "destino está dentro da própria origem"})
        key = it["target"].lower()
        if key in seen_targets:
            warnings.append({"path": it["path"], "msg": f"mesmo destino de {seen_targets[key]} (as pastas serão mescladas)"})
        seen_targets[key] = it["path"]
        cross = it["src_drive"] != it["dst_drive"]
        it["cross_drive"] = cross
        if cross and it["src_drive"] in after and it["dst_drive"] in after:
            after[it["src_drive"]]["used"] -= it["net"]
            after[it["src_drive"]]["free"] += it["net"]
            after[it["dst_drive"]]["used"] += it["net"]
            after[it["dst_drive"]]["free"] -= it["net"]
        moves.append(it)
    status = {}
    for k, a in after.items():
        if a["free"] < 0:
            status[k] = "estoura"
        elif a["free"] < margin_bytes:
            status[k] = "apertado"
        else:
            status[k] = "ok"
    return {"items": items, "warnings": warnings, "before": drives, "after": after, "status": status,
            "margin": margin_bytes, "moved_total": sum(i["net"] for i in moves if i.get("cross_drive"))}


def robocopy_script(dests, run=False):
    """Script .cmd. Por padrão é ensaio (/L: lista sem copiar). Mais profundo primeiro."""
    lines = ["@echo off", "chcp 65001 >nul",
             "rem Gerado pelo Disk Cleaner. " + ("EXECUÇÃO REAL (move e apaga a origem)." if run else "ENSAIO: nada é copiado (/L)."),
             "rem Feche os programas que usam essas pastas antes de executar a versão real.", ""]
    flags = "/E /COPY:DAT /DCOPY:DAT /XJ /R:1 /W:1 /NP /TEE"
    flags += " /MOVE" if run else " /L"
    for d in sorted(dests, key=lambda x: len(x["path"]), reverse=True):
        if d["path"].lower() == d["target"].lower():
            continue
        lines.append(f'robocopy "{d["path"]}" "{d["target"]}" {flags}')
        lines.append("if errorlevel 8 (echo FALHA em " + d["path"] + " & pause)")
    lines.append("echo Concluido.")
    lines.append("pause")
    return "\r\n".join(lines) + "\r\n"
