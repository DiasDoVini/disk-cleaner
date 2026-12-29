"use strict";

// UI translations. English is the default; Brazilian Portuguese is selectable in the header.
// Placeholders use {name}. Keys ending in ".html" style are marked with data-i18n-html in index.html.
const I18N = {
  en: {
    "tab.overview": "Overview", "tab.explore": "Explore", "tab.files": "Files", "tab.suggest": "Suggestions",
    "tab.plan": "D: plan", "tab.dist": "Distribution",
    "scan.button": "Scan C: and D:", "scan.started": "Scan started", "scan.finished": "Scan finished",
    "scan.scanning": "Scanning…", "scan.indexing": "Indexing…",
    "scan.indexing_note": "Building the database indexes (may take 1–2 min)…",
    "status.waiting": "waiting", "status.scanning": "scanning", "status.done": "done",
    "ov.by_category": "By category", "ov.largest": "Largest folders", "ov.howto": "How to use",
    "ov.step1": "<b>Scan</b> both drives (button at the top). It takes a few minutes.",
    "ov.step2": "In <b>Suggestions</b>, review what can be deleted and what should be kept.",
    "ov.step3": "In <b>Explore</b>/<b>Files</b>, mark items <span class=\"tag keep\">Keep</span> or <span class=\"tag delete\">Delete</span>. A folder's mark applies to everything inside it (a more specific mark takes priority).",
    "ov.step4": "In the <b>D: plan</b>, check that everything that matters is marked Keep and click <b>Export plan</b>. This app never deletes anything.",
    "ov.first_scan": "Run the first scan.", "ov.calculating": "Calculating (the first time takes a few seconds)…",
    "ov.files_abbr": "{n} files",
    "drive.title": "Drive {d}:", "drive.usage": "{used} used · {free} free",
    "drive.scan": "Scan: {files} files, {dirs} folders, {bytes} · {date}",
    "drive.errors": " · {n} read errors", "drive.not_scanned": "Not scanned yet",
    "prog.line": "{status} · {files} files · {bytes}", "prog.errors": " · {n} errors",
    "mark.keep": "Keep", "mark.delete": "Delete", "mark.removed": "mark removed",
    "mark.inherited": "inherited from the folder above",
    "mark.toast": "{n} item(s): {what}",
    "flag.link": "link", "flag.link_title": "Junction/shortcut — the content is somewhere else",
    "flag.cloud": "cloud", "flag.cloud_title": "Cloud-only (OneDrive) — takes no disk space",
    "flag.err": "read error", "flag.err_title": "This folder could not be read",
    "col.name": "Name", "col.path": "Path", "col.size": "Size", "col.count": "Files", "col.mtime": "Modified",
    "col.mark": "Mark", "col.note": "Reason", "col.ext": "Ext.", "col.category": "Category",
    "tbl.empty": "Nothing here.",
    "bulk.selected": "{n} selected · {size}", "bulk.keep": "✓ Keep", "bulk.delete": "✗ Delete", "bulk.clear": "Clear mark",
    "ex.summary": "{files} files · {items} items in this folder", "ex.showing": " (showing the {n} largest)",
    "ex.see_all": "see all files from here ›",
    "f.drive": "Drive", "f.all": "All", "f.kind": "Type", "f.files": "Files", "f.folders": "Folders", "f.both": "Both",
    "f.search": "Search in path", "f.search_ph": "e.g. Projects .mp4", "f.category": "Category",
    "f.ext": "Extensions", "f.min": "Min. MB", "f.max": "Max. MB", "f.after": "Modified after", "f.before": "before",
    "f.mark": "Mark", "f.nomark": "No mark", "f.under": "Inside", "f.filter": "Filter", "f.clear": "Clear",
    "f.loading": "Loading…", "f.summary": "{n} items · {size} in total",
    "f.prev": "‹ Previous", "f.next": "Next ›", "f.page": "Page {p} of {n}",
    "sg.recalc": "Recalculate", "sg.calculating": "Calculating suggestions (may take a few seconds)…",
    "sg.info": "Computed at {date}. Double-click a row to open it in Explorer.",
    "risk.safe": "Safe", "risk.review": "Review", "risk.protect": "Keep",
    "sg.items": "{n} items", "sg.mark_all": "Mark all items of this rule:", "sg.clear": "Clear",
    "sg.confirm": "Apply \"{action}\" to {n} items?",
    "pl.keep_title": "Will be kept (compressed onto C: and restored later)", "pl.export": "Export plan",
    "pl.lost_title": "Will be LOST when formatting (no Keep mark)",
    "pl.marked": "Marked to keep", "pl.top_items": "{n} top-level item(s)",
    "pl.estimate": "Compressed estimate", "pl.estimate_note": "video/images/models barely shrink",
    "pl.free_c": "Free space on C:", "pl.fits": "✓ Fits (with 20 GB to spare)",
    "pl.nofit": "⚠ Does not fit — unmark something or delete things from C:",
    "pl.lost": "Without a Keep mark (will be lost)", "pl.check_below": "check the list below",
    "pl.missing": "not found in the scan", "pl.compressed": "≈ {size} compressed",
    "pl.excluded": " · {n} subfolder(s) marked Delete ({size}) left out",
    "pl.empty_keep": "Nothing marked as Keep on D: yet.", "pl.empty_lost": "Everything is covered. 🎉",
    "pl.saved": "Plan saved to {file}",
    "ds.title": "Where each folder goes", "ds.dry": "Generate dry run (.cmd)", "ds.real": "Generate real script (.cmd)",
    "ds.help": "Nothing is moved by this app: it only computes the effect on C: and D: and generates a robocopy script for you to review and run. An empty destination removes the row.",
    "ds.add_title": "Add", "ds.src_ph": "Source (e.g. D:\\Images)", "ds.dst_ph": "Destination (e.g. D:\\Photos)",
    "ds.note_ph": "Note (optional)", "ds.add": "Add",
    "ds.free_after": "{d}: free after", "ds.now": "now {free} · used {before} → {after}",
    "ds.fits": "✓ Fits", "ds.tight": "⚠ Spare space below {margin}", "ds.over": "✗ Does not fit",
    "ds.moves": "Moves between drives", "ds.folders": "{n} folder(s) with a destination",
    "ds.th_src": "Source", "ds.th_size": "Size", "ds.th_dst": "Destination", "ds.th_note": "Note",
    "ds.none": "No destination set.", "ds.saved_in": "Saved to {path}",
    "ds.confirm": "The real script MOVES the folders (it deletes the source after copying). Generate anyway? It is only generated, not run.",
    "err.prefix": "Error: ",
  },
  "pt-BR": {
    "tab.overview": "Visão geral", "tab.explore": "Explorar", "tab.files": "Arquivos", "tab.suggest": "Sugestões",
    "tab.plan": "Plano D:", "tab.dist": "Distribuição",
    "scan.button": "Varrer C: e D:", "scan.started": "Varredura iniciada", "scan.finished": "Varredura concluída",
    "scan.scanning": "Varrendo…", "scan.indexing": "Indexando…",
    "scan.indexing_note": "Criando índices do banco (pode levar 1–2 min)…",
    "status.waiting": "aguardando", "status.scanning": "varrendo", "status.done": "concluído",
    "ov.by_category": "Por categoria", "ov.largest": "Maiores pastas", "ov.howto": "Como usar",
    "ov.step1": "<b>Varra</b> as duas unidades (botão no topo). Leva alguns minutos.",
    "ov.step2": "Em <b>Sugestões</b>, revise o que pode ser excluído e o que deve ser mantido.",
    "ov.step3": "Em <b>Explorar</b>/<b>Arquivos</b>, marque <span class=\"tag keep\">Manter</span> ou <span class=\"tag delete\">Excluir</span>. A marca de uma pasta vale para tudo dentro dela (uma marca mais específica tem prioridade).",
    "ov.step4": "No <b>Plano D:</b>, confira que tudo que importa está como Manter e clique em <b>Exportar plano</b>. Nada é apagado por este app.",
    "ov.first_scan": "Faça a primeira varredura.", "ov.calculating": "Calculando (a primeira vez leva alguns segundos)…",
    "ov.files_abbr": "{n} arq.",
    "drive.title": "Unidade {d}:", "drive.usage": "{used} usados · {free} livres",
    "drive.scan": "Varredura: {files} arquivos, {dirs} pastas, {bytes} · {date}",
    "drive.errors": " · {n} erros de leitura", "drive.not_scanned": "Ainda não varrida",
    "prog.line": "{status} · {files} arquivos · {bytes}", "prog.errors": " · {n} erros",
    "mark.keep": "Manter", "mark.delete": "Excluir", "mark.removed": "marca removida",
    "mark.inherited": "herdada da pasta acima",
    "mark.toast": "{n} item(ns): {what}",
    "flag.link": "link", "flag.link_title": "Junction/atalho — o conteúdo está em outro lugar",
    "flag.cloud": "nuvem", "flag.cloud_title": "Só na nuvem (OneDrive) — não ocupa disco",
    "flag.err": "erro de leitura", "flag.err_title": "Não foi possível ler esta pasta",
    "col.name": "Nome", "col.path": "Caminho", "col.size": "Tamanho", "col.count": "Arquivos", "col.mtime": "Modificado",
    "col.mark": "Marcação", "col.note": "Motivo", "col.ext": "Ext.", "col.category": "Categoria",
    "tbl.empty": "Nada aqui.",
    "bulk.selected": "{n} selecionado(s) · {size}", "bulk.keep": "✓ Manter", "bulk.delete": "✗ Excluir", "bulk.clear": "Limpar marca",
    "ex.summary": "{files} arquivos · {items} itens nesta pasta", "ex.showing": " (mostrando os {n} maiores)",
    "ex.see_all": "ver todos os arquivos daqui ›",
    "f.drive": "Unidade", "f.all": "Todas", "f.kind": "Tipo", "f.files": "Arquivos", "f.folders": "Pastas", "f.both": "Ambos",
    "f.search": "Busca no caminho", "f.search_ph": "ex.: Projetos .mp4", "f.category": "Categoria",
    "f.ext": "Extensões", "f.min": "Mín. MB", "f.max": "Máx. MB", "f.after": "Modificado após", "f.before": "antes de",
    "f.mark": "Marcação", "f.nomark": "Sem marca", "f.under": "Dentro de", "f.filter": "Filtrar", "f.clear": "Limpar",
    "f.loading": "Carregando…", "f.summary": "{n} itens · {size} no total",
    "f.prev": "‹ Anterior", "f.next": "Próxima ›", "f.page": "Página {p} de {n}",
    "sg.recalc": "Recalcular", "sg.calculating": "Calculando sugestões (pode levar alguns segundos)…",
    "sg.info": "Calculado em {date}. Duplo clique numa linha abre no Explorer.",
    "risk.safe": "Seguro", "risk.review": "Revisar", "risk.protect": "Manter",
    "sg.items": "{n} itens", "sg.mark_all": "Marcar todos os itens desta regra:", "sg.clear": "Limpar",
    "sg.confirm": "Aplicar \"{action}\" a {n} itens?",
    "pl.keep_title": "Será mantido (compactado para C: e restaurado depois)", "pl.export": "Exportar plano",
    "pl.lost_title": "Será PERDIDO na formatação (sem marca Manter)",
    "pl.marked": "Marcado para manter", "pl.top_items": "{n} item(ns) de primeiro nível",
    "pl.estimate": "Estimativa compactado", "pl.estimate_note": "vídeo/imagem/modelos quase não encolhem",
    "pl.free_c": "Espaço livre no C:", "pl.fits": "✓ Cabe (com 20 GB de folga)",
    "pl.nofit": "⚠ Não cabe — desmarque algo ou exclua coisas do C:",
    "pl.lost": "Sem marca Manter (será perdido)", "pl.check_below": "confira a lista abaixo",
    "pl.missing": "não encontrado na varredura", "pl.compressed": "≈ {size} compactado",
    "pl.excluded": " · {n} subpasta(s) marcadas Excluir ({size}) ficam de fora",
    "pl.empty_keep": "Nada marcado como Manter no D: ainda.", "pl.empty_lost": "Tudo coberto. 🎉",
    "pl.saved": "Plano salvo em {file}",
    "ds.title": "Para onde cada pasta vai", "ds.dry": "Gerar ensaio (.cmd)", "ds.real": "Gerar script real (.cmd)",
    "ds.help": "Nada é movido por este app: ele só calcula o efeito em C: e D: e gera um script robocopy para você revisar e rodar. Destino vazio remove a linha.",
    "ds.add_title": "Adicionar", "ds.src_ph": "Origem (ex.: D:\\Imagens)", "ds.dst_ph": "Destino (ex.: D:\\Fotos)",
    "ds.note_ph": "Nota (opcional)", "ds.add": "Adicionar",
    "ds.free_after": "{d}: livre depois", "ds.now": "agora {free} · usado {before} → {after}",
    "ds.fits": "✓ Cabe", "ds.tight": "⚠ Folga abaixo de {margin}", "ds.over": "✗ Não cabe",
    "ds.moves": "Move entre discos", "ds.folders": "{n} pasta(s) com destino",
    "ds.th_src": "Origem", "ds.th_size": "Tamanho", "ds.th_dst": "Destino", "ds.th_note": "Nota",
    "ds.none": "Nenhum destino definido.", "ds.saved_in": "Salvo em {path}",
    "ds.confirm": "O script real MOVE as pastas (apaga a origem após copiar). Gerar mesmo assim? Ele só é gerado, não executado.",
    "err.prefix": "Erro: ",
  },
};

const LANG_KEY = "dc.lang";
let LANG = localStorage.getItem(LANG_KEY);
if (!I18N[LANG]) LANG = "en";
const LOCALE = LANG === "pt-BR" ? "pt-BR" : "en-US";

function t(key, vars) {
  let s = (I18N[LANG] && I18N[LANG][key]) ?? I18N.en[key] ?? key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split("{" + k + "}").join(v);
  return s;
}

function applyI18n() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = t(el.dataset.i18n)));
  document.querySelectorAll("[data-i18n-html]").forEach((el) => (el.innerHTML = t(el.dataset.i18nHtml)));
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => (el.placeholder = t(el.dataset.i18nPlaceholder)));
  const sel = document.getElementById("langSel");
  if (sel) {
    sel.value = LANG;
    sel.onchange = () => { localStorage.setItem(LANG_KEY, sel.value); location.reload(); };
  }
}
applyI18n();
