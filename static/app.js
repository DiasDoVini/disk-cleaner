"use strict";

// ------------------------------------------------------------ utilities (strings come from i18n.js)
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function fmtBytes(n) {
  if (n == null) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0, v = Math.abs(n);
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return (n < 0 ? "-" : "") + (i === 0 ? v : v.toFixed(v >= 100 ? 0 : 1)).toString().replace(".", LOCALE === "pt-BR" ? "," : ".") + " " + u[i];
}
const fmtNum = (n) => (n ?? 0).toLocaleString(LOCALE);
const fmtDate = (t) => (t ? new Date(t * 1000).toLocaleDateString(LOCALE) : "—");
const fmtDateTime = (t) => (t ? new Date(t * 1000).toLocaleString(LOCALE) : "—");

async function api(path, body) {
  const opt = body === undefined ? { headers: { "X-Lang": LANG } } : { method: "POST", headers: { "Content-Type": "application/json", "X-Lang": LANG }, body: JSON.stringify(body) };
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

// category keys are internal identifiers (stored in the scan database)
const CAT_KEYS = ["video", "audio", "imagem", "documento", "compactado", "instalador", "codigo", "modelo3d", "modelo_ia",
  "jogo", "sistema", "temporario", "log", "outros"];
const catLabel = (k) => t("cat." + k);

// ------------------------------------------------------------ marks
async function setMark(paths, mark) {
  if (!paths.length) return;
  await api("/api/marks", { paths, mark });
  toast(t("mark.toast", { n: paths.length, what: mark === "keep" ? t("mark.keep") : mark === "delete" ? t("mark.delete") : t("mark.removed") }));
  refreshCurrent();
}

function markCell(it) {
  const own = it.mark && !it.mark_inherited ? it.mark : null;
  const tag = it.mark ? `<span class="tag ${it.mark}${it.mark_inherited ? " inh" : ""}" title="${it.mark_inherited ? t("mark.inherited") : ""}">${it.mark === "keep" ? t("mark.keep") : t("mark.delete")}${it.mark_inherited ? " ↑" : ""}</span>` : "";
  return `<div class="markbtns" data-path="${esc(it.path)}">
    <button class="k ${own === "keep" ? "on" : ""}" title="${t("mark.keep")}">✓</button>
    <button class="d ${own === "delete" ? "on" : ""}" title="${t("mark.delete")}">✗</button>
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
  if (it.flags & 1) s += ' <span class="tag link" title="${t("flag.link_title")}">${t("flag.link")}</span>';
  if (it.flags & 2) s += ' <span class="tag cloud" title="${t("flag.cloud_title")}">${t("flag.cloud")}</span>';
  if (it.flags & 4) s += ' <span class="tag err" title="${t("flag.err_title")}">${t("flag.err")}</span>';
  return s;
}

// generic table with selection
function renderTable(table, items, opt = {}) {
  const sel = (table._sel = new Set());
  const maxSize = opt.maxSize || Math.max(1, ...items.map((i) => i.size || 0));
  const head = opt.columns || ["name", "size", "bar", "count", "mtime", "mark"];
  const titles = { name: t("col.name"), path: t("col.path"), size: t("col.size"), bar: "", count: t("col.count"), mtime: t("col.mtime"), mark: t("col.mark"), note: t("col.note"), ext: t("col.ext"), category: t("col.category") };
  const sortable = opt.onSort ? ["name", "path", "size", "count", "mtime", "ext"] : [];
  if (!items.length) { table.innerHTML = `<tr><td class="empty">${opt.empty || t("tbl.empty")}</td></tr>`; updateBulk(table, opt); return; }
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
        case "category": h += `<td>${esc(it.category ? catLabel(it.category) : "")}</td>`; break;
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
  bar.innerHTML = `<span class="muted">${t("bulk.selected", { n: sel.size, size: fmtBytes(size) })}</span>
    <button data-m="keep">${t("bulk.keep")}</button><button data-m="delete">${t("bulk.delete")}</button><button data-m="">${t("bulk.clear")}</button>`;
  bar.onclick = (e) => {
    const b = e.target.closest("button[data-m]");
    if (b) setMark([...sel].map((i) => items[i].path), b.dataset.m || null);
  };
}

// ------------------------------------------------------------ tabs
let currentTab = "overview";
function showTab(name) {
  currentTab = name;
  $$(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach((s) => s.classList.toggle("active", s.id === "tab-" + name));
  refreshCurrent();
}
$$(".tabs button").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));

function refreshCurrent() {
  const f = { overview: loadOverview, explore: () => loadExplore(exploreLoc), files: loadFiles, suggest: loadSuggest, plan: loadPlan, dist: loadDist }[currentTab];
  f && f().catch((e) => toast(t("err.prefix") + e.message));
}

// ------------------------------------------------------------ overview / scan
let pollTimer = null;
async function loadStatus() {
  const s = await api("/api/status");
  const cards = s.drives.map((d) => {
    const pct = d.total ? (100 * d.used) / d.total : 0;
    const sc = d.scan;
    return `<div class="card">
      <div class="panel-head"><h2>${t("drive.title", { d: d.drive })}</h2><span class="muted">${fmtBytes(d.total)}</span></div>
      <div class="big">${fmtBytes(d.used)} <span class="muted" style="font-size:14px">${t("drive.usage", { used: "", free: fmtBytes(d.free) }).trim()}</span></div>
      <div class="meter"><div style="width:${pct}%"></div></div>
      <div class="muted">${sc ? t("drive.scan", { files: fmtNum(sc.files), dirs: fmtNum(sc.dirs), bytes: fmtBytes(sc.bytes), date: fmtDateTime(sc.finished) }) + (sc.errors ? t("drive.errors", { n: fmtNum(sc.errors) }) : "") : t("drive.not_scanned")}</div>
    </div>`;
  });
  $("#driveCards").innerHTML = cards.join("");
  const job = s.job;
  const btn = $("#scanBtn");
  btn.disabled = s.scanning;
  if (job && s.scanning) {
    $("#scanStatus").textContent = job.phase === "indexing" ? t("scan.indexing") : t("scan.scanning");
    $("#scanProgress").innerHTML = `<div class="panel">${Object.entries(job.drives).map(([d, p]) =>
      `<div class="progress-row"><b>${d}:</b><div>${esc(t("prog.line", { status: t("status." + p.status), files: fmtNum(p.files), bytes: fmtBytes(p.bytes) }))}${p.errors ? t("prog.errors", { n: p.errors }) : ""}
       <div class="cur">${esc(p.current)}</div></div></div>`).join("")}
       ${job.phase === "indexing" ? `<div class='muted'>${t("scan.indexing_note")}</div>` : ""}</div>`;
    if (!pollTimer) pollTimer = setInterval(() => loadStatus().catch(() => {}), 1500);
  } else {
    $("#scanStatus").textContent = "";
    $("#scanProgress").innerHTML = "";
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; toast(t("scan.finished")); refreshCurrent(); }
  }
  return s;
}

$("#scanBtn").onclick = async () => {
  try { await api("/api/scan", { drives: ["C", "D"] }); toast(t("scan.started")); loadStatus(); }
  catch (e) { toast(e.message); }
};

async function loadOverview() {
  const s = await loadStatus();
  if (!s.drives.some((d) => d.scan)) { $("#catList").innerHTML = $("#topDirs").innerHTML = `<div class='empty'>${t("ov.first_scan")}</div>`; return; }
  loadTopDirs();
  $("#catList").innerHTML = `<div class='empty'>${t("ov.calculating")}</div>`;
  const cats = await api("/api/categories?" + qs({ drive: $("#catDrive").value }));
  const max = Math.max(1, ...cats.categories.map((c) => c.size));
  $("#catList").innerHTML = `<table class="list"><tbody>${cats.categories.map((c) =>
    `<tr><td><a href="#" data-cat="${c.category}">${esc(c.label)}</a></td><td class="num">${fmtBytes(c.size)}</td>
     <td><div class="sizebar"><div style="width:${(100 * c.size) / max}%"></div></div></td><td class="num">${t("ov.files_abbr", { n: fmtNum(c.count) })}</td></tr>`).join("")}</tbody></table>`;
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

// ------------------------------------------------------------ explore
let exploreLoc = { path: "D:\\" };
function gotoExplore(loc) { exploreLoc = loc; showTab("explore"); }
async function loadExplore(loc) {
  const r = await api("/api/children?" + qs(loc));
  if (r.error) { $("#exploreTable").innerHTML = `<tr><td class="empty">${esc(r.error)}</td></tr>`; return; }
  exploreLoc = { id: r.node.id };
  $("#crumbs").innerHTML = [...r.breadcrumb, { id: r.node.id, name: r.node.name }]
    .map((c) => `<a data-id="${c.id}">${esc(c.name)}</a>`).join("<span class='muted'>›</span>");
  $("#crumbs").onclick = (e) => { const a = e.target.closest("a[data-id]"); if (a) loadExplore({ id: a.dataset.id }); };
  $("#nodeHead").innerHTML = `<span class="big">${fmtBytes(r.node.size)}</span><span class="muted">${t("ex.summary", { files: fmtNum(r.node.count), items: fmtNum(r.total_children) })}${r.total_children > r.children.length ? t("ex.showing", { n: r.children.length }) : ""}</span>
    <span>${markCell(r.node)}</span> <a href="#" id="openFiles">${t("ex.see_all")}</a>`;
  $("#openFiles").onclick = (e) => {
    e.preventDefault(); const f = $("#filters"); f.reset(); f.under.value = r.node.path; filesState.offset = 0; showTab("files");
  };
  renderTable($("#exploreTable"), r.children, { maxSize: r.node.size, bulk: $("#exploreBulk"),
    columns: ["name", "size", "bar", "count", "mtime", "mark"] });
}
$$("[data-goto]").forEach((b) => (b.onclick = () => loadExplore({ path: b.dataset.goto }).catch((e) => toast(e.message))));

// ------------------------------------------------------------ files
const filesState = { sort: "size", order: "desc", offset: 0, limit: 200 };
$("#catSelect").innerHTML += CAT_KEYS.map((k) => `<option value="${k}">${catLabel(k)}</option>`).join("");
$("#filters").onsubmit = (e) => { e.preventDefault(); filesState.offset = 0; loadFiles(); };
$("#resetFilters").onclick = () => setTimeout(() => { filesState.offset = 0; loadFiles(); });
async function loadFiles() {
  const params = Object.fromEntries(new FormData($("#filters")));
  $("#filesSummary").textContent = t("f.loading");
  const r = await api("/api/files?" + qs({ ...params, sort: filesState.sort, order: filesState.order, offset: filesState.offset, limit: filesState.limit }));
  $("#filesSummary").textContent = t("f.summary", { n: fmtNum(r.total), size: fmtBytes(r.total_size) });
  renderTable($("#filesTable"), r.items, {
    fullName: false, bulk: $("#filesBulk"), sort: filesState.sort, order: filesState.order,
    columns: ["name", "path", "size", "category", "mtime", "mark"],
    onSort: (c) => { filesState.order = filesState.sort === c && filesState.order === "desc" ? "asc" : "desc"; filesState.sort = c; filesState.offset = 0; loadFiles(); },
  });
  const pages = Math.ceil(r.total / filesState.limit), page = filesState.offset / filesState.limit + 1;
  $("#filesPager").innerHTML = pages > 1 ? `<button ${page <= 1 ? "disabled" : ""} data-p="-1">${t("f.prev")}</button>
    <span class="muted">${t("f.page", { p: page, n: fmtNum(pages) })}</span><button ${page >= pages ? "disabled" : ""} data-p="1">${t("f.next")}</button>` : "";
  $("#filesPager").onclick = (e) => { const b = e.target.closest("[data-p]"); if (b) { filesState.offset += +b.dataset.p * filesState.limit; loadFiles(); } };
}

// ------------------------------------------------------------ suggestions
const openRules = new Set(["d_keep"]);
async function loadSuggest(refresh) {
  $("#suggestInfo").textContent = t("sg.calculating");
  const r = await api("/api/suggestions" + (refresh ? "?refresh=1" : ""));
  $("#suggestInfo").textContent = t("sg.info", { date: fmtDateTime(r.computed_at) });
  const riskLabel = { safe: t("risk.safe"), review: t("risk.review"), protect: t("risk.protect") };
  $("#suggestList").innerHTML = r.rules.map((s) => `<details class="rule" data-id="${s.id}" ${openRules.has(s.id) ? "open" : ""}>
      <summary><span class="tag ${s.risk}">${riskLabel[s.risk]}</span><span class="t">${esc(s.title)}</span>
      <span class="muted">${t("sg.items", { n: fmtNum(s.count) })}</span><span class="sz">${fmtBytes(s.total)}</span></summary>
      <div class="body"><p class="desc">${esc(s.description)}</p>
        <div class="toolbar"><span class="muted">${t("sg.mark_all")}</span>
          <button data-all="keep">${t("bulk.keep")}</button><button data-all="delete">${t("bulk.delete")}</button><button data-all="">${t("sg.clear")}</button>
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
        if (rr.items.length > 20 && !confirm(t("sg.confirm", { action: b.textContent.trim(), n: rr.items.length }))) return;
        setMark(rr.items.map((i) => i.path), m);
      };
    };
    d.ontoggle = () => { d.open ? (openRules.add(d.dataset.id), fill()) : openRules.delete(d.dataset.id); };
    if (d.open) fill();
  }
}
$("#suggestRefresh").onclick = () => loadSuggest(true).catch((e) => toast(e.message));

// ------------------------------------------------------------ D: plan
async function loadPlan() {
  const p = await api("/api/plan?drive=D");
  $("#planSummary").innerHTML = `
    <div class="card"><div class="muted">${t("pl.marked")}</div><div class="big">${fmtBytes(p.total)}</div><div class="muted">${t("pl.top_items", { n: p.items.length })}</div></div>
    <div class="card"><div class="muted">${t("pl.estimate")}</div><div class="big">≈ ${fmtBytes(p.estimate)}</div><div class="muted">${t("pl.estimate_note")}</div></div>
    <div class="card ${p.fits ? "ok" : "warn"}"><div class="muted">${t("pl.free_c")}</div><div class="big">${fmtBytes(p.c_free)}</div>
      <div>${p.fits ? t("pl.fits") : t("pl.nofit")}</div></div>
    <div class="card ${p.lost_total ? "warn" : "ok"}"><div class="muted">${t("pl.lost")}</div><div class="big">${fmtBytes(p.lost_total)}</div><div class="muted">${t("pl.check_below")}</div></div>`;
  const keepRows = p.items.map((i) => ({ ...i, name: i.path, mark: "keep", mark_inherited: false,
    note: (i.missing ? t("pl.missing") : t("pl.compressed", { size: fmtBytes(i.estimate) })) +
      (i.excluded.length ? t("pl.excluded", { n: i.excluded.length, size: fmtBytes(i.excluded.reduce((a, x) => a + x.size, 0)) }) : "") }));
  renderTable($("#planKeep"), keepRows, { fullName: true, columns: ["name", "size", "count", "note", "mark"], empty: t("pl.empty_keep") });
  renderTable($("#planLost"), p.lost, { fullName: true, columns: ["name", "size", "bar", "count", "mtime", "mark"], empty: t("pl.empty_lost") });
}
$("#exportPlan").onclick = async () => {
  try { const r = await api("/api/export", {}); toast(t("pl.saved", { file: r.file })); } catch (e) { toast(e.message); }
};

// ------------------------------------------------------------ start
loadOverview().catch((e) => toast(t("err.prefix") + e.message));

// ------------------------------------------------------------ distribution
async function saveDest(items) {
  await api("/api/destinations", { items });
  await loadDist();
}
async function loadDist() {
  const p = await api("/api/preview-distribution");
  const card = (d) => {
    const b = p.before[d], a = p.after[d], st = p.status[d];
    return `<div class="card ${st === "ok" ? "ok" : "warn"}"><div class="muted">${t("ds.free_after", { d })}</div><div class="big">${fmtBytes(a.free)}</div>
      <div class="muted">${t("ds.now", { free: fmtBytes(b.free), before: fmtBytes(b.used), after: fmtBytes(a.used) })}</div>
      <div>${st === "ok" ? t("ds.fits") : st === "tight" ? t("ds.tight", { margin: fmtBytes(p.margin) }) : t("ds.over")}</div></div>`;
  };
  $("#distSummary").innerHTML = card("C") + card("D") +
    `<div class="card"><div class="muted">${t("ds.moves")}</div><div class="big">${fmtBytes(p.moved_total)}</div><div class="muted">${t("ds.folders", { n: p.items.length })}</div></div>`;
  $("#distWarnings").innerHTML = p.warnings.map((w) => `<div class="tag delete">${esc(w.path)}: ${esc(w.msg)}</div>`).join(" ");
  const rows = p.items.map((i) => `<tr>
    <td title="${esc(i.path)}">${esc(i.path)}</td>
    <td class="num">${i.found ? fmtBytes(i.net) : "—"}</td>
    <td>${i.cross_drive ? "⇄ " : ""}<input class="destInput" data-path="${esc(i.path)}" value="${esc(i.target)}" size="44"></td>
    <td>${esc(i.note)}</td></tr>`).join("");
  $("#distTable").innerHTML = `<tr><th>${t("ds.th_src")}</th><th>${t("ds.th_size")}</th><th>${t("ds.th_dst")}</th><th>${t("ds.th_note")}</th></tr>` +
    (rows || `<tr><td colspan="4" class="muted">${t("ds.none")}</td></tr>`);
  $$(".destInput", $("#distTable")).forEach((inp) => inp.addEventListener("change", () =>
    saveDest([{ path: inp.dataset.path, target: inp.value }]).catch((e) => toast(t("err.prefix") + e.message))));
}
$("#distForm").addEventListener("submit", (e) => {
  e.preventDefault();
  saveDest([{ path: $("#distPath").value, target: $("#distTarget").value, note: $("#distNote").value }])
    .then(() => e.target.reset()).catch((err) => toast(t("err.prefix") + err.message));
});
async function distScript(run) {
  const r = await api("/api/distribution-script", { run });
  $("#distScript").textContent = `${t("ds.saved_in", { path: r.path })}

${r.script}`;
}
$("#distEnsaio").addEventListener("click", () => distScript(false).catch((e) => toast(t("err.prefix") + e.message)));
$("#distReal").addEventListener("click", () => {
  if (confirm(t("ds.confirm"))) distScript(true).catch((e) => toast(t("err.prefix") + e.message));
});
