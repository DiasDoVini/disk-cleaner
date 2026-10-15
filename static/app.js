"use strict";

// ------------------------------------------------------------ utilidades
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function fmtBytes(n) {
  if (n == null) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0, v = Math.abs(n);
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return (n < 0 ? "-" : "") + (i === 0 ? v : v.toFixed(v >= 100 ? 0 : 1)).toString().replace(".", ",") + " " + u[i];
}
const fmtNum = (n) => (n ?? 0).toLocaleString("pt-BR");
const fmtDate = (t) => (t ? new Date(t * 1000).toLocaleDateString("pt-BR") : "—");
const fmtDateTime = (t) => (t ? new Date(t * 1000).toLocaleString("pt-BR") : "—");

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  const j = await r.json();
  if (j && j.error) throw new Error(j.error);
  return j;
}
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), 2600);
}
const qs = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== "" && v != null)).toString();

const CAT_LABELS = {
  video: "Vídeo", audio: "Áudio", imagem: "Imagem", documento: "Documento", compactado: "Compactado",
  instalador: "Instalador/Executável", codigo: "Código/Config", modelo3d: "Modelo 3D", modelo_ia: "Modelo de IA",
  jogo: "Arquivo de jogo", sistema: "Sistema/Biblioteca", temporario: "Temporário", log: "Log", outros: "Outros",
};

// ------------------------------------------------------------ marcação
async function setMark(paths, mark) {
  if (!paths.length) return;
  await api("/api/marks", { paths, mark });
  toast(`${paths.length} item(ns): ${mark === "keep" ? "Manter" : mark === "delete" ? "Excluir" : "marca removida"}`);
  refreshCurrent();
}

function markCell(it) {
  const own = it.mark && !it.mark_inherited ? it.mark : null;
  const tag = it.mark ? `<span class="tag ${it.mark}${it.mark_inherited ? " inh" : ""}" title="${it.mark_inherited ? "herdada da pasta acima" : ""}">${it.mark === "keep" ? "Manter" : "Excluir"}${it.mark_inherited ? " ↑" : ""}</span>` : "";
  return `<div class="markbtns" data-path="${esc(it.path)}">
    <button class="k ${own === "keep" ? "on" : ""}" title="Manter">✓</button>
    <button class="d ${own === "delete" ? "on" : ""}" title="Excluir">✗</button>
  </div> ${tag}`;
}

document.addEventListener("click", (e) => {
  const b = e.target.closest(".markbtns button");
  if (!b) return;
  const path = b.parentElement.dataset.path;
  const want = b.classList.contains("k") ? "keep" : "delete";
  setMark([path], b.classList.contains("on") ? null : want);
});

function flagTags(it) {
  let s = "";
  if (it.flags & 1) s += ' <span class="tag link" title="Junction/atalho — o conteúdo está em outro lugar">link</span>';
  if (it.flags & 2) s += ' <span class="tag cloud" title="Só na nuvem (OneDrive) — não ocupa disco">nuvem</span>';
  if (it.flags & 4) s += ' <span class="tag err" title="Não foi possível ler esta pasta">erro de leitura</span>';
  return s;
}

// tabela genérica com seleção
function renderTable(table, items, opt = {}) {
  const sel = (table._sel = new Set());
  const maxSize = opt.maxSize || Math.max(1, ...items.map((i) => i.size || 0));
  const head = opt.columns || ["name", "size", "bar", "count", "mtime", "mark"];
  const titles = { name: "Nome", path: "Caminho", size: "Tamanho", bar: "", count: "Arquivos", mtime: "Modificado", mark: "Marcação", note: "Motivo", ext: "Ext.", category: "Categoria" };
  const sortable = opt.onSort ? ["name", "path", "size", "count", "mtime", "ext"] : [];
  if (!items.length) { table.innerHTML = `<tr><td class="empty">${opt.empty || "Nada aqui."}</td></tr>`; updateBulk(table, opt); return; }
  let h = `<thead><tr><th><input type="checkbox" class="selall"></th>`;
  for (const c of head) {
    const isSorted = opt.sort === c;
    h += `<th class="${sortable.includes(c) ? "sortable" : ""} ${isSorted ? "sorted" : ""} ${isSorted && opt.order === "asc" ? "asc" : ""}" data-col="${c}">${titles[c]}</th>`;
  }
  h += "</tr></thead><tbody>";
  items.forEach((it, idx) => {
    h += `<tr class="${it.mark || ""}" data-idx="${idx}"><td><input type="checkbox" class="sel"></td>`;
    for (const c of head) {
      switch (c) {
        case "name": {
          const ico = it.is_dir ? "📁" : "📄";
          const nm = esc(opt.fullName ? it.path : it.name);
          h += `<td class="name" title="${esc(it.path)}"><span class="ico">${ico}</span>${it.is_dir && !(it.flags & 1) ? `<a data-nav="${it.id ?? ""}" data-path="${esc(it.path)}">${nm}</a>` : nm}${flagTags(it)}</td>`;
          break;
        }
        case "path": h += `<td class="path" title="${esc(it.path)}">${esc(it.path)}</td>`; break;
        case "size": h += `<td class="num">${fmtBytes(it.size)}</td>`; break;
        case "bar": h += `<td><div class="sizebar"><div style="width:${Math.max(0.5, (100 * (it.size || 0)) / maxSize)}%"></div></div></td>`; break;
        case "count": h += `<td class="num">${it.is_dir === false ? "" : fmtNum(it.count)}</td>`; break;
        case "mtime": h += `<td class="num">${fmtDate(it.mtime)}</td>`; break;
        case "ext": h += `<td>${esc(it.ext)}</td>`; break;
        case "category": h += `<td>${esc(CAT_LABELS[it.category] || it.category || "")}</td>`; break;
        case "note": h += `<td class="path" title="${esc(it.note)}">${esc(it.note)}</td>`; break;
        case "mark": h += `<td style="white-space:nowrap">${markCell(it)}</td>`; break;
      }
    }
    h += "</tr>";
  });
  table.innerHTML = h + "</tbody>";
  table.onclick = (e) => {
    const nav = e.target.closest("[data-nav]");
    if (nav) { e.preventDefault(); gotoExplore(nav.dataset.nav ? { id: nav.dataset.nav } : { path: nav.dataset.path }); return; }
    const th = e.target.closest("th.sortable");
    if (th && opt.onSort) opt.onSort(th.dataset.col);
  };
  table.ondblclick = (e) => {
    const tr = e.target.closest("tr[data-idx]");
    if (tr && !e.target.closest("button,a,input")) api("/api/reveal", { path: items[+tr.dataset.idx].path }).catch((err) => toast(err.message));
  };
  table.onchange = (e) => {
    if (e.target.classList.contains("selall")) {
      $$(".sel", table).forEach((cb, i) => { cb.checked = e.target.checked; e.target.checked ? sel.add(i) : sel.delete(i); });
    } else if (e.target.classList.contains("sel")) {
      const i = +e.target.closest("tr").dataset.idx;
      e.target.checked ? sel.add(i) : sel.delete(i);
    }
    updateBulk(table, opt, items);
  };
  table._items = items;
  updateBulk(table, opt, items);
}

function updateBulk(table, opt, items) {
  const bar = opt.bulk;
  if (!bar) return;
  const sel = table._sel || new Set();
  if (!sel.size) { bar.innerHTML = ""; return; }
  const size = [...sel].reduce((a, i) => a + (items[i].size || 0), 0);
  bar.innerHTML = `<span class="muted">${sel.size} selecionado(s) · ${fmtBytes(size)}</span>
    <button data-m="keep">✓ Manter</button><button data-m="delete">✗ Excluir</button><button data-m="">Limpar marca</button>`;
  bar.onclick = (e) => {
    const b = e.target.closest("button[data-m]");
    if (b) setMark([...sel].map((i) => items[i].path), b.dataset.m || null);
  };
}

// ------------------------------------------------------------ abas
let currentTab = "overview";
function showTab(name) {
  currentTab = name;
  $$(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach((s) => s.classList.toggle("active", s.id === "tab-" + name));
  refreshCurrent();
}
$$(".tabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));

function refreshCurrent() {
  const f = { overview: loadOverview, explore: () => loadExplore(exploreLoc), files: loadFiles, suggest: loadSuggest, plan: loadPlan, projection: loadProjection, dist: loadDist, execution: loadExecution }[currentTab];
  f && f().catch((e) => toast("Erro: " + e.message));
}

// ------------------------------------------------------------ visão geral / varredura
let pollTimer = null;
async function loadStatus() {
  const s = await api("/api/status");
  const cards = s.drives.map((d) => {
    const pct = d.total ? (100 * d.used) / d.total : 0;
    const sc = d.scan;
    return `<div class="card">
      <div class="panel-head"><h2>Unidade ${d.drive}:</h2><span class="muted">${fmtBytes(d.total)}</span></div>
      <div class="big">${fmtBytes(d.used)} <span class="muted" style="font-size:14px">usados · ${fmtBytes(d.free)} livres</span></div>
      <div class="meter"><div style="width:${pct}%"></div></div>
      <div class="muted">${sc ? `Varredura: ${fmtNum(sc.files)} arquivos, ${fmtNum(sc.dirs)} pastas, ${fmtBytes(sc.bytes)} · ${fmtDateTime(sc.finished)}${sc.errors ? ` · ${fmtNum(sc.errors)} erros de leitura` : ""}` : "Ainda não varrida"}</div>
    </div>`;
  });
  $("#driveCards").innerHTML = cards.join("");
  const job = s.job;
  const btn = $("#scanBtn");
  btn.disabled = s.scanning;
  if (job && s.scanning) {
    $("#scanStatus").textContent = job.phase === "indexando" ? "Indexando…" : "Varrendo…";
    $("#scanProgress").innerHTML = `<div class="panel">${Object.entries(job.drives).map(([d, p]) =>
      `<div class="progress-row"><b>${d}:</b><div>${esc(p.status)} · ${fmtNum(p.files)} arquivos · ${fmtBytes(p.bytes)}${p.errors ? ` · ${p.errors} erros` : ""}
       <div class="cur">${esc(p.current)}</div></div></div>`).join("")}
       ${job.phase === "indexando" ? "<div class='muted'>Criando índices do banco (pode levar 1–2 min)…</div>" : ""}</div>`;
    if (!pollTimer) pollTimer = setInterval(() => loadStatus().catch(() => {}), 1500);
  } else {
    $("#scanStatus").textContent = "";
    $("#scanProgress").innerHTML = "";
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; toast("Varredura concluída"); refreshCurrent(); }
  }
  return s;
}

$("#scanBtn").onclick = async () => {
  try { await api("/api/scan", { drives: ["C", "D"] }); toast("Varredura iniciada"); loadStatus(); }
  catch (e) { toast(e.message); }
};

async function loadOverview() {
  const s = await loadStatus();
  if (!s.drives.some((d) => d.scan)) { $("#catList").innerHTML = $("#topDirs").innerHTML = "<div class='empty'>Faça a primeira varredura.</div>"; return; }
  loadTopDirs();
  $("#catList").innerHTML = "<div class='empty'>Calculando (a primeira vez leva alguns segundos)…</div>";
  const cats = await api("/api/categories?" + qs({ drive: $("#catDrive").value }));
  const max = Math.max(1, ...cats.categories.map((c) => c.size));
  $("#catList").innerHTML = `<table class="list"><tbody>${cats.categories.map((c) =>
    `<tr><td><a href="#" data-cat="${c.category}">${esc(c.label)}</a></td><td class="num">${fmtBytes(c.size)}</td>
     <td><div class="sizebar"><div style="width:${(100 * c.size) / max}%"></div></div></td><td class="num">${fmtNum(c.count)} arq.</td></tr>`).join("")}</tbody></table>`;
  $("#catList").onclick = (e) => {
    const a = e.target.closest("[data-cat]");
    if (!a) return;
    e.preventDefault();
    const f = $("#filters");
    f.reset(); f.category.value = a.dataset.cat; f.drive.value = $("#catDrive").value;
    filesState.offset = 0; showTab("files");
  };
}
async function loadTopDirs() {
  const top =await api("/api/children?" + qs({ path: $("#topDrive").value + ":\\", limit: 25 }));
  if (top.error) { $("#topDirs").innerHTML = `<div class="empty">${esc(top.error)}</div>`; return; }
  $("#topDirs").innerHTML = "<table class='list'></table>";
  renderTable($("#topDirs table"), top.children, { columns: ["name", "size", "bar", "mark"] });
}
$("#catDrive").onchange = () => loadOverview();
$("#topDrive").onchange = () => loadTopDirs().catch((e) => toast(e.message));

// ------------------------------------------------------------ explorar
let exploreLoc = { path: "D:\\" };
function gotoExplore(loc) { exploreLoc = loc; showTab("explore"); }
async function loadExplore(loc) {
  const r = await api("/api/children?" + qs(loc));
  if (r.error) { $("#exploreTable").innerHTML = `<tr><td class="empty">${esc(r.error)}</td></tr>`; return; }
  exploreLoc = { id: r.node.id };
  $("#crumbs").innerHTML = [...r.breadcrumb, { id: r.node.id, name: r.node.name }]
    .map((c) => `<a data-id="${c.id}">${esc(c.name)}</a>`).join("<span class='muted'>›</span>");
  $("#crumbs").onclick = (e) => { const a = e.target.closest("a[data-id]"); if (a) loadExplore({ id: a.dataset.id }); };
  $("#nodeHead").innerHTML = `<span class="big">${fmtBytes(r.node.size)}</span><span class="muted">${fmtNum(r.node.count)} arquivos · ${fmtNum(r.total_children)} itens nesta pasta${r.total_children > r.children.length ? ` (mostrando os ${r.children.length} maiores)` : ""}</span>
    <span>${markCell(r.node)}</span> <a href="#" id="openFiles">ver todos os arquivos daqui ›</a>`;
  $("#openFiles").onclick = (e) => {
    e.preventDefault(); const f = $("#filters"); f.reset(); f.under.value = r.node.path; filesState.offset = 0; showTab("files");
  };
  renderTable($("#exploreTable"), r.children, { maxSize: r.node.size, bulk: $("#exploreBulk"),
    columns: ["name", "size", "bar", "count", "mtime", "mark"] });
}
$$("[data-goto]").forEach((b) => (b.onclick = () => loadExplore({ path: b.dataset.goto }).catch((e) => toast(e.message))));

// ------------------------------------------------------------ arquivos
const filesState = { sort: "size", order: "desc", offset: 0, limit: 200 };
$("#catSelect").innerHTML += Object.entries(CAT_LABELS).map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
$("#filters").onsubmit = (e) => { e.preventDefault(); filesState.offset = 0; loadFiles(); };
$("#resetFilters").onclick = () => setTimeout(() => { filesState.offset = 0; loadFiles(); });
async function loadFiles() {
  const params = Object.fromEntries(new FormData($("#filters")));
  $("#filesSummary").textContent = "Carregando…";
  const r = await api("/api/files?" + qs({ ...params, sort: filesState.sort, order: filesState.order, offset: filesState.offset, limit: filesState.limit }));
  $("#filesSummary").textContent = `${fmtNum(r.total)} itens · ${fmtBytes(r.total_size)} no total`;
  renderTable($("#filesTable"), r.items, {
    fullName: false, bulk: $("#filesBulk"), sort: filesState.sort, order: filesState.order,
    columns: ["name", "path", "size", "category", "mtime", "mark"],
    onSort: (c) => { filesState.order = filesState.sort === c && filesState.order === "desc" ? "asc" : "desc"; filesState.sort = c; filesState.offset = 0; loadFiles(); },
  });
  const pages = Math.ceil(r.total / filesState.limit), page = filesState.offset / filesState.limit + 1;
  $("#filesPager").innerHTML = pages > 1 ? `<button ${page <= 1 ? "disabled" : ""} data-p="-1">‹ Anterior</button>
    <span class="muted">Página ${page} de ${fmtNum(pages)}</span><button ${page >= pages ? "disabled" : ""} data-p="1">Próxima ›</button>` : "";
  $("#filesPager").onclick = (e) => { const b = e.target.closest("[data-p]"); if (b) { filesState.offset += +b.dataset.p * filesState.limit; loadFiles(); } };
}

// ------------------------------------------------------------ sugestões
const openRules = new Set(["d_keep"]);
async function loadSuggest(refresh) {
  $("#suggestInfo").textContent = "Calculando sugestões (pode levar alguns segundos)…";
  const r = await api("/api/suggestions" + (refresh ? "?refresh=1" : ""));
  $("#suggestInfo").textContent = `Calculado em ${fmtDateTime(r.computed_at)}. Duplo clique numa linha abre no Explorer.`;
  const riskLabel = { seguro: "Seguro", revisar: "Revisar", manter: "Manter" };
  $("#suggestList").innerHTML = r.rules.map((s) => `<details class="rule" data-id="${s.id}" ${openRules.has(s.id) ? "open" : ""}>
      <summary><span class="tag ${s.risk}">${riskLabel[s.risk]}</span><span class="t">${esc(s.title)}</span>
      <span class="muted">${fmtNum(s.count)} itens</span><span class="sz">${fmtBytes(s.total)}</span></summary>
      <div class="body"><p class="desc">${esc(s.description)}</p>
        <div class="toolbar"><span class="muted">Marcar todos os itens desta regra:</span>
          <button data-all="keep">✓ Manter</button><button data-all="delete">✗ Excluir</button><button data-all="">Limpar</button>
          <div class="spacer"></div><div class="bulkbar"></div></div>
        <table class="list"></table></div></details>`).join("");
  for (const d of $$("#suggestList details")) {
    const fill = async () => {
      const rr = await api("/api/suggestions?" + qs({ id: d.dataset.id, limit: 1000 }));
      renderTable($("table", d), rr.items, { fullName: true, bulk: $(".bulkbar", d), columns: ["name", "size", "count", "mtime", "note", "mark"] });
      $("[data-all]", d).parentElement.onclick = (e) => {
        const b = e.target.closest("[data-all]");
        if (!b) return;
        const m = b.dataset.all || null;
        if (rr.items.length > 20 && !confirm(`Aplicar "${b.textContent.trim()}" a ${rr.items.length} itens?`)) return;
        setMark(rr.items.map((i) => i.path), m);
      };
    };
    d.ontoggle = () => { d.open ? (openRules.add(d.dataset.id), fill()) : openRules.delete(d.dataset.id); };
    if (d.open) fill();
  }
}
$("#suggestRefresh").onclick = () => loadSuggest(true).catch((e) => toast(e.message));

// ------------------------------------------------------------ plano D:
async function loadPlan() {
  const p = await api("/api/plan?drive=D");
  $("#planSummary").innerHTML = `
    <div class="card"><div class="muted">Marcado para manter</div><div class="big">${fmtBytes(p.total)}</div><div class="muted">${p.items.length} item(ns) de primeiro nível</div></div>
    <div class="card"><div class="muted">Estimativa compactado</div><div class="big">≈ ${fmtBytes(p.estimate)}</div><div class="muted">vídeo/imagem/modelos quase não encolhem</div></div>
    <div class="card ${p.fits ? "ok" : "warn"}"><div class="muted">Espaço livre no C:</div><div class="big">${fmtBytes(p.c_free)}</div>
      <div>${p.fits ? "✓ Cabe (com 20 GB de folga)" : "⚠ Não cabe — desmarque algo ou exclua coisas do C:"}</div></div>
    <div class="card ${p.lost_total ? "warn" : "ok"}"><div class="muted">Sem marca Manter (será perdido)</div><div class="big">${fmtBytes(p.lost_total)}</div><div class="muted">confira a lista abaixo</div></div>`;
  const keepRows = p.items.map((i) => ({ ...i, name: i.path, mark: "keep", mark_inherited: false,
    note: (i.missing ? "não encontrado na varredura" : `≈ ${fmtBytes(i.estimate)} compactado`) +
      (i.excluded.length ? ` · ${i.excluded.length} subpasta(s) marcadas Excluir (${fmtBytes(i.excluded.reduce((a, x) => a + x.size, 0))}) ficam de fora` : "") }));
  renderTable($("#planKeep"), keepRows, { fullName: true, columns: ["name", "size", "count", "note", "mark"], empty: "Nada marcado como Manter no D: ainda." });
  renderTable($("#planLost"), p.lost, { fullName: true, columns: ["name", "size", "bar", "count", "mtime", "mark"], empty: "Tudo coberto. 🎉" });
}
$("#exportPlan").onclick = async () => {
  try { const r = await api("/api/export", {}); toast("Plano salvo em " + r.file); } catch (e) { toast(e.message); }
};

// ------------------------------------------------------------ projeção
function stackBar(total, segs, margin) {
  // segs: [{cls, size}] — o que passar do total vira a faixa vermelha "over"
  let acc = 0, html = "";
  for (const s of segs) {
    const size = Math.max(0, s.size);
    const room = Math.max(0, total - acc);
    const shown = Math.min(size, room);
    if (shown > 0) html += `<div class="${s.cls}" style="width:${(100 * shown) / total}%" title="${esc(s.title || "")}: ${fmtBytes(size)}"></div>`;
    acc += size;
  }
  if (acc > total) {
    // excedente: o que cabe é comprimido à esquerda e a faixa vermelha mostra a proporção que falta
    const overPct = Math.min(40, (100 * (acc - total)) / total);
    html = `<div style="display:flex;width:${100 - overPct}%">${html}</div><div class="over" style="width:${overPct}%" title="Falta ${fmtBytes(acc - total)}"></div>`;
  }
  const mw = margin ? `<div class="marginline" style="right:0;width:${(100 * margin) / total}%" title="Margem de segurança ${fmtBytes(margin)}"></div>` : "";
  return `<div class="stackbar">${html}${mw}</div>`;
}

function stageRow(label, sub, bar, free, bad) {
  return `<div class="stage"><div class="lbl">${label}<small>${sub}</small></div>${bar}
    <div class="val ${bad ? "bad" : ""}">${free < 0 ? "faltam " + fmtBytes(-free) : fmtBytes(free) + " livres"}</div></div>`;
}

async function loadProjection() {
  const marginGb = +$("#projMargin").value || 0;
  const p = await api("/api/projection?" + qs({ margin_gb: marginGb }));
  const C = p.C, D = p.D, m = p.margin;
  const icon = { folgado: "✅", suficiente: "⚠️", insuficiente: "⛔" }[p.verdict];
  const title = { folgado: "O plano é suficiente, com folga", suficiente: "O plano é suficiente, mas apertado", insuficiente: "O plano NÃO é suficiente" }[p.verdict];
  const extra = p.verdict === "insuficiente"
    ? `Faltam <b>${fmtBytes(p.missing)}</b> no C: (contando a margem). Marque mais coisas do C: como Excluir ou tire algo do Manter no D:.`
    : p.verdict === "suficiente" ? `Se a compactação render menos que o estimado, podem faltar até <b>${fmtBytes(p.missing_worst)}</b>.` : "";
  $("#projVerdict").innerHTML = `<div class="verdict ${p.verdict}"><div class="icon">${icon}</div><div>
    <div class="t">${title}</div><div>${esc(p.message)} ${extra}</div>
    <div class="muted">Pacote do D: ≈ ${fmtBytes(C.archive_estimate)} compactado (até ${fmtBytes(C.archive_max)} sem compressão) ·
    exclusões no C: liberam ${fmtBytes(C.delete_total)}</div></div></div>`;

  const drift = Object.entries(p.scan_drift).filter(([, v]) => Math.abs(v.delta) > 2 * 1024 ** 3);
  $("#projDrift").innerHTML = drift.length ? `<div class="card warn" style="margin-bottom:12px">⚠ Os discos mudaram desde a varredura de ${fmtDateTime(drift[0][1].scanned_at)}:
    ${drift.map(([d, v]) => `${d}: ${v.delta > 0 ? "+" : ""}${fmtBytes(v.delta)}${v.approx ? " (aprox.)" : ""}`).join(" · ")}.
    Faça uma nova varredura antes de executar o plano para os números refletirem o estado atual.</div>` : "";

  const cUsedAfterDel = C.used_now - C.delete_total;
  $("#projBars").innerHTML = `
    <div class="drivegroup"><h3>Unidade C: · ${fmtBytes(C.total)}</h3>
      ${stageRow("Hoje", "estado atual", stackBar(C.total, [{ cls: "used", size: C.used_now, title: "Ocupado" }], m), C.free_now)}
      ${stageRow("1 · Após exclusões", "itens marcados Excluir no C:", stackBar(C.total, [{ cls: "used", size: cUsedAfterDel, title: "Ocupado" }, { cls: "freed", size: C.delete_total, title: "Liberado" }], m), C.free_now + C.delete_total)}
      ${stageRow("2 · Com o pacote do D:", "estimativa compactada", stackBar(C.total, [{ cls: "used", size: cUsedAfterDel, title: "Ocupado" }, { cls: "archive", size: C.archive_estimate, title: "Pacote compactado" }], m), C.free_phase1, C.free_phase1 < m)}
      ${stageRow("2 · Pior caso", "sem nenhuma compressão", stackBar(C.total, [{ cls: "used", size: cUsedAfterDel, title: "Ocupado" }, { cls: "archive", size: C.archive_max, title: "Pacote sem compressão" }], m), C.free_phase1_worst, C.free_phase1_worst < m)}
      ${stageRow("3 · Final", "D: restaurado, pacote removido", stackBar(C.total, [{ cls: "used", size: C.used_final, title: "Ocupado" }]), C.free_final)}
    </div>
    <div class="drivegroup"><h3>Unidade D: · ${fmtBytes(D.total)}</h3>
      ${stageRow("Hoje", "NTFS corrompido", stackBar(D.total, [{ cls: "used", size: D.used_now, title: "Ocupado" }]), D.free_now)}
      ${stageRow("2 · Formatado", "vazio, aguardando restauração", stackBar(D.total, []), D.total)}
      ${stageRow("3 · Final", `${D.keep_count} itens restaurados`, stackBar(D.total, [{ cls: "restored", size: D.used_final, title: "Restaurado" }]), D.free_final)}
    </div>`;

  const row = (label, v, cls = "", sign = "") => `<tr class="${cls}"><td>${label}</td><td class="num ${sign}">${fmtBytes(v)}</td></tr>`;
  $("#projCalcC").innerHTML = `<tbody>
    ${row("Livre hoje", C.free_now)}
    ${row("+ Exclusões marcadas no C:", C.delete_total, "", "pos")}
    ${row("− Pacote compactado do D: (estimativa)", -C.archive_estimate, "", "neg")}
    ${row("= Livre antes de formatar", C.free_phase1, "sum")}
    ${row("− Margem de segurança", -m, "", "neg")}
    ${row(C.free_phase1 - m >= 0 ? "= Sobra" : "= Falta", C.free_phase1 - m, "sum", C.free_phase1 - m >= 0 ? "pos" : "neg")}
    ${row("Pior caso (sem compressão), livre antes de formatar", C.free_phase1_worst)}
    ${row("Livre no final (pacote removido)", C.free_final)}</tbody>`;
  $("#projCalcD").innerHTML = `<tbody>
    ${row("Capacidade", D.total)}
    ${row("Ocupado hoje", D.used_now)}
    ${row("Marcado como Manter (será restaurado)", D.keep_total, "", "pos")}
    ${row("Será perdido (sem marca Manter)", D.lost_total, "", "neg")}
    ${row("= Ocupado no final", D.used_final, "sum")}
    ${row("= Livre no final", D.free_final, "sum", "pos")}</tbody>`;
  renderTable($("#projDeletes"), C.delete_items.map((i) => ({ ...i, mark: "delete", mark_inherited: false })), {
    fullName: true, columns: ["name", "size", "bar", "count", "mark"],
    empty: "Nenhum item do C: marcado como Excluir." });
}
$("#projMargin").onchange = () => loadProjection().catch((e) => toast(e.message));

// ------------------------------------------------------------ execução
const EXEC_PHASES = [
  ["preparar", "Congelar o plano e conferir pré-requisitos"],
  ["limpar_c", "Excluir do C: os itens marcados Excluir"],
  ["compactar", "Compactar para o C: o que será mantido do D:"],
  ["verificar", "Verificar a integridade dos pacotes"],
  ["formatar", "Formatar o D: (NTFS) e verificar o volume"],
  ["saude", "Verificar a saúde do SSD do D: (SMART + teste)"],
  ["restaurar", "Restaurar os pacotes no D: e conferir"],
  ["finalizar", "Remover os pacotes do C: (opcional)"],
];
const STATUS_LABEL = { pendente: "Pendente", executando: "Executando", concluida: "Concluída", aceita: "Concluída (com ressalvas)",
  erro: "Erro", interrompida: "Interrompida" };
let execTimer = null;

async function loadExecution() {
  const r = await api("/api/executor");
  const st = r.state || { phases: {} };
  const plan = st.plan;
  $("#execPlan").innerHTML = plan ? `
    <div class="card"><div class="muted">Plano congelado em</div><div class="big">${fmtDateTime(plan.frozen_at)}</div></div>
    <div class="card"><div class="muted">Excluir do C:</div><div class="big">${fmtBytes(plan.deletes_total)}</div></div>
    <div class="card"><div class="muted">Manter do D:</div><div class="big">${fmtBytes(plan.keep_total)}</div><div class="muted">${plan.keep.length} pacotes</div></div>
    <div class="card"><div class="muted">Será perdido no D:</div><div class="big">${fmtBytes(plan.lost_total)}</div></div>`
    : `<div class="card"><div class="muted">Nenhum plano congelado ainda.</div><div>Abra o executor e rode a etapa <b>1 · preparar</b>: ela usa as marcações atuais do app.</div></div>`;

  $("#execPhases").innerHTML = EXEC_PHASES.map(([id, title], i) => {
    const ph = (st.phases || {})[id] || { status: "pendente" };
    const when = ph.finished ? `terminou ${fmtDateTime(ph.finished)}` : ph.started ? `começou ${fmtDateTime(ph.started)}` : "";
    return `<div class="phase ${ph.status}"><div class="n">${i + 1}</div>
      <div>${esc(title)}<small>${esc(ph.message || when)}</small></div>
      <span class="tag ${ph.status}">${STATUS_LABEL[ph.status] || ph.status}</span></div>`;
  }).join("");

  const p = st.progress;
  const stale = st.updated && r.now - st.updated > 20;
  if (p) {
    const pct = p.total ? Math.min(100, (100 * p.done) / p.total) : 0;
    const elapsed = r.now - p.started;
    const speed = elapsed > 0 ? p.done / elapsed : 0;
    const eta = speed > 0 ? (p.total - p.done) / speed : 0;
    const hms = (s) => (s >= 3600 ? `${Math.floor(s / 3600)} h ` : "") + `${Math.floor((s % 3600) / 60)} min`;
    $("#execProgress").innerHTML = `
      <div><b>${esc((EXEC_PHASES.find((x) => x[0] === p.phase) || [, p.phase])[1])}</b>${stale ? " <span class='tag erro'>sem atualização há mais de 20 s</span>" : ""}</div>
      <div class="bigbar"><div style="width:${pct}%"></div></div>
      <dl class="kv">
        <dt>Andamento</dt><dd>${pct.toFixed(1).replace(".", ",")}% · ${fmtBytes(p.done)} de ${fmtBytes(p.total)}</dd>
        <dt>Arquivos</dt><dd>${fmtNum(p.files)}</dd>
        <dt>Velocidade</dt><dd>${fmtBytes(speed)}/s</dd>
        <dt>Tempo restante</dt><dd>${speed > 0 ? "≈ " + hms(eta) : "—"}</dd>
        <dt>Erros</dt><dd>${fmtNum(p.errors)}</dd>
        <dt>Atual</dt><dd title="${esc(p.current)}">${esc(p.current)}</dd>
      </dl>`;
  } else {
    $("#execProgress").innerHTML = `<div class="empty">Nenhuma etapa em andamento.</div>`;
  }
  renderHealth(st.health);
  const box = $("#execLog");
  const atBottom = box.scrollTop + box.clientHeight >= box.scrollHeight - 20;
  box.textContent = r.log.length ? r.log.join("\n") : "(vazio)";
  if (atBottom) box.scrollTop = box.scrollHeight;

  clearTimeout(execTimer);
  if (currentTab === "execution") execTimer = setTimeout(() => loadExecution().catch(() => {}), 2000);
}
const EVENT_LABEL = { 7: "setor defeituoso", 11: "erro do controlador", 51: "erro de paginação (E/S)", 52: "falha prevista (SMART)",
  55: "corrupção do sistema de arquivos", 98: "volume precisa de verificação", 129: "reset do controlador",
  137: "erro de log NTFS", 153: "E/S repetida", 157: "disco removido sem aviso" };

function renderHealth(h) {
  const el = $("#execHealth");
  if (!h) { el.innerHTML = `<div class="empty">Ainda não verificado. Rode a etapa <b>6 · saúde</b> no executor.</div>`; return; }
  const r = h.report, t = h.test;
  const v = { bom: ["folgado", "✅", "SSD saudável"], atencao: ["suficiente", "⚠️", "SSD com pontos de atenção"],
    ruim: ["insuficiente", "⛔", "SSD com problema — não restaure nele"] }[h.verdict];
  const na = (x, suf = "") => (x === null || x === undefined ? "—" : `${fmtNum(x)}${suf}`);
  const ev = Object.entries(h.events_by_id || {}).map(([id, n]) => `${n}× ${EVENT_LABEL[id] || "evento " + id}`).join(" · ") || "nenhum";
  el.innerHTML = `
    <div class="verdict ${v[0]}"><div class="icon">${v[1]}</div><div><div class="t">${v[2]}</div>
      ${[...h.issues.map((i) => `✗ ${esc(i)}`), ...h.warnings.map((w) => `⚠ ${esc(w)}`)].join("<br>") || "Nenhum problema encontrado."}
      <div class="muted">Verificado em ${fmtDateTime(h.checked_at)}</div></div></div>
    <dl class="kv">
      <dt>Disco</dt><dd>${esc(r.name)} · ${esc(r.bus)} ${esc(r.media)} · firmware ${esc(r.firmware)} · ${fmtBytes(r.size)}</dd>
      <dt>Estado</dt><dd>disco ${esc(r.health)}/${esc(r.operational)} · volume ${esc(r.volume_health)} (${esc(r.filesystem)}) · verificação: ${esc(r.volume_scan || "—")}</dd>
      <dt>Desgaste (SMART)</dt><dd>${r.reliability_error ? "indisponível: " + esc(r.reliability_error) : na(r.wear, "% da vida útil usada")}</dd>
      <dt>Temperatura</dt><dd>${na(r.temperature, " °C")} (máx. ${na(r.temperature_max, " °C")})</dd>
      <dt>Horas ligado</dt><dd>${na(r.power_on_hours, " h")}</dd>
      <dt>Erros de leitura</dt><dd>${na(r.read_errors_total)} (não corrigidos: ${na(r.read_errors_uncorrected)})</dd>
      <dt>Erros de escrita</dt><dd>${na(r.write_errors_total)} (não corrigidos: ${na(r.write_errors_uncorrected)})</dd>
      <dt>Eventos (30 dias)</dt><dd title="${esc(ev)}">${esc(ev)}</dd>
      <dt>Teste de escrita/leitura</dt><dd>${t ? `${fmtBytes(t.size)} · escrita ${Math.round(t.write_mbps)} MB/s · leitura ${Math.round(t.read_mbps)} MB/s · ${t.errors.length ? `<b style="color:var(--del)">${t.errors.length} erro(s)</b>` : "dados íntegros"}` : "não executado"}</dd>
    </dl>`;
}

async function launchExecutor(simular) {
  try {
    await api("/api/executor/launch", { simular });
    toast(simular ? "Simulação aberta numa janela de terminal" : "Confirme o pedido de administrador do Windows");
  } catch (e) { toast(e.message); }
}
$("#execLaunch").onclick = () => launchExecutor(false);
$("#execSim").onclick = () => launchExecutor(true);

// ------------------------------------------------------------ início
loadOverview().catch((e) => toast("Erro: " + e.message));

// ------------------------------------------------------------ distribuição
async function saveDest(items) {
  await api("/api/destinations", { items });
  await loadDist();
}
async function loadDist() {
  const p = await api("/api/preview-distribution");
  const card = (d) => {
    const b = p.before[d], a = p.after[d], st = p.status[d];
    return `<div class="card ${st === "ok" ? "ok" : "warn"}"><div class="muted">${d}: livre depois</div><div class="big">${fmtBytes(a.free)}</div>
      <div class="muted">agora ${fmtBytes(b.free)} · usado ${fmtBytes(b.used)} → ${fmtBytes(a.used)}</div>
      <div>${st === "ok" ? "✓ Cabe" : st === "apertado" ? "⚠ Folga abaixo de " + fmtBytes(p.margin) : "✗ Não cabe"}</div></div>`;
  };
  $("#distSummary").innerHTML = card("C") + card("D") +
    `<div class="card"><div class="muted">Move entre discos</div><div class="big">${fmtBytes(p.moved_total)}</div><div class="muted">${p.items.length} pasta(s) com destino</div></div>`;
  $("#distWarnings").innerHTML = p.warnings.map((w) => `<div class="tag delete">${esc(w.path)}: ${esc(w.msg)}</div>`).join(" ");
  const rows = p.items.map((i) => `<tr>
    <td title="${esc(i.path)}">${esc(i.path)}</td>
    <td class="num">${i.found ? fmtBytes(i.net) : "—"}</td>
    <td>${i.cross_drive ? "⇄ " : ""}<input class="destInput" data-path="${esc(i.path)}" value="${esc(i.target)}" size="44"></td>
    <td>${esc(i.note)}</td></tr>`).join("");
  $("#distTable").innerHTML = `<tr><th>Origem</th><th>Tamanho</th><th>Destino</th><th>Nota</th></tr>` +
    (rows || `<tr><td colspan="4" class="muted">Nenhum destino definido.</td></tr>`);
  $$(".destInput", $("#distTable")).forEach((inp) => inp.addEventListener("change", () =>
    saveDest([{ path: inp.dataset.path, target: inp.value }]).catch((e) => toast("Erro: " + e.message))));
}
$("#distForm").addEventListener("submit", (e) => {
  e.preventDefault();
  saveDest([{ path: $("#distPath").value, target: $("#distTarget").value, note: $("#distNote").value }])
    .then(() => e.target.reset()).catch((err) => toast("Erro: " + err.message));
});
async function distScript(run) {
  const r = await api("/api/distribution-script", { run });
  $("#distScript").textContent = `Salvo em ${r.path}

${r.script}`;
}
$("#distEnsaio").addEventListener("click", () => distScript(false).catch((e) => toast("Erro: " + e.message)));
$("#distReal").addEventListener("click", () => {
  if (confirm("O script real MOVE as pastas (apaga a origem após copiar). Gerar mesmo assim? Ele só é gerado, não executado.")) distScript(true).catch((e) => toast("Erro: " + e.message));
});
