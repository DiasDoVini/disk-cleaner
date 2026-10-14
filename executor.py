"""Executor do plano do Disk Cleaner (CLI).

Executa, com confirmação a cada etapa, o plano montado no app:
  1. preparar   congela o plano (marcações atuais) e confere pré-requisitos
  2. limpar_c   exclui do C: os itens marcados Excluir
  3. compactar  compacta para o C: o que está marcado Manter no D:
  4. verificar  relê os pacotes e confere CRC, quantidade e tamanho dos arquivos
  5. formatar   formata o D: (NTFS) e verifica o volume
  6. restaurar  extrai os pacotes de volta no D: e confere
  7. finalizar  (opcional) remove os pacotes do C:

Uso:  py executor.py            menu interativo (pede elevação de administrador)
      py executor.py --simular  mostra o que cada etapa faria, sem alterar nada

O progresso fica em data/executor-state.json e o registro em data/executor.log,
que a aba "Execução" do app acompanha.
"""
import argparse
import ctypes
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import traceback
import zipfile

from categories import category_of, should_deflate

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
STATE_PATH = os.path.join(DATA, "executor-state.json")
LOG_PATH = os.path.join(DATA, "executor.log")
BACKUP_DIR = r"C:\Backup\D-manter"
TARGET = "D"
TARGET_ROOT = TARGET + ":\\"
GB = 1024 ** 3
MARGIN = 20 * GB
CHUNK = 4 * 1024 * 1024
FORMAT_LABEL = "Disco 2"

PHASES = [
    ("preparar", "Congelar o plano e conferir pré-requisitos"),
    ("limpar_c", "Excluir do C: os itens marcados Excluir"),
    ("compactar", "Compactar para o C: o que será mantido do D:"),
    ("verificar", "Verificar a integridade dos pacotes"),
    ("formatar", "Formatar o D: (NTFS) e verificar o volume"),
    ("saude", "Verificar a saúde do SSD do D: (SMART + teste)"),
    ("restaurar", "Restaurar os pacotes no D: e conferir"),
    ("finalizar", "Remover os pacotes do C: (opcional)"),
]
TITLES = dict(PHASES)


# ------------------------------------------------------------------ utilidades
def lp(path):
    """Prefixo de caminho longo do Windows (> 260 caracteres)."""
    return path if path.startswith("\\\\?\\") else "\\\\?\\" + path


def fmt(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f} {unit}".replace(".", ",") if unit != "B" else f"{int(n)} B"
        n /= 1024


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


SIMULATING = False


def log(msg):
    line = f"{now()}  {msg}"
    print(msg)
    if SIMULATING:  # a simulação não deixa rastro no registro de execução
        return
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def ask(prompt):
    try:
        return input(prompt).replace("﻿", "").strip()  # entrada redirecionada pode trazer BOM
    except EOFError:
        return ""


def _norm(text):
    return " ".join(text.upper().replace(":", "").split())


def confirm_word(word, what):
    print()
    print(what)
    typed = ask(f'Digite {word} para confirmar (Enter cancela): ')
    if _norm(typed) == _norm(word):  # tolera minúsculas, espaços extras e "D:" com dois-pontos
        return True
    log(f"Cancelado: a confirmação não conferiu (esperado '{word}', digitado '{typed}').")
    return False


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False


def relaunch_as_admin(argv):
    params = " ".join(f'"{a}"' for a in [os.path.abspath(__file__)] + argv)
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, HERE, 1)
    return rc > 32


# Python 32 bits num Windows 64 bits abriria o PowerShell 32 bits (SysWOW64), que não enxerga o caminho de
# processos 64 bits e roda os cmdlets de disco em modo de compatibilidade. Sysnative aponta para o 64 bits.
_SYSNATIVE_PS = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Sysnative", "WindowsPowerShell", "v1.0",
                             "powershell.exe")
POWERSHELL = _SYSNATIVE_PS if os.path.exists(_SYSNATIVE_PS) else "powershell"


def powershell(cmd):
    full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='Stop'; " + cmd
    r = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", full],
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace").strip()
    err = r.stderr.decode("utf-8", "replace").strip()
    return r.returncode, out, err


def free_space(drive):
    return shutil.disk_usage(drive + ":\\").free


def processes_on(drive):
    """Processos cujo executável está na unidade. Levanta erro se não conseguir consultar (nunca supõe 'nenhum')."""
    rc, out, err = powershell(
        f"Get-CimInstance Win32_Process | Where-Object {{ $_.ExecutablePath -like '{drive}:\\*' }} | "
        "ForEach-Object { \"$($_.ProcessId)`t$($_.Name)`t$($_.ExecutablePath)\" }")
    if rc != 0:
        raise RuntimeError(f"não consegui listar os processos: {err or out}")
    procs = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0].isdigit():
            procs.append({"pid": int(parts[0]), "name": parts[1], "path": parts[2]})
    return procs


def ensure_no_processes_on(drive, sim, reason):
    procs = processes_on(drive)
    if not procs:
        return True
    print(f"\nProcessos rodando a partir do {drive}: ({reason}):")
    for p in procs:
        print(f"  PID {p['pid']:>6}  {p['name']:<16} {p['path']}")
    if sim:
        print("(simulação: eles seriam encerrados após confirmação)")
        return True
    if not confirm_word("ENCERRAR", "Esses programas precisam ser fechados. Posso encerrá-los agora?"):
        log("Cancelado: processos no D: continuam abertos.")
        return False
    for p in procs:
        subprocess.run(["taskkill", "/PID", str(p["pid"]), "/T", "/F"], capture_output=True)
    time.sleep(2)
    left = processes_on(drive)
    if left:
        log(f"Ainda há {len(left)} processo(s) no {drive}: — feche-os manualmente e tente de novo.")
        return False
    log("Processos encerrados.")
    return True


def zip_date(mtime):
    t = time.localtime(max(mtime or 0, 315532800))  # zip não guarda datas antes de 1980
    return (min(max(t.tm_year, 1980), 2107),) + tuple(t[1:6])


def archive_name(path):
    rel = path[len(TARGET_ROOT):].strip("\\") or "raiz"
    safe = "".join(c if c not in '<>:"/|?*' else "_" for c in rel.replace("\\", "__"))
    return safe + ".zip"


def starts_inside(path, parent):
    return path.lower().startswith(parent.lower().rstrip("\\") + "\\")


# ------------------------------------------------------------------ estado
class State:
    def __init__(self, readonly=False):
        self.readonly = readonly  # simulação: nunca grava o estado
        self.data = {}
        if os.path.exists(STATE_PATH):
            with open(STATE_PATH, encoding="utf-8") as f:
                self.data = json.load(f)
        self.data.setdefault("phases", {})
        for pid, title in PHASES:
            self.data["phases"].setdefault(pid, {"status": "pendente"})
            self.data["phases"][pid]["title"] = title
        self.data.setdefault("archives", {})
        self.data.setdefault("progress", None)
        self._last = 0

    def save(self, force=True):
        if self.readonly:
            return
        t = time.time()
        if not force and t - self._last < 0.7:
            return
        self._last = t
        self.data["updated"] = t
        tmp = STATE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        # o app lê este arquivo a cada 2 s; enquanto ele está aberto o Windows recusa a troca (WinError 5)
        for attempt in range(40):
            try:
                os.replace(tmp, STATE_PATH)
                return
            except PermissionError:
                time.sleep(0.05)
        if force:
            os.replace(tmp, STATE_PATH)  # estado importante: deixa o erro aparecer
        # atualização de progresso: perder uma não faz diferença; não interrompe a etapa

    def phase(self, pid):
        return self.data["phases"][pid]

    def set_phase(self, pid, status, message=None):
        ph = self.phase(pid)
        ph["status"] = status
        if status == "executando":
            ph["started"] = time.time()
            ph.pop("finished", None)
        elif status in ("concluida", "erro", "interrompida", "aceita"):
            ph["finished"] = time.time()
        if message is not None:
            ph["message"] = message
        self.save()

    def start_progress(self, pid, total, unit="bytes"):
        self.data["progress"] = {"phase": pid, "total": total, "done": 0, "files": 0, "errors": 0,
                                 "current": "", "unit": unit, "started": time.time()}
        self.save()

    def tick(self, done=None, add=0, files=0, current=None, errors=0, total=None):
        p = self.data["progress"]
        if p is None:
            return
        if done is not None:
            p["done"] = done
        p["done"] += add
        p["files"] += files
        p["errors"] += errors
        if current is not None:
            p["current"] = current
        if total is not None:
            p["total"] = total
        self.save(force=False)

    def mark_interrupted(self):
        for pid, ph in self.data["phases"].items():
            if ph.get("status") == "executando":
                ph["status"] = "interrompida"
                ph["message"] = "O executor foi fechado durante esta etapa; ela pode ser retomada."
        self.save()


# ------------------------------------------------------------------ 1. preparar
def phase_preparar(st, sim):
    import server  # reaproveita as consultas do app (mesmo banco)

    with server.using_db():
        drives = {d["drive"]: d for d in server.drives_info()}
        plan = server.build_plan(TARGET)
        dels = server.deletes_summary("C")
        marks = server.load_marks()

    print("\nConferindo a varredura…")
    for letter in ("C", TARGET):
        sc = drives[letter].get("scan")
        if not sc:
            log(f"A unidade {letter}: nunca foi varrida. Faça a varredura no app primeiro.")
            return False
        base = sc.get("used_at_scan") or sc.get("bytes", 0)
        drift = drives[letter]["used"] - base
        if abs(drift) > 2 * GB:
            print(f"  ⚠ {letter}: mudou {fmt(drift)} desde a varredura de {time.strftime('%d/%m %H:%M', time.localtime(sc['finished']))}.")
            if not sim and ask("  Recomendo varrer de novo no app. Continuar mesmo assim? (s/N) ").lower() != "s":
                return False

    c_keeps = [p for p, m in marks.items() if m == "keep" and p.upper().startswith("C:\\")]
    deletes = []
    for it in dels["items"]:
        inside = [k for k in c_keeps if starts_inside(k, it["path"])]
        deletes.append({"path": it["path"], "size": it["size"], "count": it["count"], "keep_inside": inside})
    keep = [{"path": i["path"], "size": i["size"], "count": i["count"], "is_dir": i.get("is_dir", True),
             "excluded": [x["path"] for x in i["excluded"]], "estimate": i.get("estimate", i["size"])}
            for i in plan["items"] if not i.get("missing")]
    missing = [i["path"] for i in plan["items"] if i.get("missing")]
    keep_total = sum(k["size"] for k in keep)
    estimate = sum(k["estimate"] for k in keep)
    c_free = free_space("C")

    print("\n=== Resumo do plano ===")
    print(f"Excluir do C:   {len(deletes)} itens · {fmt(dels['total'])}")
    for d in deletes[:8]:
        extra = f"  (mantendo {len(d['keep_inside'])} item(ns) dentro)" if d["keep_inside"] else ""
        print(f"   - {fmt(d['size']):>10}  {d['path']}{extra}")
    if len(deletes) > 8:
        print(f"   … e mais {len(deletes) - 8}")
    print(f"\nManter do D:    {len(keep)} itens · {fmt(keep_total)} (pacote ≈ {fmt(estimate)})")
    for k in keep:
        ex = f"  (sem {len(k['excluded'])} subitem(ns) marcados Excluir)" if k["excluded"] else ""
        print(f"   + {fmt(k['size']):>10}  {k['path']}{ex}")
    if missing:
        print(f"   ⚠ não encontrados na varredura (ignorados): {', '.join(missing)}")
    print(f"\nSerá PERDIDO no D: (sem marca Manter): {fmt(plan['lost_total'])}")
    for x in plan["lost"][:10]:
        print(f"   x {fmt(x['size']):>10}  {x['path']}")
    after = c_free + dels["total"] - keep_total
    print(f"\nC: livre hoje {fmt(c_free)} → antes de formatar ≈ {fmt(c_free + dels['total'] - estimate)}"
          f" (pior caso {fmt(after)}, margem exigida {fmt(MARGIN)})")
    if after < MARGIN:
        log("O pacote não cabe no C: no pior caso. Ajuste o plano no app (aba Projeção).")
        return False
    if not sim and ask("\nCongelar este plano para execução? (s/N) ").lower() != "s":
        return False
    st.data["plan"] = {"frozen_at": time.time(), "deletes": deletes, "keep": keep, "keep_total": keep_total,
                       "estimate": estimate, "lost_total": plan["lost_total"],
                       "lost": [{"path": x["path"], "size": x["size"]} for x in plan["lost"][:50]]}
    st.data["archives"] = {}
    if sim:
        print("\n(simulação: plano congelado só na memória; nada foi gravado)")
        return True
    log(f"Plano congelado: excluir {fmt(dels['total'])} do C:, manter {fmt(keep_total)} do D:.")
    return True


# ------------------------------------------------------------------ 2. limpar_c
def is_protected(path):
    p = path.rstrip("\\").lower()
    if p == r"c:\windows.old" or p.startswith("c:\\windows.old\\"):
        return False
    home = os.path.expanduser("~").lower()
    exact = {"c:", r"c:\users", home, home + r"\documents", home + r"\desktop", home + r"\downloads",
             home + r"\appdata", home + r"\appdata\local", home + r"\appdata\roaming", r"c:\program files",
             r"c:\program files (x86)", r"c:\programdata", r"c:\windows", r"c:\backup"}
    if p in exact:
        return True
    for parent in (r"c:\windows", r"c:\program files", r"c:\program files (x86)", HERE.lower(), BACKUP_DIR.lower(), home + r"\backup", home + r"\.claude"):
        if p == parent or p.startswith(parent + "\\"):
            return True
    return False


def _rm_error(errors):
    def handler(func, path, exc):
        try:
            os.chmod(path, stat.S_IWRITE)
            func(path)
        except OSError as e:
            errors.append(f"{path}: {e.strerror or e}")
    return handler


def delete_path(path, errors):
    p = lp(path)
    if os.path.isjunction(p) or os.path.islink(p):
        os.rmdir(p) if os.path.isdir(p) else os.remove(p)
    elif os.path.isdir(p):
        shutil.rmtree(p, onexc=_rm_error(errors))
    elif os.path.exists(p):
        try:
            os.remove(p)
        except PermissionError:
            os.chmod(p, stat.S_IWRITE)
            os.remove(p)


def delete_except(root, keeps, errors):
    """Apaga tudo dentro de root, exceto os caminhos em keeps (e as pastas que levam até eles)."""
    with os.scandir(lp(root)) as it:
        for e in it:
            full = os.path.join(root, e.name)
            if any(k.lower() == full.lower() for k in keeps):
                continue
            if any(starts_inside(k, full) for k in keeps):
                delete_except(full, keeps, errors)
            else:
                try:
                    delete_path(full, errors)
                except OSError as ex:
                    errors.append(f"{full}: {ex.strerror or ex}")


def take_ownership(path):
    for answer in ("S", "Y"):  # resposta padrão do takeown depende do idioma do Windows
        r = subprocess.run(["takeown", "/F", path, "/R", "/A", "/D", answer], capture_output=True)
        if r.returncode == 0:
            break
    subprocess.run(["icacls", path, "/grant", "*S-1-5-32-544:F", "/T", "/C", "/Q"], capture_output=True)


def phase_limpar_c(st, sim):
    plan = st.data["plan"]
    items = [d for d in plan["deletes"] if not is_protected(d["path"])]
    blocked = [d["path"] for d in plan["deletes"] if is_protected(d["path"])]
    total = sum(d["size"] for d in items)
    print(f"\n{len(items)} itens do C: serão APAGADOS DEFINITIVAMENTE (não vão para a Lixeira) · {fmt(total)}")
    for d in items[:15]:
        print(f"   - {fmt(d['size']):>10}  {d['path']}")
    if len(items) > 15:
        print(f"   … e mais {len(items) - 15} (lista completa em data/executor-state.json)")
    if blocked:
        print("   Protegidos, não serão apagados: " + ", ".join(blocked))
    if sim:
        return True
    if not confirm_word("EXCLUIR", "Esta exclusão não pode ser desfeita."):
        return False
    before = free_space("C")
    st.start_progress("limpar_c", total)
    all_errors = []
    for d in items:
        path = d["path"]
        st.tick(current=path)
        if not os.path.lexists(lp(path)):
            log(f"  já não existe: {path}")
            st.tick(add=d["size"], files=1)
            continue
        errors = []
        try:
            if d["keep_inside"]:
                delete_except(path, d["keep_inside"], errors)
            else:
                delete_path(path, errors)
            if errors and path.lower().startswith(r"c:\windows.old"):
                log(f"  {len(errors)} arquivo(s) protegidos em {path}; assumindo a posse e tentando de novo…")
                take_ownership(path)
                errors = []
                delete_path(path, errors)
        except OSError as e:
            errors.append(f"{path}: {e.strerror or e}")
        if errors:
            log(f"  ⚠ {path}: {len(errors)} erro(s), ex.: {errors[0]}")
            all_errors += errors
        else:
            log(f"  apagado: {path} ({fmt(d['size'])})")
        st.tick(add=d["size"], files=1, errors=len(errors))
    freed = free_space("C") - before
    st.data["limpar_c_errors"] = all_errors[:500]
    log(f"C: liberou {fmt(freed)} · livre agora {fmt(free_space('C'))} · {len(all_errors)} erro(s).")
    return True


# ------------------------------------------------------------------ 3. compactar
def compress_item(src, root, zip_path, excluded, st=None):
    """Compacta src (pasta ou arquivo) em zip_path, com nomes relativos a root. Devolve o manifesto."""
    manifest = {"source": src, "archive": os.path.basename(zip_path), "created": now(), "files": 0,
                "bytes": 0, "dirs": 0, "entries": [], "links": [], "errors": []}
    excl = [e.lower().rstrip("\\") for e in excluded]

    def is_excluded(path):
        low = path.lower()
        return any(low == e or low.startswith(e + "\\") for e in excl)

    def arc(path):
        return path[len(root):].replace("\\", "/")

    partial = zip_path + ".parcial"
    with zipfile.ZipFile(lp(partial), "w", allowZip64=True, compresslevel=1) as zf:
        def add_file(full, st_result):
            a = arc(full)
            zi = zipfile.ZipInfo(a, date_time=zip_date(st_result.st_mtime))
            zi.file_size = st_result.st_size
            dot = full.rfind(".")
            ext = full[dot + 1:].lower() if dot > full.rfind("\\") else ""
            zi.compress_type = zipfile.ZIP_DEFLATED if should_deflate(category_of(ext)) else zipfile.ZIP_STORED
            zi.compress_level = 1  # zf.open(zi, "w") não herda o compresslevel do ZipFile
            zi._compresslevel = 1  # nome do atributo em versões antigas do Python
            try:
                src_f = open(lp(full), "rb")
            except OSError as e:
                manifest["errors"].append(f"{full}: {e.strerror or e}")
                if st:
                    st.tick(errors=1)
                return
            written = 0
            try:
                with src_f, zf.open(zi, "w", force_zip64=True) as dst:
                    while True:
                        buf = src_f.read(CHUNK)
                        if not buf:
                            break
                        dst.write(buf)
                        written += len(buf)
                        if st:
                            st.tick(add=len(buf), current=full)
            except OSError as e:
                manifest["errors"].append(f"{full}: leitura interrompida ({e.strerror or e}) — arquivo incompleto no pacote")
                if st:
                    st.tick(errors=1)
            manifest["entries"].append([a, written, st_result.st_mtime])
            manifest["files"] += 1
            manifest["bytes"] += written
            if st:
                st.tick(files=1)

        top = os.stat(lp(src), follow_symlinks=False)
        if not stat.S_ISDIR(top.st_mode):
            add_file(src, top)
        else:
            stack = [src]
            while stack:
                d = stack.pop()
                try:
                    dst_ = os.stat(lp(d))
                    zf.writestr(zipfile.ZipInfo(arc(d).rstrip("/") + "/", date_time=zip_date(dst_.st_mtime)), b"")
                    manifest["dirs"] += 1
                    with os.scandir(lp(d)) as it:
                        entries = list(it)
                except OSError as e:
                    manifest["errors"].append(f"{d}: pasta ilegível ({e.strerror or e})")
                    if st:
                        st.tick(errors=1)
                    continue
                for e in entries:
                    full = os.path.join(d, e.name)
                    if is_excluded(full):
                        continue
                    try:
                        s = e.stat(follow_symlinks=False)
                    except OSError as ex:
                        manifest["errors"].append(f"{full}: {ex.strerror or ex}")
                        continue
                    if getattr(s, "st_file_attributes", 0) & 0x400:  # junction/symlink: não segue
                        manifest["links"].append(full)
                    elif stat.S_ISDIR(s.st_mode):
                        stack.append(full)
                    else:
                        add_file(full, s)
    os.replace(lp(partial), lp(zip_path))
    with open(zip_path + ".manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False)
    return manifest


def phase_compactar(st, sim):
    plan = st.data["plan"]
    keep = plan["keep"]
    todo = [k for k in keep if st.data["archives"].get(k["path"], {}).get("status") != "ok"]
    need = sum(k["size"] for k in todo)
    c_free = free_space("C")
    print(f"\n{len(todo)} de {len(keep)} itens a compactar · {fmt(need)} · destino {BACKUP_DIR}")
    print(f"C: livre: {fmt(c_free)}")
    if sim and st.phase("limpar_c")["status"] not in DONE:
        c_free += sum(d["size"] for d in plan["deletes"] if not is_protected(d["path"]))
        print(f"(simulação: considerando que limpar_c já liberou o espaço → {fmt(c_free)})")
    if c_free - need < MARGIN:
        est = sum(k["estimate"] for k in todo)
        if c_free - est < MARGIN:
            log(f"Espaço insuficiente no C: (precisa de ~{fmt(est)} + {fmt(MARGIN)} de margem). Rode a etapa limpar_c antes.")
            return False
        print(f"⚠ Só cabe se a compressão render o estimado (~{fmt(est)}).")
    if not ensure_no_processes_on(TARGET, sim, "eles podem estar alterando arquivos que serão compactados"):
        return False
    if sim:
        for k in todo:
            print(f"   {archive_name(k['path']):<45} ← {k['path']} ({fmt(k['size'])})")
        return True
    if ask("Iniciar a compactação? (s/N) ").lower() != "s":
        return False
    os.makedirs(BACKUP_DIR, exist_ok=True)
    st.start_progress("compactar", sum(k["size"] for k in keep))
    st.tick(add=sum(k["size"] for k in keep if k not in todo))
    total_err = 0
    for k in todo:
        name = archive_name(k["path"])
        zpath = os.path.join(BACKUP_DIR, name)
        log(f"Compactando {k['path']} → {name}")
        st.data["archives"][k["path"]] = {"status": "executando", "archive": zpath}
        st.save()
        t0 = time.time()
        try:
            m = compress_item(k["path"], TARGET_ROOT, zpath, k["excluded"], st)
        except OSError as e:
            log(f"  ✗ falhou: {e}")
            st.data["archives"][k["path"]] = {"status": "erro", "archive": zpath, "message": str(e)}
            st.save()
            return False
        zsize = os.path.getsize(lp(zpath))
        st.data["archives"][k["path"]] = {"status": "ok", "archive": zpath, "files": m["files"], "bytes": m["bytes"],
                                          "zip_size": zsize, "errors": len(m["errors"]), "links": len(m["links"])}
        st.save()
        total_err += len(m["errors"])
        log(f"  ok: {m['files']} arquivos, {fmt(m['bytes'])} → {fmt(zsize)} em {int(time.time() - t0)} s"
            + (f" · ⚠ {len(m['errors'])} erro(s) de leitura" if m["errors"] else "")
            + (f" · {len(m['links'])} link(s) não seguidos" if m["links"] else ""))
    log(f"Compactação concluída · {total_err} erro(s) de leitura no D:.")
    return True


# ------------------------------------------------------------------ 4. verificar
def verify_archive(zpath, manifest, st=None):
    errors = []
    expected = {e[0]: e[1] for e in manifest["entries"]}
    with zipfile.ZipFile(lp(zpath)) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        seen = set()
        for i in infos:
            seen.add(i.filename)
            if i.filename in expected and expected[i.filename] != i.file_size:
                errors.append(f"{i.filename}: tamanho {i.file_size} ≠ {expected[i.filename]}")
            try:
                with zf.open(i) as f:  # ler até o fim confere o CRC
                    while True:
                        buf = f.read(CHUNK)
                        if not buf:
                            break
                        if st:
                            st.tick(add=len(buf), current=f"{os.path.basename(zpath)}: {i.filename}")
            except (zipfile.BadZipFile, OSError) as e:
                errors.append(f"{i.filename}: {e}")
            if st:
                st.tick(files=1)
        missing = set(expected) - seen
        errors += [f"{a}: ausente no pacote" for a in sorted(missing)[:100]]
    return errors


def _error_path(err):
    return err.split(": ", 1)[0]  # "D:\pasta\arquivo.ext: mensagem" (o ":" de "D:\" não é seguido de espaço)


def _copy_whole(path, dst, chunk):
    """Copia path inteiro para dst; devolve o tamanho copiado ou levanta OSError."""
    size = os.stat(lp(path)).st_size
    done = 0
    with open(lp(path), "rb") as src, open(lp(dst), "wb") as out:
        while True:
            buf = src.read(chunk)
            if not buf:
                break
            out.write(buf)
            done += len(buf)
    if done != size:
        raise OSError(f"leu {done} de {size} bytes")
    return size


def retry_unreadable(st, arcs):
    """Tenta ler de novo os arquivos que falharam na compactação.

    Os que agora leem inteiros vão para <pacote>.recuperados.zip, que a restauração extrai por cima
    da versão incompleta. Devolve a lista de arquivos que continuam ilegíveis.
    """
    still_failed = []
    tmp = os.path.join(BACKUP_DIR, "_recuperando.tmp")
    for k, a in arcs:
        with open(a["archive"] + ".manifest.json", encoding="utf-8") as f:
            m = json.load(f)
        paths = []
        for e in m["errors"]:
            p = _error_path(e)
            try:
                if os.path.isfile(lp(p)):
                    paths.append(p)
            except OSError:
                still_failed.append(p)
        if not paths:
            continue
        rec_zip = a["archive"][:-4] + ".recuperados.zip"
        rec = {"source": k["path"], "archive": os.path.basename(rec_zip), "created": now(), "entries": [], "errors": []}
        with zipfile.ZipFile(lp(rec_zip), "w", allowZip64=True) as zf:
            for p in paths:
                log(f"  tentando ler de novo: {p}")
                ok = False
                for chunk in (CHUNK, 1024 * 1024, 64 * 1024):  # blocos menores contornam alguns erros de leitura
                    try:
                        size = _copy_whole(p, tmp, chunk)
                        mtime = os.stat(lp(p)).st_mtime
                        zi = zipfile.ZipInfo(p[len(TARGET_ROOT):].replace("\\", "/"), date_time=zip_date(mtime))
                        zi.compress_type = zipfile.ZIP_STORED
                        with open(lp(tmp), "rb") as src, zf.open(zi, "w", force_zip64=True) as dst:
                            shutil.copyfileobj(src, dst, CHUNK)
                        rec["entries"].append([zi.filename, size, mtime])
                        ok = True
                        break
                    except OSError as e:
                        last = e
                        time.sleep(1)
                if ok:
                    log(f"    ✓ recuperado ({fmt(size)})")
                else:
                    log(f"    ✗ continua ilegível: {last}")
                    rec["errors"].append(f"{p}: {last}")
                    still_failed.append(p)
        if os.path.exists(lp(tmp)):
            os.remove(lp(tmp))
        with open(rec_zip + ".manifest.json", "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False)
        problems = verify_archive(rec_zip, rec)
        if problems:
            log(f"  ✗ pacote de recuperados com problema: {problems[0]}")
            still_failed += [TARGET_ROOT + e[0].replace("/", "\\") for e in rec["entries"]]
            a.pop("recovery", None)
        else:
            a["recovery"] = {"archive": rec_zip, "recovered": len(rec["entries"]), "failed": len(rec["errors"])}
        st.save()
    return still_failed


def phase_verificar(st, sim):
    plan = st.data["plan"]
    if sim:
        print(f"Releria os {len(plan['keep'])} pacotes ({fmt(plan['keep_total'])}) conferindo CRC, quantidade e tamanho.")
        return True
    arcs = [(k, st.data["archives"].get(k["path"], {})) for k in plan["keep"]]
    not_ok = [k["path"] for k, a in arcs if a.get("status") != "ok"]
    if not_ok:
        log("Pacotes ainda não criados: " + ", ".join(not_ok))
        return False
    st.start_progress("verificar", sum(a["bytes"] for _, a in arcs))
    problems, read_errors = 0, 0
    for k, a in arcs:
        with open(a["archive"] + ".manifest.json", encoding="utf-8") as f:
            m = json.load(f)
        log(f"Verificando {os.path.basename(a['archive'])}…")
        errs = verify_archive(a["archive"], m, st)
        a["verified"] = not errs
        a["verify_errors"] = errs[:200]
        read_errors += len(m["errors"])
        if errs:
            problems += len(errs)
            log(f"  ✗ {len(errs)} problema(s), ex.: {errs[0]}")
        else:
            log(f"  ok ({a['files']} arquivos)" + (f" · {len(m['errors'])} arquivo(s) do D: não puderam ser lidos na compactação" if m["errors"] else ""))
        st.save()
    if problems:
        log(f"Verificação falhou: {problems} problema(s) nos pacotes. NÃO formate o D:. Refaça a compactação.")
        return False
    if read_errors:
        log(f"{read_errors} arquivo(s) não puderam ser lidos na compactação; tentando ler de novo…")
        failed = retry_unreadable(st, arcs)
        if not failed:
            log("Todos os arquivos que tinham falhado foram recuperados.")
            return True
        print(f"\n⚠ Os pacotes estão íntegros, mas {len(failed)} arquivo(s) do D: continuam ilegíveis (NTFS corrompido):")
        for p in failed:
            print(f"   - {p}")
        print("  Dica: antes de aceitar, tente copiar esses arquivos manualmente (Explorer) para outro disco.")
        if not confirm_word("ACEITO", "Esses arquivos serão perdidos (ou ficarão incompletos) após a formatação."):
            st.set_phase("verificar", "erro", f"{len(failed)} arquivo(s) ilegíveis — aguardando aceite")
            return None
        st.data["unreadable_accepted"] = failed
        st.set_phase("verificar", "aceita", f"Pacotes íntegros; {len(failed)} arquivo(s) ilegíveis aceitos como perda")
        return None
    log("Todos os pacotes foram verificados com sucesso.")
    return True


# ------------------------------------------------------------------ 5. formatar
def phase_formatar(st, sim):
    rc, out, err = powershell(
        f"$p = Get-Partition -DriveLetter {TARGET}; $v = Get-Volume -DriveLetter {TARGET}; "
        f"$pf = @(Get-CimInstance Win32_PageFileUsage | Where-Object {{ $_.Name -like '{TARGET}:*' }}).Count; "
        "\"$($p.IsBoot)`t$($p.IsSystem)`t$($v.FileSystemLabel)`t$($v.Size)`t$($v.HealthStatus)`t$pf\"")
    if rc != 0:
        log(f"Não consegui ler o volume {TARGET}: {err}")
        return False
    is_boot, is_system, label, size, health, pagefiles = out.split("\t")
    if is_boot == "True" or is_system == "True":
        log(f"{TARGET}: é partição de sistema/boot — formatação recusada.")
        return False
    if pagefiles != "0":
        log(f"O Windows está usando um arquivo de paginação no {TARGET}:. Remova-o (Sistema › Avançado › Desempenho › Memória virtual) e reinicie.")
        return False
    plan = st.data["plan"]
    print(f"\nVolume {TARGET}: '{label}' · {fmt(int(size))} · saúde: {health}")
    print(f"Será mantido (já nos pacotes verificados): {fmt(plan['keep_total'])}")
    print(f"Será PERDIDO: {fmt(plan['lost_total'])}")
    for x in plan["lost"][:10]:
        print(f"   x {fmt(x['size']):>10}  {x['path']}")
    if not ensure_no_processes_on(TARGET, sim, "o volume precisa estar livre para formatar"):
        return False
    if sim:
        print(f"(simulação: executaria Format-Volume -DriveLetter {TARGET} -FileSystem NTFS; plano B: diskpart)")
        return True

    # Última chance para os arquivos que falharam na compactação (o D: ainda está intacto)
    if not st.data.get("retried_before_format"):
        arcs = [(k, st.data["archives"][k["path"]]) for k in plan["keep"]]
        pending = 0
        for _, a in arcs:
            with open(a["archive"] + ".manifest.json", encoding="utf-8") as f:
                pending += len(json.load(f)["errors"])
        if pending and not any(a.get("recovery") for _, a in arcs):
            log(f"Antes de formatar: tentando ler de novo os {pending} arquivo(s) que falharam na compactação…")
            failed = retry_unreadable(st, arcs)
            log(f"Recuperados: {pending - len(failed)} · continuam ilegíveis: {len(failed)}")
            st.data["unreadable_accepted"] = failed
        st.data["retried_before_format"] = True
        st.save()

    if not confirm_word(f"FORMATAR {TARGET}", f"TUDO no {TARGET}: será apagado. Os pacotes ficam em {BACKUP_DIR}."):
        return False
    log(f"Formatando {TARGET}: (NTFS, rótulo '{FORMAT_LABEL}')…")
    rc, out, err = powershell(f"Format-Volume -DriveLetter {TARGET} -FileSystem NTFS -NewFileSystemLabel '{FORMAT_LABEL}' "
                              "-Force -Confirm:$false | Out-Null; 'ok'")
    if rc != 0:
        log(f"  Format-Volume falhou: {err or out}")
        log("  Tentando pelo diskpart (com desmontagem forçada)…")
        script = os.path.join(DATA, "diskpart-format.txt")
        with open(script, "w", encoding="ascii") as f:
            f.write(f"select volume {TARGET}\nformat fs=ntfs label=\"{FORMAT_LABEL}\" quick override\nexit\n")
        diskpart = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Sysnative", "diskpart.exe")
        if not os.path.exists(diskpart):
            diskpart = "diskpart"
        r = subprocess.run([diskpart, "/s", script], capture_output=True)
        dp_out = r.stdout.decode("cp850", "replace").strip()
        log("  diskpart: " + " | ".join(line.strip() for line in dp_out.splitlines() if line.strip())[-600:])
    # confere o resultado de verdade, independente do que a ferramenta disse
    time.sleep(2)
    rc, out, err = powershell(f"$v = Get-Volume -DriveLetter {TARGET}; \"$($v.FileSystem)`t$($v.FileSystemLabel)`t"
                              f"$($v.HealthStatus)`t$($v.Size - $v.SizeRemaining)\"")
    if rc != 0:
        log(f"✗ Não consegui ler o volume depois de formatar: {err}")
        return False
    fs, new_label, health, used = out.split("\t")
    old_left = os.path.exists(lp(TARGET_ROOT + "AssetForge")) or os.path.exists(lp(TARGET_ROOT + "Imagens"))
    if old_left or new_label != FORMAT_LABEL:
        log(f"✗ O {TARGET}: NÃO foi formatado (rótulo '{new_label}', pastas antigas ainda presentes: {old_left}). "
            "Feche programas/janelas do Explorer abertos no D: e tente de novo, ou reinicie o PC antes.")
        return False
    rc, scan, err = powershell(f"(Repair-Volume -DriveLetter {TARGET} -Scan).ToString()")
    log(f"Formatado: {fs}, rótulo '{new_label}', saúde {health}, em uso {fmt(int(used or 0))} · verificação: {scan or err}")
    return True


# ------------------------------------------------------------------ 6. saúde do SSD
HEALTH_PATH = os.path.join(DATA, "saude-ssd.json")
# eventos do log de Sistema que indicam problema de disco/sistema de arquivos
DISK_EVENTS = {7: "setor defeituoso", 51: "erro de paginação (E/S)", 153: "E/S repetida", 129: "reset do controlador",
               11: "erro do controlador", 52: "falha prevista (SMART)", 157: "disco removido sem aviso",
               55: "corrupção do sistema de arquivos", 98: "volume precisa de verificação", 137: "erro de log NTFS"}


def disk_report(drive):
    """SMART, estado do disco/volume e eventos recentes do disco que contém a unidade."""
    ps = (
        f"$p = Get-Partition -DriveLetter {drive}; $n = $p.DiskNumber; "
        "$pd = Get-PhysicalDisk | Where-Object DeviceId -eq \"$n\"; $dk = Get-Disk -Number $n; "
        f"$v = Get-Volume -DriveLetter {drive}; "
        "$r = $null; $rerr = $null; try { $r = $pd | Get-StorageReliabilityCounter -ErrorAction Stop } catch { $rerr = $_.Exception.Message }; "
        "$ev = @(); try { $ev = @(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='disk','Ntfs','stornvme','storahci','volmgr','partmgr'; "
        "Id=7,11,51,52,55,98,129,137,153,157; StartTime=(Get-Date).AddDays(-30)} -ErrorAction Stop | "
        f"Where-Object {{ $_.Message -match \"Harddisk$n\\\\|Disco $n |Disk $n |volume {drive}:\" }} | "
        "Select-Object @{n='id';e={$_.Id}}, @{n='source';e={$_.ProviderName}}, @{n='time';e={$_.TimeCreated.ToString('s')}}) } catch {}; "
        "[pscustomobject]@{ disk_number=$n; name=$pd.FriendlyName; media=\"$($pd.MediaType)\"; bus=\"$($pd.BusType)\"; "
        "firmware=$pd.FirmwareVersion; size=$pd.Size; health=\"$($pd.HealthStatus)\"; operational=\"$($pd.OperationalStatus)\"; "
        "disk_health=\"$($dk.HealthStatus)\"; volume_health=\"$($v.HealthStatus)\"; volume_status=\"$($v.OperationalStatus)\"; "
        "filesystem=$v.FileSystem; free=$v.SizeRemaining; reliability_error=$rerr; "
        "wear=$r.Wear; temperature=$r.Temperature; temperature_max=$r.TemperatureMax; power_on_hours=$r.PowerOnHours; "
        "read_errors_total=$r.ReadErrorsTotal; read_errors_uncorrected=$r.ReadErrorsUncorrected; "
        "write_errors_total=$r.WriteErrorsTotal; write_errors_uncorrected=$r.WriteErrorsUncorrected; "
        "start_stop_cycles=$r.StartStopCycleCount; events=$ev } | ConvertTo-Json -Depth 4 -Compress"
    )
    rc, out, err = powershell(ps)
    if rc != 0:
        raise RuntimeError(err or out)
    rep = json.loads(out)
    ev = rep.get("events") or []
    rep["events"] = [ev] if isinstance(ev, dict) else ev  # ConvertTo-Json devolve objeto quando há 1 só
    return rep


def _aligned_read_hash(path, chunk):
    """Lê o arquivo sem o cache do Windows (FILE_FLAG_NO_BUFFERING) e devolve (crc32, bytes)."""
    import zlib
    k32 = ctypes.windll.kernel32
    k32.CreateFileW.restype = ctypes.c_void_p
    k32.VirtualAlloc.restype = ctypes.c_void_p
    GENERIC_READ, OPEN_EXISTING, NO_BUFFERING, SEQUENTIAL = 0x80000000, 3, 0x20000000, 0x08000000
    h = k32.CreateFileW(lp(path), GENERIC_READ, 1, None, OPEN_EXISTING, NO_BUFFERING | SEQUENTIAL, None)
    if h in (None, ctypes.c_void_p(-1).value):
        raise OSError(ctypes.GetLastError(), "CreateFile falhou")
    buf = k32.VirtualAlloc(None, chunk, 0x3000, 0x04)  # memória alinhada à página, exigida pelo NO_BUFFERING
    got = ctypes.c_ulong(0)
    crc = 0
    total = 0
    try:
        while True:
            if not k32.ReadFile(ctypes.c_void_p(h), ctypes.c_void_p(buf), chunk, ctypes.byref(got), None):
                raise OSError(ctypes.GetLastError(), f"ReadFile falhou após {total} bytes")
            if got.value == 0:
                break
            crc = zlib.crc32(ctypes.string_at(buf, got.value), crc)
            total += got.value
    finally:
        k32.CloseHandle(ctypes.c_void_p(h))
        k32.VirtualFree(ctypes.c_void_p(buf), 0, 0x8000)
    return crc, total


def write_read_test(drive, size_gb, st=None):
    """Grava arquivos de 1 GB com dados aleatórios e relê sem cache, comparando o CRC32.

    Os dados vêm de um conjunto de blocos aleatórios gerado uma vez, com o número da posição gravado
    no início de cada bloco: rápido (mede o disco, não a CPU) e ainda detecta blocos trocados de lugar.
    """
    import zlib
    folder = f"{drive}:\\_teste_saude_ssd"
    os.makedirs(folder, exist_ok=True)
    per_file = 1024 ** 3
    pool = [os.urandom(CHUNK) for _ in range(16)]
    files, errors = [], []
    t0 = time.time()
    try:
        n = 0
        for i in range(size_gb):
            path = os.path.join(folder, f"teste_{i:03d}.bin")
            crc = 0
            with open(lp(path), "wb", buffering=0) as f:
                written = 0
                while written < per_file:
                    block = n.to_bytes(8, "little") + pool[n % len(pool)][8:]
                    n += 1
                    f.write(block)
                    crc = zlib.crc32(block, crc)
                    written += len(block)
                    if st:
                        st.tick(add=len(block), current=f"gravando {path}")
                f.flush()
                os.fsync(f.fileno())
            files.append((path, crc))
        write_s = time.time() - t0
        t1 = time.time()
        for path, expected in files:
            if st:
                st.tick(current=f"relendo sem cache {path}")
            try:
                got, n = _aligned_read_hash(path, CHUNK)
                if got != expected or n != per_file:
                    errors.append(f"{path}: dados lidos diferentes dos gravados")
            except OSError as e:
                errors.append(f"{path}: {e}")
            if st:
                st.tick(add=per_file, files=1)
        read_s = time.time() - t1
    finally:
        shutil.rmtree(lp(folder), ignore_errors=True)
    total = size_gb * per_file
    return {"size": total, "write_mbps": total / 1048576 / max(write_s, 0.001),
            "read_mbps": total / 1048576 / max(read_s, 0.001), "errors": errors}


def health_verdict(rep, test):
    issues, warnings = [], []
    if rep.get("health") not in ("Healthy", None):
        issues.append(f"o Windows informa o disco como '{rep.get('health')}'")
    for k, label in (("read_errors_uncorrected", "erros de leitura não corrigidos"),
                     ("write_errors_uncorrected", "erros de escrita não corrigidos")):
        if rep.get(k):
            issues.append(f"{rep[k]} {label} (SMART)")
    wear = rep.get("wear")
    if wear is not None:
        if wear >= 90:
            issues.append(f"desgaste em {wear}% — perto do fim da vida útil")
        elif wear >= 70:
            warnings.append(f"desgaste em {wear}%")
    temp = rep.get("temperature")
    if temp and temp >= 70:
        warnings.append(f"temperatura alta ({temp} °C)")
    hard = [e for e in rep.get("events") or [] if e["id"] in (7, 11, 51, 52, 129)]
    if hard:
        warnings.append(f"{len(hard)} evento(s) de erro de disco nos últimos 30 dias")
    if rep.get("volume_health") not in ("Healthy", None):
        warnings.append(f"volume em estado '{rep.get('volume_health')}'")
    if test:
        if test["errors"]:
            issues.append(f"teste de escrita/leitura falhou em {len(test['errors'])} arquivo(s)")
        if test["read_mbps"] < 150 or test["write_mbps"] < 80:
            warnings.append(f"velocidade baixa para SSD SATA (leitura {test['read_mbps']:.0f} MB/s, escrita {test['write_mbps']:.0f} MB/s)")
    verdict = "ruim" if issues else "atencao" if warnings else "bom"
    return verdict, issues, warnings


def phase_saude(st, sim):
    print(f"\nColetando dados do SSD do {TARGET}: (SMART, estado, log de eventos)…")
    rep = disk_report(TARGET)
    ev_counts = {}
    for e in rep.get("events") or []:
        ev_counts[e["id"]] = ev_counts.get(e["id"], 0) + 1
    print(f"  {rep['name']} · {rep['bus']} {rep['media']} · firmware {rep['firmware']} · {fmt(rep['size'])}")
    print(f"  Estado: disco {rep['health']}/{rep['operational']} · volume {rep['volume_health']} ({rep['filesystem']})")
    if rep.get("reliability_error"):
        print(f"  SMART indisponível: {rep['reliability_error']}")
    else:
        print(f"  SMART: desgaste {rep.get('wear')}% · temperatura {rep.get('temperature')} °C (máx {rep.get('temperature_max')}) · "
              f"{rep.get('power_on_hours')} h ligado")
        print(f"         erros de leitura {rep.get('read_errors_total')} (não corrigidos {rep.get('read_errors_uncorrected')}) · "
              f"escrita {rep.get('write_errors_total')} (não corrigidos {rep.get('write_errors_uncorrected')})")
    print("  Eventos (30 dias): " + (", ".join(f"{n}× {DISK_EVENTS.get(i, i)}" for i, n in ev_counts.items()) or "nenhum"))
    rc, scan, err = powershell(f"(Repair-Volume -DriveLetter {TARGET} -Scan).ToString()")
    rep["volume_scan"] = scan or (err.splitlines()[0] if err else "")
    print(f"  Verificação do volume: {rep['volume_scan']}")

    test = None
    free = rep.get("free") or free_space(TARGET)
    if sim:
        print("(simulação: o teste de escrita/leitura não é executado)")
    else:
        max_gb = max(0, int((free - 20 * GB) // GB))
        default = min(32, max_gb)
        print(f"\nTeste de escrita/leitura: grava dados aleatórios em {TARGET}:\\_teste_saude_ssd, relê sem cache, compara e apaga.")
        print("  Com o D: vazio, este é o melhor momento. Cada GB leva poucos segundos num SSD saudável.")
        ans = ask(f"  Quantos GB testar? (0 pula, Enter = {default}, máx {max_gb}): ")
        size_gb = default if not ans else int(ans) if ans.isdigit() else 0
        size_gb = min(size_gb, max_gb)
        if size_gb > 0:
            st.start_progress("saude", 2 * size_gb * GB)
            log(f"Teste de escrita/leitura de {size_gb} GB no {TARGET}:…")
            test = write_read_test(TARGET, size_gb, st)
            log(f"  escrita {test['write_mbps']:.0f} MB/s · leitura {test['read_mbps']:.0f} MB/s · "
                + (f"{len(test['errors'])} ERRO(S): {test['errors'][0]}" if test["errors"] else "dados íntegros"))

    verdict, issues, warnings = health_verdict(rep, test)
    result = {"checked_at": time.time(), "report": rep, "events_by_id": ev_counts, "test": test,
              "verdict": verdict, "issues": issues, "warnings": warnings}
    if not sim:
        with open(HEALTH_PATH, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        st.data["health"] = result
    label = {"bom": "SAUDÁVEL", "atencao": "ATENÇÃO", "ruim": "PROBLEMA"}[verdict]
    log(f"Saúde do SSD: {label}" + "".join(f"\n   ✗ {i}" for i in issues) + "".join(f"\n   ⚠ {w}" for w in warnings))
    if verdict == "ruim":
        print("\n⛔ Não recomendo restaurar os dados neste SSD. Os pacotes continuam seguros no C:.")
        return False
    return True


# ------------------------------------------------------------------ 7. restaurar
def restore_archive(zpath, root, st=None, manifest=None):
    errors = []
    exact = {e[0]: e[2] for e in (manifest or {}).get("entries", []) if len(e) > 2}  # zip arredonda/limita datas
    with zipfile.ZipFile(lp(zpath)) as zf:
        dirs = []
        for i in zf.infolist():
            name = i.filename
            parts = name.rstrip("/").split("/")
            if not name or ".." in parts or ":" in name or name.startswith("/"):
                errors.append(f"{name}: nome inseguro, ignorado")
                continue
            target = os.path.join(root, *parts)
            mtime = exact.get(name) or time.mktime(i.date_time + (0, 0, -1))
            if i.is_dir():
                os.makedirs(lp(target), exist_ok=True)
                dirs.append((target, mtime))
                continue
            try:
                os.makedirs(lp(os.path.dirname(target)), exist_ok=True)
                with zf.open(i) as src, open(lp(target), "wb") as dst:
                    while True:
                        buf = src.read(CHUNK)
                        if not buf:
                            break
                        dst.write(buf)
                        if st:
                            st.tick(add=len(buf), current=target)
                os.utime(lp(target), (mtime, mtime))
            except (OSError, zipfile.BadZipFile) as e:
                errors.append(f"{target}: {e}")
                if st:
                    st.tick(errors=1)
            if st:
                st.tick(files=1)
        for target, mtime in reversed(dirs):  # datas das pastas por último (criar arquivos as altera)
            try:
                os.utime(lp(target), (mtime, mtime))
            except OSError:
                pass
    return errors


def check_restored(manifest, root, skip=()):
    errors = []
    for e in manifest["entries"]:
        a, size = e[0], e[1]
        if a in skip:  # substituído pela versão completa do pacote de recuperados
            continue
        p = os.path.join(root, *a.split("/"))
        try:
            if os.path.getsize(lp(p)) != size:
                errors.append(f"{p}: tamanho diferente")
        except OSError:
            errors.append(f"{p}: não encontrado")
    return errors


def phase_restaurar(st, sim):
    plan = st.data["plan"]
    if sim:
        print(f"Extrairia {len(plan['keep'])} pacotes ({fmt(plan['keep_total'])}) em {TARGET_ROOT} e conferiria cada arquivo.")
        return True
    arcs = [(k, st.data["archives"][k["path"]]) for k in plan["keep"]]
    todo = [(k, a) for k, a in arcs if not a.get("restored")]
    total = sum(a["bytes"] for _, a in todo)
    d_free = free_space(TARGET)
    print(f"\nRestaurar {len(todo)} pacote(s) · {fmt(total)} → {TARGET_ROOT} (livre: {fmt(d_free)})")
    if total > d_free:
        log("Não há espaço no D: para restaurar.")
        return False
    if sim:
        return True
    if ask("Iniciar a restauração? (s/N) ").lower() != "s":
        return False
    st.start_progress("restaurar", total)
    problems = 0
    for k, a in todo:
        log(f"Restaurando {os.path.basename(a['archive'])}…")
        with open(a["archive"] + ".manifest.json", encoding="utf-8") as f:
            m = json.load(f)
        errs = restore_archive(a["archive"], TARGET_ROOT, st, m)
        recovered = set()
        rec = a.get("recovery")
        if rec and os.path.exists(lp(rec["archive"])):
            with open(rec["archive"] + ".manifest.json", encoding="utf-8") as f:
                rm = json.load(f)
            log(f"  aplicando {rec['recovered']} arquivo(s) recuperados por cima das versões incompletas…")
            errs += restore_archive(rec["archive"], TARGET_ROOT, st, rm)
            errs += check_restored(rm, TARGET_ROOT)
            recovered = {e[0] for e in rm["entries"]}
        errs += check_restored(m, TARGET_ROOT, skip=recovered)
        a["restored"] = not errs
        a["restore_errors"] = errs[:200]
        st.save()
        if errs:
            problems += len(errs)
            log(f"  ✗ {len(errs)} problema(s), ex.: {errs[0]}")
        else:
            log(f"  ok: {m['files']} arquivos conferidos")
    if problems:
        log(f"Restauração com {problems} problema(s). Os pacotes continuam em {BACKUP_DIR}; não os apague.")
        return False
    log("Tudo restaurado e conferido. Os atalhos (junctions) para o D: voltam a funcionar.")
    return True


# ------------------------------------------------------------------ 7. finalizar
def phase_finalizar(st, sim):
    size = sum(os.path.getsize(os.path.join(BACKUP_DIR, f)) for f in os.listdir(BACKUP_DIR)) if os.path.isdir(BACKUP_DIR) else 0
    print(f"\nPacotes em {BACKUP_DIR}: {fmt(size)}")
    if sim:
        return True
    if not confirm_word("APAGAR PACOTES", "Os pacotes são a única cópia extra do que foi restaurado no D:."):
        log("Pacotes mantidos no C:.")
        return False
    errors = []
    shutil.rmtree(lp(BACKUP_DIR), onexc=_rm_error(errors))
    log(f"Pacotes removidos · C: livre agora {fmt(free_space('C'))}" + (f" · {len(errors)} erro(s)" if errors else ""))
    return not errors


RUNNERS = {"preparar": phase_preparar, "limpar_c": phase_limpar_c, "compactar": phase_compactar,
           "verificar": phase_verificar, "formatar": phase_formatar, "saude": phase_saude, "restaurar": phase_restaurar,
           "finalizar": phase_finalizar}
DONE = ("concluida", "aceita")


def can_run(st, idx):
    pid = PHASES[idx][0]
    if pid == "saude":  # só lê dados e grava numa pasta própria; pode rodar a qualquer momento
        if st.phase("formatar")["status"] not in DONE:
            return True, "o D: ainda não foi formatado: o teste de escrita usa o espaço livre atual"
        return True, ""
    if pid == "restaurar" and st.phase("saude")["status"] not in DONE and st.phase("formatar")["status"] in DONE:
        return True, "a saúde do SSD ainda não foi verificada (etapa 6) — recomendo rodar antes de restaurar"
    if pid != "preparar" and not st.data.get("plan"):
        return False, "rode 'preparar' primeiro"
    if idx == 0:
        later = [p for p, _ in PHASES[2:] if st.phase(p)["status"] in DONE + ("executando", "interrompida")]
        if later:
            return False, "o plano já está em execução (compactação iniciada); não é possível congelar outro"
        return True, ""
    prev = PHASES[idx - 1][0]
    if pid == "compactar" and st.phase("limpar_c")["status"] not in DONE:
        return True, "limpar_c ainda não rodou (só continue se houver espaço)"
    if st.phase(prev)["status"] not in DONE and pid != "compactar":
        return False, f"conclua '{prev}' antes"
    if pid in ("restaurar", "finalizar") and st.phase("formatar")["status"] not in DONE:
        return False, "o D: ainda não foi formatado"
    return True, ""


def run_phase(st, idx, sim):
    pid, title = PHASES[idx]
    ok, why = can_run(st, idx) if not sim else (bool(st.data.get("plan")) or idx == 0, "rode 'preparar' primeiro")
    if sim and ok:
        why = ""
    if not ok:
        print(f"\n✗ Não dá para rodar '{pid}': {why}.")
        return
    if why:
        print(f"\n⚠ {why}")
    print(f"\n━━━ {idx + 1}. {title} {'(SIMULAÇÃO)' if sim else ''} ━━━")
    if not sim:
        st.set_phase(pid, "executando")
        log(f"Início: {title}")
    try:
        result = RUNNERS[pid](st, sim)
    except Exception as e:  # noqa: BLE001 — registra e devolve o controle ao menu
        traceback.print_exc()
        result = False
        if not sim:
            log(f"✗ Erro inesperado em {pid}: {e}")
    if sim:
        return
    st.data["progress"] = None
    if result is True:
        st.set_phase(pid, "concluida")
        log(f"Concluída: {title}")
    elif result is False:
        if st.phase(pid)["status"] == "executando":
            st.set_phase(pid, "pendente" if pid in ("preparar", "finalizar") else "erro")
    st.save()


def menu(sim):
    st = State(readonly=sim)
    if not sim:
        st.mark_interrupted()
    while True:
        print("\n" + "═" * 64)
        print(f" Disk Cleaner — executor do plano {'(SIMULAÇÃO — nada será alterado)' if sim else ''}")
        print("═" * 64)
        icons = {"pendente": "·", "executando": "…", "concluida": "✓", "aceita": "✓", "erro": "✗", "interrompida": "!"}
        for i, (pid, title) in enumerate(PHASES):
            ph = st.phase(pid)
            print(f" {i + 1}. [{icons.get(ph['status'], '?')}] {title:<48} {ph['status']}")
        nxt = next((i for i, (pid, _) in enumerate(PHASES) if st.phase(pid)["status"] not in DONE), None)
        default = f" (Enter = {nxt + 1})" if nxt is not None else ""
        choice = ask(f"\nEtapa a executar{default}, ou S para sair: ").lower()
        if choice == "s":
            break
        if not choice and nxt is not None:
            idx = nxt
        elif choice.isdigit() and 1 <= int(choice) <= len(PHASES):
            idx = int(choice) - 1
        else:
            continue
        run_phase(st, idx, sim)


def main():
    ap = argparse.ArgumentParser(description="Executor do plano do Disk Cleaner")
    ap.add_argument("--simular", action="store_true", help="mostra o que seria feito, sem alterar nada")
    args = ap.parse_args()
    global SIMULATING
    SIMULATING = args.simular
    os.makedirs(DATA, exist_ok=True)
    if not args.simular and not is_admin():
        print("Pedindo permissão de administrador (UAC)…")
        if relaunch_as_admin(sys.argv[1:]):
            return
        print("Sem permissão de administrador. Use --simular para só visualizar.")
        return
    try:
        menu(args.simular)
    except KeyboardInterrupt:
        print("\nInterrompido. Rode de novo para retomar.")
    finally:
        ask("\nPressione Enter para fechar.")


if __name__ == "__main__":
    main()
