// Propagraph web view: loads the exported graph into Relate (WebAssembly) and runs
// the same Cypher the CLI uses (queries.json), entirely in the browser.
import init, { RelateDb } from "./vendor/relate/relate.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let db, Q;

// ---- embedder: identical to propagraph/embed.py ----
const DIM = 256;
const STOP = new Set(("a an the and or of to in on for is are was were be been it its this that with as at by " +
  "from they them their we our you your he she his her not no but so if into about will " +
  "would can could has have had do does did just very than then there here what who why how").split(" "));
function fnv1a(text) {
  let h = 0x811c9dc5;
  for (const b of new TextEncoder().encode(text)) { h ^= b; h = Math.imul(h, 0x01000193) >>> 0; }
  return h >>> 0;
}
function tokens(text) {
  const words = (text.toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => !STOP.has(w) && w.length > 2);
  return words.map((w) => {
    for (const suf of ["ing", "ed", "es", "s"]) if (w.endsWith(suf) && w.length - suf.length >= 4) return w.slice(0, -suf.length);
    return w;
  });
}
function embed(text) {
  const v = new Array(DIM).fill(0), t = tokens(text);
  const feats = t.concat(t.slice(1).map((b, i) => t[i] + "_" + b));
  for (const f of feats) { const h = fnv1a(f); v[h % DIM] += ((h >>> 31) & 1 ? -1 : 1) * (f.includes("_") ? 0.5 : 1); }
  const n = Math.sqrt(v.reduce((s, x) => s + x * x, 0)) || 1;
  return v.map((x) => Math.round((x / n) * 1e6) / 1e6);
}

// ---- Relate helpers ----
function run(query, params = null) {
  const res = JSON.parse(db.execute(query, params ? JSON.stringify(params) : null));
  if (res.error) throw new Error(res.error);
  return res.rows;
}
const queryBlock = (name, cypher) =>
  `<details class="query"><summary>Show the Cypher behind this ${esc(name)}</summary><pre>${esc(cypher)}</pre></details>`;
const day = (iso) => String(iso).slice(0, 10);
const when = (iso) => String(iso).slice(0, 16).replace("T", " ");

async function boot() {
  const t0 = performance.now();
  await init();
  db = new RelateDb();
  const [graph, queries] = await Promise.all([fetch("graph.json").then((r) => r.json()), fetch("queries.json").then((r) => r.json())]);
  Q = queries.cypher;
  for (const s of queries.loads.schema) run(s);
  db.begin();
  for (const [key, stmt] of Object.entries(queries.loads.nodes)) run(stmt, { rows: graph.nodes[key] });
  for (const [key, stmt] of Object.entries(queries.loads.rels)) run(stmt, { rows: graph.rels[key] });
  db.commit();
  const nodes = run("MATCH (n) RETURN count(n) AS c")[0].c;
  const rels = run("MATCH ()-[r]->() RETURN count(r) AS c")[0].c;
  const status = $("#status");
  status.textContent = `Relate (WebAssembly) holds ${nodes} nodes and ${rels.toLocaleString()} relationships, loaded in ${Math.round(performance.now() - t0)} ms.`;
  status.classList.add("ok");

  const heads = run(Q.headlines);
  $("#headline").innerHTML = heads.map((h) =>
    `<option value="${esc(h.post_id)}">${esc(h.source)}: "${esc(h.title)}" (${day(h.published)})</option>`).join("");
  $("#headline").value = "post-001";
  const nars = run(Q.narratives);
  $("#narrative").innerHTML = nars.map((n) => `<option value="${esc(n.id)}">${esc(n.summary)}</option>`).join("");
  doTrace();
}

// ---- Trace ----
function chainMap(chain) {
  const W = 832, pad = 56, y = 66, step = (W - 2 * pad) / Math.max(chain.length - 1, 1);
  const color = { anonymous: "var(--src-anonymous)", fringe: "var(--src-fringe)", influencer: "var(--src-influencer)", mainstream: "var(--src-mainstream)" };
  let s = `<svg class="chain-map" viewBox="0 0 ${W} 140" role="img" aria-label="Laundering chain from origin to headline">`;
  s += `<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#6b6b6b"/></marker></defs>`;
  chain.forEach((r, i) => {
    const x = pad + i * step;
    if (i < chain.length - 1) s += `<line x1="${x + 14}" y1="${y}" x2="${x + step - 16}" y2="${y}" stroke="#6b6b6b" stroke-width="1.25" marker-end="url(#arr)"/>`;
    const c = r.hop === 0 ? "var(--origin)" : color[r.source_type];
    s += `<circle cx="${x}" cy="${y}" r="10" fill="${c}"/>`;
    s += `<text x="${x}" y="${y - 22}" text-anchor="middle" font-family="Inter, sans-serif" font-size="12" font-weight="700" fill="#0b0b0b">${r.hop === 0 ? "ORIGIN" : "hop " + r.hop}</text>`;
    s += `<text x="${x}" y="${y + 32}" text-anchor="middle" font-family="Inter, sans-serif" font-size="12" fill="#2a2a2a">${esc(r.source_type)}</text>`;
    s += `<text x="${x}" y="${y + 50}" text-anchor="middle" font-family="Inter, sans-serif" font-size="11.5" fill="#6b6b6b">${day(r.published).slice(5)}</text>`;
  });
  return s + "</svg>";
}

function doTrace() {
  const id = $("#headline").value;
  const out = $("#trace-out");
  try {
    const rows = run(Q.trace, { post_id: id });
    let prev = new Set();
    rows.forEach((r) => { const t = new Set(r.techniques); r.added = r.hop === 0 ? [...t] : [...t].filter((x) => !prev.has(x)); prev = t; });
    const origin = rows[0], top = rows[rows.length - 1];
    const days = Math.round((Date.parse(top.published) - Date.parse(origin.published)) / 864e5);
    let h = `<p class="headline-result">"${esc(top.title)}"</p>`;
    h += `<p class="summary">${esc(top.source)} ran this ${top.hop} hops and ${days} days after the claim first appeared on ${esc(origin.source)}.</p>`;
    h += chainMap(rows);
    [...rows].reverse().forEach((r, i, arr) => {
      const isOrigin = r.hop === 0;
      h += `<article class="hop${isOrigin ? " origin" : ""}"><div class="hop-head">
        <span class="hop-num">${isOrigin ? "Origin" : "Hop " + r.hop}</span>
        <span class="badge ${isOrigin ? "origin" : esc(r.source_type)}">${esc(r.source_type)}</span>
        <span class="hop-source">${esc(r.source)}</span>
        <span class="hop-date">${when(r.published)} &middot; ${Number(r.followers).toLocaleString()} followers</span></div>
        <p><span class="hop-title">${esc(r.title)}.</span> ${esc(r.text)}</p>
        <div class="chips">${r.techniques.map((t) => `<span class="chip${r.added.includes(t) && !isOrigin ? " added" : ""}">${r.added.includes(t) && !isOrigin ? "+ " : ""}${esc(t)}</span>`).join("")}</div>
      </article>`;
      if (i < arr.length - 1) h += `<div class="cites">&darr; cites</div>`;
    });
    h += `<p class="legend">Chips marked + are propaganda techniques (SemEval-2020 labels) added at that hop.</p>`;
    out.innerHTML = h + queryBlock("trace", Q.trace);
  } catch (e) { out.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

// ---- Match ----
function doMatch() {
  const text = $("#match-text").value.trim(), out = $("#match-out");
  if (!text) return;
  try {
    const rows = run(Q.match, { embedding: embed(text), k: 5 });
    const votes = {};
    rows.forEach((r) => { if (r.narrative_id && r.score >= 0.45) (votes[r.narrative_id] ||= []).push(r); });
    const best = Object.values(votes).sort((a, b) => b.length - a.length || b[0].score - a[0].score)[0];
    let h = best
      ? `<div class="verdict"><p class="meta">KNOWN NARRATIVE &middot; ${best.length} of 5 nearest posts</p><p class="headline-result">${esc(best[0].narrative)}</p></div>`
      : `<div class="verdict none"><p class="meta">NO MATCH</p><p class="headline-result">No known narrative matches this text.</p></div>`;
    h += `<table><thead><tr><th>Nearest post</th><th>Source</th><th>Narrative</th><th class="num">Similarity</th></tr></thead><tbody>`;
    rows.forEach((r) => {
      h += `<tr><td>${esc(r.title)}</td><td><span class="badge ${esc(r.source_type)}">${esc(r.source_type)}</span> ${esc(r.source)}</td>
        <td>${esc(r.narrative_id || "none")}</td><td class="num"><span class="scorebar" style="width:${Math.max(0, r.score) * 60}px"></span>${r.score.toFixed(2)}</td></tr>`;
    });
    out.innerHTML = h + "</tbody></table>" + queryBlock("match", Q.match);
  } catch (e) { out.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

// ---- Gaps ----
function doGaps() {
  const id = $("#narrative").value, out = $("#gaps-out");
  try {
    const rows = run(Q.gaps, { narrative_id: id });
    const miss = rows.filter((r) => !r.fact_check_arrived);
    const max = Math.max(...rows.map((r) => r.exposed));
    let h = `<p class="summary">The narrative reached ${rows.length} communities. The fact-check never arrived in ${miss.length} of them, leaving ${miss.reduce((s, r) => s + r.exposed, 0)} exposed accounts without a correction.</p>`;
    h += `<p class="legend"><i style="background:var(--ink)"></i>shared the narrative<i style="background:var(--src-factcheck)"></i>shared the fact-check</p>`;
    rows.forEach((r) => {
      h += `<div class="gap-row"><span class="gap-name">${esc(r.community)}</span>
        <div class="gap-bar" aria-label="${r.exposed} exposed, ${r.reached} reached"><span style="width:${(r.exposed / max) * 100}%"></span><span class="reached" style="width:${(r.reached / max) * 100}%"></span></div>
        <span class="gap-state ${r.fact_check_arrived ? "yes" : "no"}">${r.fact_check_arrived ? `${r.reached} of ${r.exposed} reached` : `Never saw it (${r.exposed} exposed)`}</span></div>`;
    });
    out.innerHTML = h + queryBlock("gap analysis", Q.gaps);
  } catch (e) { out.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

// ---- Rings ----
function doRings() {
  const out = $("#rings-out");
  try {
    const rows = run(Q.rings);
    const created = rows.map((r) => r.created).sort();
    let h = `<p class="summary">${rows.length} accounts boosted posts from 2 or more narratives within 10 minutes of publication. All of them were created between ${esc(created[0])} and ${esc(created[created.length - 1])}, and ${rows.filter((r) => r.communities === 0).length} of them belong to no community.</p>`;
    h += `<table><thead><tr><th>Account</th><th>Created</th><th class="num">Fast boosts</th><th class="num">Narratives</th><th class="num">Communities</th></tr></thead><tbody>`;
    rows.forEach((r) => { h += `<tr><td>${esc(r.account)}</td><td>${esc(r.created)}</td><td class="num">${r.fast_boosts}</td><td class="num">${r.narratives}</td><td class="num">${r.communities}</td></tr>`; });
    out.innerHTML = h + "</tbody></table>" + queryBlock("ring search", Q.rings);
  } catch (e) { out.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

// ---- Cypher console ----
function doCypher() {
  const out = $("#cypher-out");
  try {
    const rows = run($("#cypher-text").value);
    if (!rows.length) { out.innerHTML = `<p class="meta">No rows.</p>`; return; }
    const cols = Object.keys(rows[0]);
    const cell = (v) => esc(typeof v === "object" && v !== null ? JSON.stringify(v).slice(0, 160) : v);
    out.innerHTML = `<table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.slice(0, 100).map((r) =>
      `<tr>${cols.map((c) => `<td>${cell(r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table><p class="meta">${rows.length} rows${rows.length > 100 ? " (first 100 shown)" : ""}</p>`;
  } catch (e) { out.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

// ---- wiring ----
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll(".tabs button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
  document.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== "tab-" + b.dataset.tab));
  if (!db) return;
  if (b.dataset.tab === "gaps" && !$("#gaps-out").innerHTML) doGaps();
  if (b.dataset.tab === "rings" && !$("#rings-out").innerHTML) doRings();
  if (b.dataset.tab === "match" && !$("#match-out").innerHTML) doMatch();
}));
$("#run-trace").addEventListener("click", doTrace);
$("#headline").addEventListener("change", doTrace);
$("#run-match").addEventListener("click", doMatch);
document.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => { $("#match-text").value = b.dataset.example; doMatch(); }));
$("#run-gaps").addEventListener("click", doGaps);
$("#narrative").addEventListener("change", doGaps);
$("#run-rings").addEventListener("click", doRings);
$("#run-cypher").addEventListener("click", doCypher);
boot().catch((e) => { const s = $("#status"); s.textContent = "Could not start Relate: " + e.message; s.classList.add("err"); });
