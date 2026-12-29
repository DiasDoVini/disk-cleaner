"""Server-side translations (English is the default, Brazilian Portuguese is optional).

The language is chosen per request (``X-Lang`` header sent by the web UI) and falls back to the
``DISK_CLEANER_LANG`` environment variable, then to English.
"""
import os
import threading

DEFAULT_LANG = "en"
LANGS = ("en", "pt-BR")
_local = threading.local()


def normalize(lang):
    if not lang:
        return None
    low = str(lang).lower()
    if low.startswith("pt"):
        return "pt-BR"
    if low.startswith("en"):
        return "en"
    return None


def default_lang():
    return normalize(os.environ.get("DISK_CLEANER_LANG")) or DEFAULT_LANG


def set_lang(lang):
    _local.lang = normalize(lang) or default_lang()


def get_lang():
    return getattr(_local, "lang", None) or default_lang()


STRINGS = {
    "en": {
        # file categories
        "cat.video": "Video", "cat.audio": "Audio", "cat.imagem": "Image", "cat.documento": "Document",
        "cat.compactado": "Archive", "cat.instalador": "Installer/Executable", "cat.codigo": "Code/Config",
        "cat.modelo3d": "3D model", "cat.modelo_ia": "AI model", "cat.jogo": "Game file",
        "cat.sistema": "System/Library", "cat.temporario": "Temporary", "cat.log": "Log", "cat.outros": "Other",
        # regenerable folders
        "regen.node_modules": "npm dependencies — `npm install` recreates them",
        "regen.venv": "Python virtual environment — can be recreated",
        "regen.pycache": "Python bytecode — recreated automatically",
        "regen.pytest": "pytest cache", "regen.mypy": "mypy cache", "regen.ruff": "ruff cache",
        "regen.next": "Next.js build — recreated on build", "regen.nuxt": "Nuxt build — recreated on build",
        "regen.turbo": "Turborepo cache", "regen.parcel": "Parcel cache",
        "regen.cargo": "Rust/Cargo build — recreated on build",
        "regen.dotnet_bin": ".NET build output", "regen.dotnet_obj": ".NET intermediate files",
        "regen.unity_library": "Unity cache — reimported when the project is opened",
        "regen.unity_temp": "Unity temporary files", "regen.unity_logs": "Unity logs",
        "regen.godot": "Godot cache — reimported on open", "regen.gradle": "Gradle cache",
        "regen.pio": "PlatformIO build/toolchains",
        "regen.dist": "Front-end build (make sure it is not the only published copy)",
        # item notes
        "note.trash": "Recycle Bin — empty it from the Windows Recycle Bin",
        "note.temp_dir": "System temporary folder",
        "note.temp_file": "Temporary/backup/dump file",
        "note.cache_app": "Application cache — recreated automatically",
        "note.cache_pkg": "Package/tool cache — downloaded again when needed",
        "note.downloads": "Downloaded installer/archive — usually already used",
        "note.windows_old": "Previous Windows installation. Remove it with Disk Cleanup (\"Previous Windows installation(s)\").",
        "note.chkdsk_found": "Fragments recovered by chkdsk (nameless .chk files)",
        "note.msdownld": "Leftovers of an installer download",
        "note.dumpstack": "Memory dump log",
        "note.log": "Large log file",
        "note.game": "Steam game — can be reinstalled (mods and saves may be inside the folder!)",
        "note.duplicate": "Same name and size as {newest} ({copies} copies)",
        "note.big_old": "Large file not modified for over 1 year",
        "note.d_keep": "Personal/project folder on D: — will be ERASED when formatting unless marked as keep",
        # suggestion rules
        "rule.d_keep.title": "D: — folders you probably want to keep",
        "rule.d_keep.desc": "Top-level folders on D: with personal or project content. Anything not marked Keep "
                            "will be lost when formatting.",
        "rule.regenerable.title": "Regenerable dependencies and builds",
        "rule.regenerable.desc": "node_modules, .venv, bin/obj, Unity Library, Rust target… recreated by the tools.",
        "rule.caches.title": "Application and tool caches",
        "rule.caches.desc": "Browser/Electron caches, pip, NuGet, Unity, GPU shaders.",
        "rule.temp.title": "Temporary files",
        "rule.temp.desc": "Temp folders and .tmp/.bak/.dmp files.",
        "rule.trash.title": "Recycle Bin",
        "rule.trash.desc": "Recycle Bin contents on each drive.",
        "rule.chkdsk.title": "chkdsk and installer leftovers",
        "rule.chkdsk.desc": "found.000 (.chk fragments), msdownld.tmp, DumpStack.log.",
        "rule.windows_old.title": "Previous Windows installation",
        "rule.windows_old.desc": "C:\\Windows.old — Windows deletes it by itself after ~10 days.",
        "rule.downloads.title": "Installers and archives in Downloads",
        "rule.downloads.desc": "Downloaded .exe/.msi/.zip/.iso files (≥ 5 MB).",
        "rule.games.title": "Steam games (reinstallable)",
        "rule.games.desc": "They can be downloaded again — check mods and saves first.",
        "rule.duplicates.title": "Duplicate files (≥ 20 MB)",
        "rule.duplicates.desc": "Same name and size in different places; the newest copy is not listed.",
        "rule.big_old.title": "Large, old files (≥ 1 GB, > 1 year)",
        "rule.big_old.desc": "Candidates for review.",
        "rule.logs.title": "Large logs (≥ 5 MB)",
        "rule.logs.desc": ".log files.",
        # errors / messages
        "err.not_found": "not found (run a scan first)",
        "err.unknown_rule": "unknown rule",
        "err.invalid_mark": "invalid mark",
        "err.scan_running": "a scan is already running",
        "err.path_missing": "path does not exist",
        "err.invalid_json": "invalid JSON: {detail}",
        "err.db_outside": "db() called outside using_db()",
        "warn.src_missing": "source not found in the scan (rescan or fix the path)",
        "warn.dst_inside": "destination is inside the source itself",
        "warn.same_dest": "same destination as {other} (the folders will be merged)",
        "script.header_real": "Generated by Disk Cleaner. REAL RUN (moves and deletes the source).",
        "script.header_dry": "Generated by Disk Cleaner. DRY RUN: nothing is copied (/L).",
        "script.close_programs": "Close the programs that use these folders before running the real version.",
        "script.fail": "FAILED on {path}",
        "script.done": "Done.",
        "console.listening": "Disk Cleaner at http://127.0.0.1:{port}",
    },
    "pt-BR": {
        "cat.video": "Vídeo", "cat.audio": "Áudio", "cat.imagem": "Imagem", "cat.documento": "Documento",
        "cat.compactado": "Compactado", "cat.instalador": "Instalador/Executável", "cat.codigo": "Código/Config",
        "cat.modelo3d": "Modelo 3D", "cat.modelo_ia": "Modelo de IA", "cat.jogo": "Arquivo de jogo",
        "cat.sistema": "Sistema/Biblioteca", "cat.temporario": "Temporário", "cat.log": "Log", "cat.outros": "Outros",
        "regen.node_modules": "Dependências npm — `npm install` recria",
        "regen.venv": "Ambiente virtual Python — recriável",
        "regen.pycache": "Bytecode Python — recriado automaticamente",
        "regen.pytest": "Cache do pytest", "regen.mypy": "Cache do mypy", "regen.ruff": "Cache do ruff",
        "regen.next": "Build do Next.js — recriado no build", "regen.nuxt": "Build do Nuxt — recriado no build",
        "regen.turbo": "Cache do Turborepo", "regen.parcel": "Cache do Parcel",
        "regen.cargo": "Build do Rust/Cargo — recriado no build",
        "regen.dotnet_bin": "Saída de build .NET", "regen.dotnet_obj": "Arquivos intermediários .NET",
        "regen.unity_library": "Cache do Unity — reimportado ao abrir o projeto",
        "regen.unity_temp": "Temporários do Unity", "regen.unity_logs": "Logs do Unity",
        "regen.godot": "Cache do Godot — reimportado ao abrir", "regen.gradle": "Cache do Gradle",
        "regen.pio": "Build/toolchains do PlatformIO",
        "regen.dist": "Build de front-end (verifique se não é a única cópia publicada)",
        "note.trash": "Lixeira — esvazie pela Lixeira do Windows",
        "note.temp_dir": "Pasta temporária do sistema",
        "note.temp_file": "Arquivo temporário/backup/dump",
        "note.cache_app": "Cache de aplicativo — recriado automaticamente",
        "note.cache_pkg": "Cache de pacotes/ferramentas — baixado de novo quando necessário",
        "note.downloads": "Instalador/arquivo baixado — normalmente já foi usado",
        "note.windows_old": "Instalação anterior do Windows. Remova pela Limpeza de Disco (\"Instalações anteriores do Windows\").",
        "note.chkdsk_found": "Fragmentos recuperados pelo chkdsk (arquivos .chk sem nome)",
        "note.msdownld": "Restos de download de instalador",
        "note.dumpstack": "Log de despejo de memória",
        "note.log": "Arquivo de log grande",
        "note.game": "Jogo da Steam — pode ser reinstalado (mods e saves podem ficar dentro da pasta!)",
        "note.duplicate": "Mesmo nome e tamanho que {newest} ({copies} cópias)",
        "note.big_old": "Arquivo grande sem alteração há mais de 1 ano",
        "note.d_keep": "Pasta pessoal/de projeto no D: — será APAGADA na formatação se não for marcada como manter",
        "rule.d_keep.title": "D: — pastas que provavelmente você quer manter",
        "rule.d_keep.desc": "Pastas de primeiro nível do D: com conteúdo pessoal ou de projetos. Tudo que não for "
                            "marcado como Manter será perdido na formatação.",
        "rule.regenerable.title": "Dependências e builds regeneráveis",
        "rule.regenerable.desc": "node_modules, .venv, bin/obj, Library do Unity, target do Rust… recriados pelas ferramentas.",
        "rule.caches.title": "Caches de aplicativos e ferramentas",
        "rule.caches.desc": "Caches de navegador/Electron, pip, NuGet, Unity, shaders da GPU.",
        "rule.temp.title": "Arquivos temporários",
        "rule.temp.desc": "Pastas Temp e arquivos .tmp/.bak/.dmp.",
        "rule.trash.title": "Lixeira",
        "rule.trash.desc": "Conteúdo da Lixeira em cada unidade.",
        "rule.chkdsk.title": "Restos do chkdsk e de instaladores",
        "rule.chkdsk.desc": "found.000 (fragmentos .chk), msdownld.tmp, DumpStack.log.",
        "rule.windows_old.title": "Instalação anterior do Windows",
        "rule.windows_old.desc": "C:\\Windows.old — o Windows apaga sozinho em ~10 dias.",
        "rule.downloads.title": "Instaladores e compactados em Downloads",
        "rule.downloads.desc": "Arquivos .exe/.msi/.zip/.iso baixados (≥ 5 MB).",
        "rule.games.title": "Jogos da Steam (reinstaláveis)",
        "rule.games.desc": "Podem ser baixados de novo — confira mods e saves antes.",
        "rule.duplicates.title": "Arquivos duplicados (≥ 20 MB)",
        "rule.duplicates.desc": "Mesmo nome e tamanho em lugares diferentes; a cópia mais recente não aparece na lista.",
        "rule.big_old.title": "Arquivos grandes e antigos (≥ 1 GB, > 1 ano)",
        "rule.big_old.desc": "Candidatos para revisar.",
        "rule.logs.title": "Logs grandes (≥ 5 MB)",
        "rule.logs.desc": "Arquivos .log.",
        "err.not_found": "não encontrado (faça a varredura primeiro)",
        "err.unknown_rule": "regra desconhecida",
        "err.invalid_mark": "marca inválida",
        "err.scan_running": "já existe uma varredura em andamento",
        "err.path_missing": "caminho não existe",
        "err.invalid_json": "JSON inválido: {detail}",
        "err.db_outside": "db() fora de using_db()",
        "warn.src_missing": "origem não encontrada na varredura (re-varra ou corrija o caminho)",
        "warn.dst_inside": "destino está dentro da própria origem",
        "warn.same_dest": "mesmo destino de {other} (as pastas serão mescladas)",
        "script.header_real": "Gerado pelo Disk Cleaner. EXECUÇÃO REAL (move e apaga a origem).",
        "script.header_dry": "Gerado pelo Disk Cleaner. ENSAIO: nada é copiado (/L).",
        "script.close_programs": "Feche os programas que usam essas pastas antes de executar a versão real.",
        "script.fail": "FALHA em {path}",
        "script.done": "Concluido.",
        "console.listening": "Disk Cleaner em http://127.0.0.1:{port}",
    },
}


def t(key, lang=None, **kw):
    lang = normalize(lang) or get_lang()
    s = STRINGS.get(lang, {}).get(key)
    if s is None:
        s = STRINGS[DEFAULT_LANG].get(key, key)
    return s.format(**kw) if kw else s


def has(key):
    return key in STRINGS[DEFAULT_LANG]
