/* Interesting NPCs quest tracker */
(() => {
  "use strict";
  const DATA = window.QUEST_DATA;
  const Q = new Map(DATA.quests.map(q => [q.id, q]));
  const ITEMS = new Map(DATA.lotd.map(i => [i.id, i]));
  const STORE = "3dnpc-progress-v1";

  // ---------- progress state ----------
  let S = load();
  function load() {
    try { return Object.assign(blank(), JSON.parse(localStorage.getItem(STORE)) || {}); }
    catch { return blank(); }
  }
  function blank() { return { done: {}, steps: {}, cond: {}, lotd: {} }; }
  function save() { localStorage.setItem(STORE, JSON.stringify(S)); }

  const deps = q => [...new Set([...(q.prereqs || []), ...(q.parent ? [q.parent] : [])])].filter(id => Q.has(id));
  const isDone = id => !!S.done[id];
  function status(id) {
    if (isDone(id)) return "done";
    const q = Q.get(id);
    const ticked = (S.steps[id] || []).length + (S.cond[id] || []).length;
    const ready = deps(q).every(isDone);
    if (ticked && ready) return "prog";
    return ready ? "avail" : "locked";
  }
  const STATUS_LABEL = { done: "Completed", prog: "In progress", avail: "Available now", locked: "Locked" };

  // all incomplete ancestors, in a valid doing order
  function pathTo(id) {
    const order = [], seen = new Set();
    (function visit(x) {
      if (seen.has(x)) return; seen.add(x);
      deps(Q.get(x)).forEach(visit);
      if (x !== id && !isDone(x)) order.push(x);
    })(id);
    return order;
  }
  function ancestors(id, acc = new Set()) {
    deps(Q.get(id)).forEach(p => { if (!acc.has(p)) { acc.add(p); ancestors(p, acc); } });
    return acc;
  }
  const dependents = id => DATA.quests.filter(q => deps(q).includes(id)).map(q => q.id);

  // ---------- helpers ----------
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const qlink = id => `<span class="qlink ${isDone(id) ? "done" : ""}" data-q="${esc(id)}">${esc(Q.get(id).title)}</span>`;
  const lotdCount = q => {
    const ids = q.lotd || [];
    return { have: ids.filter(i => S.lotd[i]).length, total: ids.length };
  };
  const where = q => q.start || (q.giver && q.giver.name) || "";

  // ---------- filters ----------
  const filterSel = $("#filter");
  const groups = [...new Set(DATA.quests.flatMap(q => q.groups))].sort();
  const regions = [...new Set(DATA.quests.flatMap(q => q.regions))].sort();
  filterSel.innerHTML += `<optgroup label="Quest lines">${groups.map(g => `<option value="g:${esc(g)}">${esc(g)}</option>`).join("")}</optgroup>`
    + `<optgroup label="Regions">${regions.map(r => `<option value="r:${esc(r)}">${esc(r)}</option>`).join("")}</optgroup>`;

  function matchesFilter(q) {
    const f = filterSel.value;
    if (f.startsWith("g:") && !q.groups.includes(f.slice(2))) return false;
    if (f.startsWith("r:") && !q.regions.includes(f.slice(2))) return false;
    if ($("#hideDone").checked && isDone(q.id)) return false;
    if ($("#lotdOnly").checked && !(q.lotd || []).length) return false;
    return true;
  }
  function matchesSearch(q, term) {
    if (!term) return true;
    const hay = [q.title, q.start, q.locations, q.giver && q.giver.name, q.questId,
      ...(q.npcs || []).map(n => n.name), ...(q.lotd || []).map(i => ITEMS.get(i).name)].join(" ").toLowerCase();
    return hay.includes(term);
  }

  // ---------- graph ----------
  if (window.cytoscapeDagre && cytoscape && !cytoscape.prototype.hasDagre) {
    try { cytoscape.use(window.cytoscapeDagre); } catch (e) { /* already registered */ }
  }
  const COLORS = {
    done: { bg: "#2a4a33", border: "#5f9e6e", text: "#cfe6d3" },
    prog: { bg: "#22344a", border: "#5b8fc7", text: "#dbe8f7" },
    avail: { bg: "#3a321f", border: "#d0ac62", text: "#f3e6c6" },
    locked: { bg: "#202227", border: "#3a3d44", text: "#8d897f" },
  };
  function nodeLabel(q) {
    const l = lotdCount(q);
    return q.title + (l.total ? `\nLoTD ${l.have}/${l.total}` : "");
  }
  const elements = [];
  DATA.quests.forEach(q => elements.push({ data: { id: q.id, label: nodeLabel(q) } }));
  DATA.quests.forEach(q => {
    (q.prereqs || []).forEach(p => Q.has(p) && elements.push({ data: { id: `e:${p}>${q.id}`, source: p, target: q.id, kind: "pre" } }));
    if (q.parent && !(q.prereqs || []).includes(q.parent))
      elements.push({ data: { id: `c:${q.parent}>${q.id}`, source: q.parent, target: q.id, kind: "chain" } });
  });

  const cy = cytoscape({
    container: $("#cy"), elements, wheelSensitivity: 0.25, minZoom: 0.15, maxZoom: 2.5,
    style: [
      { selector: "node", style: {
          shape: "round-rectangle", width: 190, height: "label", padding: "10px",
          label: "data(label)", "text-wrap": "wrap", "text-max-width": 175, "text-valign": "center", "text-halign": "center",
          "font-size": 13, "font-family": "system-ui, Segoe UI, sans-serif", "line-height": 1.25,
          "background-color": "data(bg)", "border-color": "data(border)", "border-width": 2, color: "data(text)",
      } },
      { selector: "node.avail", style: { "border-width": 3, "font-weight": 600 } },
      { selector: "node:selected", style: { "border-color": "#ffffff", "border-width": 3 } },
      { selector: "edge", style: {
          width: 2, "line-color": "#6e695d", "target-arrow-color": "#6e695d", "target-arrow-shape": "triangle",
          "curve-style": "bezier", "arrow-scale": 1.1,
      } },
      { selector: "edge[kind = 'chain']", style: { "line-style": "dashed", "line-color": "#8a7bc0", "target-arrow-color": "#8a7bc0" } },
      { selector: "edge.done", style: { "line-color": "#3f6b4a", "target-arrow-color": "#3f6b4a" } },
      { selector: ".faded", style: { opacity: 0.12 } },
      { selector: ".hidden", style: { display: "none" } },
      { selector: "node.path", style: { "border-color": "#ffffff", "border-style": "dashed", "border-width": 2 } },
      { selector: "edge.path", style: { width: 3.5, "line-color": "#d0ac62", "target-arrow-color": "#d0ac62", opacity: 1 } },
      { selector: "node.hit", style: { "underlay-color": "#d0ac62", "underlay-opacity": 0.35, "underlay-padding": 8 } },
    ],
  });

  function paintNodes() {
    cy.batch(() => {
      cy.nodes().forEach(n => {
        const q = Q.get(n.id()), st = status(q.id), c = COLORS[st];
        n.data({ bg: c.bg, border: c.border, text: c.text, label: nodeLabel(q) });
        n.removeClass("done prog avail locked").addClass(st);
      });
      cy.edges().forEach(e => e.toggleClass("done", isDone(e.source().id())));
    });
  }

  function layout() {
    const visible = cy.nodes().not(".hidden");
    const linked = visible.filter(n => n.connectedEdges().not(".hidden").length > 0);
    const lone = visible.difference(linked);
    const linkedEls = linked.union(linked.connectedEdges().not(".hidden"));
    if (linked.length) {
      linkedEls.layout({ name: "dagre", rankDir: "LR", nodeSep: 18, rankSep: 90, edgeSep: 10, animate: false, fit: false }).run();
    }
    const bb = linked.length ? linked.boundingBox() : { x1: 0, y2: -80, w: 1400 };
    if (lone.length) {
      // standalone quests: grid below the chains, sorted by status then title
      const order = { avail: 0, prog: 1, locked: 2, done: 3 };
      const arr = lone.toArray().sort((a, b) => order[status(a.id())] - order[status(b.id())] || a.data("label").localeCompare(b.data("label")));
      const cols = Math.max(4, Math.floor(Math.max(bb.w, 1200) / 215));
      arr.forEach((n, i) => n.position({ x: bb.x1 + 95 + (i % cols) * 215, y: bb.y2 + 140 + Math.floor(i / cols) * 95 }));
    }
    cy.fit(visible, 40);
  }

  function applyFilters() {
    const term = $("#search").value.trim().toLowerCase();
    cy.batch(() => {
      cy.nodes().forEach(n => n.toggleClass("hidden", !matchesFilter(Q.get(n.id()))));
      cy.nodes().forEach(n => n.toggleClass("hit", !!term && !n.hasClass("hidden") && matchesSearch(Q.get(n.id()), term)));
    });
    layout();
    renderNext(); renderMuseum();
  }

  // focus: highlight full prerequisite chain of selected quest
  function focus(id) {
    cy.elements().removeClass("faded path");
    if (!id) return;
    const anc = ancestors(id);
    const keep = new Set([id, ...anc, ...dependents(id)]);
    cy.nodes().forEach(n => { if (!keep.has(n.id())) n.addClass("faded"); });
    cy.edges().forEach(e => {
      const s = e.source().id(), t = e.target().id();
      if ((anc.has(s) || s === id) && (anc.has(t) || t === id)) e.addClass("path");
      else if (!(s === id && keep.has(t))) e.addClass("faded");
    });
    anc.forEach(a => { if (!isDone(a)) cy.$id(a).addClass("path"); });
  }

  cy.on("tap", "node", e => openQuest(e.target.id(), false));
  cy.on("tap", e => { if (e.target === cy) closePanel(); });

  // ---------- side panel ----------
  let current = null;
  function openQuest(id, center = true) {
    current = id;
    history.replaceState(null, "", "#q=" + encodeURIComponent(id));
    $("#panel").hidden = false;
    renderPanel();
    if ($("#view-graph").classList.contains("on")) {
      cy.$(":selected").unselect(); cy.$id(id).select();
      focus(id);
      if (center && !cy.$id(id).hasClass("hidden")) cy.animate({ center: { eles: cy.$id(id) }, zoom: Math.max(cy.zoom(), 0.8), duration: 300 });
    }
    setTimeout(() => cy.resize(), 0);
  }
  function closePanel() {
    current = null; $("#panel").hidden = true;
    history.replaceState(null, "", location.pathname + location.search); focus(null); cy.$(":selected").unselect();
    setTimeout(() => cy.resize(), 0);
  }
  $("#closePanel").onclick = closePanel;

  function checkRow(kind, id, idx, text, on) {
    return `<label class="check ${on ? "on" : ""}"><input type="checkbox" data-kind="${kind}" data-id="${esc(id)}" data-idx="${idx}" ${on ? "checked" : ""}><span>${esc(text)}</span></label>`;
  }

  function renderPanel() {
    if (!current) return;
    const q = Q.get(current), st = status(q.id);
    const path = pathTo(q.id);
    const steps = q.steps || [], doneSteps = new Set(S.steps[q.id] || []);
    const nSteps = steps.filter(s => s.k !== "h").length;
    const fact = (k, v) => v && !/^none$/i.test(String(v).trim()) ? `<dt>${k}</dt><dd>${v}</dd>` : "";
    const giver = q.giver ? (q.giver.url ? `<a href="${esc(q.giver.url)}" target="_blank" rel="noopener">${esc(q.giver.name)}</a>` : esc(q.giver.name)) : "";
    const npcs = (q.npcs || []).map(n => n.url ? `<a href="${esc(n.url)}" target="_blank" rel="noopener">${esc(n.name)}</a>` : esc(n.name)).join(", ");
    const next = dependents(q.id);
    let h = `<h2>${esc(q.title)}</h2>
      <div class="tags"><span class="tag st-${st}">${STATUS_LABEL[st]}</span>
        ${q.groups.map(g => `<span class="tag">${esc(g)}</span>`).join("")}
        ${q.regions.map(r => `<span class="tag">${esc(r)}</span>`).join("")}</div>
      <label class="donebox ${isDone(q.id) ? "on" : ""}"><input type="checkbox" data-kind="done" data-id="${esc(q.id)}" ${isDone(q.id) ? "checked" : ""}> Quest completed</label>`;

    if (path.length) {
      h += `<h3>Do these first <small>${path.length} quest${path.length > 1 ? "s" : ""}, in order</small></h3><ol class="path">${path.map(p => `<li>${qlink(p)}</li>`).join("")}</ol>`;
    }
    h += `<h3>Where to go</h3><dl class="facts">
      ${fact("Start", esc(q.start))}${fact("Quest giver", giver)}${fact("Locations", esc(q.locations))}
      ${fact("Enemies", esc(q.enemy))}${fact("Reward", esc(q.reward))}${fact("Quest ID", esc(q.questId))}
      ${fact("NPCs", npcs)}</dl>`;

    const pre = deps(q);
    if (pre.length || (q.conditions || []).length) {
      const cdone = new Set(S.cond[q.id] || []);
      h += `<h3>Requirements</h3>`;
      h += pre.map(p => `<div class="check">${isDone(p) ? "✅" : "⬜"} <span>Complete ${qlink(p)}</span></div>`).join("");
      h += (q.conditions || []).map((c, i) => checkRow("cond", q.id, i, c, cdone.has(i))).join("");
    }

    if ((q.lotd || []).length) {
      h += `<h3>LoTD museum items <small>${lotdCount(q).have}/${q.lotd.length}</small></h3>`;
      h += q.lotd.map(iid => { const it = ITEMS.get(iid); return `<div class="item">${checkRow("lotd", iid, 0, it.name, !!S.lotd[iid])}${it.acq ? `<div class="acq">${esc(it.acq)}</div>` : ""}</div>`; }).join("");
    }

    if (next.length) h += `<h3>Unlocks</h3><div>${next.map(qlink).join(" · ")}</div>`;

    h += `<h3>Walkthrough <small>${doneSteps.size}/${nSteps} steps</small></h3>`;
    if (!steps.length) h += `<p class="note">No walkthrough on the wiki for this quest.</p>`;
    h += `<div class="steps">${steps.map((s, i) => s.k === "h" ? `<div class="h">${esc(s.t)}</div>` : checkRow("step", q.id, i, s.t, doneSteps.has(i))).join("")}</div>`;
    if (q.url) h += `<p class="note" style="margin-top:16px">Source: <a href="${esc(q.url)}" target="_blank" rel="noopener">3dnpc.com wiki</a></p>`;
    $("#panelBody").innerHTML = h;
  }

  // ---------- event delegation for checkboxes & quest links ----------
  document.addEventListener("change", e => {
    const t = e.target;
    if (!t.dataset || !t.dataset.kind) return;
    const { kind, id } = t.dataset, idx = +t.dataset.idx;
    if (kind === "done") { if (t.checked) S.done[id] = true; else delete S.done[id]; }
    if (kind === "step" || kind === "cond") {
      const bag = kind === "step" ? S.steps : S.cond;
      const set = new Set(bag[id] || []);
      t.checked ? set.add(idx) : set.delete(idx);
      if (set.size) bag[id] = [...set]; else delete bag[id];
    }
    if (kind === "lotd") { if (t.checked) S.lotd[id] = true; else delete S.lotd[id]; }
    save(); refresh();
  });
  document.addEventListener("click", e => {
    const l = e.target.closest("[data-q]");
    if (l) { e.preventDefault(); openQuest(l.dataset.q); }
  });

  // ---------- Next Up ----------
  function card(q) {
    const l = lotdCount(q), st = status(q.id);
    const conds = (q.conditions || []).filter((c, i) => !(S.cond[q.id] || []).includes(i));
    return `<div class="card" data-q="${esc(q.id)}"><b>${esc(q.title)}</b>
      <div class="where">📍 ${esc(where(q)) || "—"}</div>
      ${conds.length ? `<div class="cond">Needs: ${conds.map(esc).join(" · ")}</div>` : ""}
      <div class="meta"><span class="tag st-${st}">${STATUS_LABEL[st]}</span>${l.total ? `<span class="tag">⚱ ${l.have}/${l.total}</span>` : ""}
      ${q.groups.map(g => `<span class="tag">${esc(g)}</span>`).join("")}</div></div>`;
  }
  function renderNext() {
    const term = $("#search").value.trim().toLowerCase();
    const avail = DATA.quests.filter(q => !isDone(q.id) && status(q.id) !== "locked" && matchesFilter(q) && matchesSearch(q, term));
    $("#nextCount").textContent = DATA.quests.filter(q => !isDone(q.id) && status(q.id) !== "locked").length || "";
    if (!avail.length) { $("#nextList").innerHTML = `<div class="empty">Nothing available with these filters. 🎉</div>`; return; }
    const by = {};
    avail.forEach(q => { const k = q.regions[0] || "Anywhere / various"; (by[k] = by[k] || []).push(q); });
    const unlockScore = id => DATA.quests.filter(x => ancestors(x.id).has(id)).length;
    $("#nextList").innerHTML = `<p class="note">Quests whose prerequisite quests are all done. Text requirements (talk to X, be at an inn…) are listed on each card. Within a region, quests that unlock the most come first.</p>`
      + Object.keys(by).sort().map(k => `<h2>${esc(k)}</h2><div class="cards">${by[k].sort((a, b) => (status(a.id) === "prog" ? -1 : 0) - (status(b.id) === "prog" ? -1 : 0) || unlockScore(b.id) - unlockScore(a.id) || a.title.localeCompare(b.title)).map(card).join("")}</div>`).join("");
  }

  // ---------- Museum ----------
  function renderMuseum() {
    const term = $("#search").value.trim().toLowerCase();
    const items = DATA.lotd.filter(i => !term || (i.name + " " + i.acq + " " + i.quests.map(id => Q.get(id).title).join(" ")).toLowerCase().includes(term));
    const have = DATA.lotd.filter(i => S.lotd[i.id]).length;
    $("#museumCount").textContent = `${have}/${DATA.lotd.length}`;
    const row = i => `<div class="museum-row"><div>${checkRow("lotd", i.id, 0, i.name, !!S.lotd[i.id])}${i.acq ? `<div class="acq">${esc(i.acq)}</div>` : ""}</div>
      <div class="qs">${i.quests.map(qlink).join("<br>")}${i.wiki ? `<br><a href="${esc(i.wiki)}" target="_blank" rel="noopener">wiki ↗</a>` : ""}</div></div>`;
    const quest = items.filter(i => i.quests.length), world = items.filter(i => !i.quests.length);
    const bySec = {};
    quest.forEach(i => (bySec[i.section] = bySec[i.section] || []).push(i));
    $("#museumList").innerHTML = `<p class="note">Interesting NPCs Room, Hall of Oddities (Legacy of the Dragonborn). ${have} of ${DATA.lotd.length} displayed.</p>`
      + Object.entries(bySec).map(([s, arr]) => `<h2>${esc(s)} — from quests</h2>${arr.map(row).join("")}`).join("")
      + (world.length ? `<h2>Found in the world / pickpocket / crafted</h2>${world.map(row).join("")}` : "");
  }

  // ---------- header progress ----------
  function renderProgress() {
    const n = DATA.quests.length, d = DATA.quests.filter(q => isDone(q.id)).length;
    $("#progBar").style.width = (100 * d / n) + "%";
    const li = DATA.lotd.filter(i => S.lotd[i.id]).length;
    $("#progText").textContent = `${d}/${n} quests · ${li}/${DATA.lotd.length} museum items`;
  }

  function refresh() {
    paintNodes(); renderProgress(); renderNext(); renderMuseum();
    if (current) { renderPanel(); focus(current); }
    if ($("#hideDone").checked) applyFilters();
  }

  // ---------- tabs & controls ----------
  document.querySelectorAll("#tabs button").forEach(b => b.onclick = () => {
    document.querySelectorAll("#tabs button").forEach(x => x.classList.toggle("on", x === b));
    document.querySelectorAll(".view").forEach(v => v.classList.toggle("on", v.id === "view-" + b.dataset.tab));
    if (b.dataset.tab === "graph") { cy.resize(); if (current) focus(current); }
  });
  let searchTimer;
  $("#search").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(applyFilters, 150); });
  $("#search").addEventListener("keydown", e => {
    if (e.key !== "Enter") return;
    const hit = cy.nodes(".hit").first();
    if (hit.length) openQuest(hit.id());
  });
  ["#filter", "#hideDone", "#lotdOnly"].forEach(s => $(s).addEventListener("change", applyFilters));
  $("#fitBtn").onclick = () => cy.fit(cy.nodes().not(".hidden"), 40);

  $("#menuBtn").onclick = () => { $("#menu").hidden = !$("#menu").hidden; };
  document.addEventListener("click", e => { if (!e.target.closest(".tools")) $("#menu").hidden = true; });
  $("#exportBtn").onclick = () => {
    const blob = new Blob([JSON.stringify(S, null, 1)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = `3dnpc-progress-${new Date().toISOString().slice(0, 10)}.json`; a.click();
    URL.revokeObjectURL(a.href);
  };
  $("#importBtn").onclick = () => $("#importFile").click();
  $("#importFile").onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    try { S = Object.assign(blank(), JSON.parse(await f.text())); save(); refresh(); applyFilters(); }
    catch { alert("That file is not a valid progress export."); }
    e.target.value = "";
  };
  $("#resetBtn").onclick = () => {
    if (!confirm("Reset ALL quest, step and museum progress?")) return;
    S = blank(); save(); refresh(); applyFilters();
  };

  // ---------- go ----------
  paintNodes(); renderProgress(); applyFilters();
  const m = location.hash.match(/^#q=(.+)$/);
  if (m && Q.has(decodeURIComponent(m[1]))) openQuest(decodeURIComponent(m[1]));
  window.addEventListener("resize", () => cy.resize());
})();
