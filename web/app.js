// The Propagraph web edition: loads the exported graph into Relate (WebAssembly) and runs
// the same Cypher the CLI uses (queries.json), entirely in the browser.
import init, { RelateDb } from "./vendor/relate/relate.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let db, Q, QL;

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
const queryBlock = (cypher) => `<details class="query"><summary>The Cypher behind this story</summary><pre>${esc(cypher)}</pre></details>`;
const day = (iso) => String(iso).slice(0, 10);
const longDate = (iso) => new Date(String(iso).slice(0, 19) + "Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const time = (iso) => String(iso).slice(11, 16);
const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
const word = (n) => WORDS[n] ?? String(n);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const ORIGIN_PHRASE = { anonymous: "an Anonymous Blog", fringe: "a Fringe Site", influencer: "an Influencer", mainstream: "the Mainstream" };
const COLORS = { anonymous: "#4a4a4a", fringe: "#9a5b13", influencer: "#6b3fa0", mainstream: "#1f4e8c", origin: "#a4161a",
  reached: "#2f6b3a", missed: "#161513", ring: "#c48a8a", ink: "#161513" };

function fail(out, e) { out.innerHTML = `<p class="error">${esc(e.message)}</p>`; }

async function boot() {
  const t0 = performance.now();
  $("#today").textContent = new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  await init();
  db = new RelateDb();
  const [graph, queries] = await Promise.all([fetch("graph.json").then((r) => r.json()), fetch("queries.json").then((r) => r.json())]);
  Q = queries.cypher;
  QL = queries.live;
  for (const s of queries.loads.schema) run(s);
  db.begin();
  for (const [key, stmt] of Object.entries(queries.loads.nodes)) run(stmt, { rows: graph.nodes[key] });
  for (const [key, stmt] of Object.entries(queries.loads.rels)) run(stmt, { rows: graph.rels[key] });
  db.commit();
  const nodes = run("MATCH (n) RETURN count(n) AS c")[0].c;
  const rels = run("MATCH ()-[r]->() RETURN count(r) AS c")[0].c;
  $("#status").textContent = `This edition was set by Relate in your browser: ${nodes} nodes and ${rels.toLocaleString()} relationships, loaded in ${Math.round(performance.now() - t0)} ms.`;

  const heads = run(Q.headlines);
  $("#headline").innerHTML = heads.map((h) =>
    `<option value="${esc(h.post_id)}">${esc(h.source)}: "${esc(h.title)}" (${day(h.published)})</option>`).join("");
  $("#headline").value = "post-001";
  const nars = run(Q.narratives);
  const opts = nars.map((n) => `<option value="${esc(n.id)}">${esc(n.summary)}</option>`).join("");
  $("#narrative").innerHTML = opts;
  $("#net-narrative").innerHTML = opts;
  doTrace();
}

// ---- Front page: trace ----
function routeMap(chain) {
  const W = 1040, pad = 70, y = 58, step = (W - 2 * pad) / Math.max(chain.length - 1, 1);
  let s = `<svg viewBox="0 0 ${W} 128" role="img" aria-label="The route from origin to headline">`;
  s += `<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="${COLORS.ink}"/></marker></defs>`;
  chain.forEach((r, i) => {
    const x = pad + i * step, c = r.hop === 0 ? COLORS.origin : COLORS[r.source_type];
    if (i < chain.length - 1) s += `<line x1="${x + 16}" y1="${y}" x2="${x + step - 18}" y2="${y}" stroke="${COLORS.ink}" stroke-width="1.25" stroke-dasharray="${r.hop === 0 ? "0" : "0"}" marker-end="url(#arr)"/>`;
    s += `<circle cx="${x}" cy="${y}" r="11" fill="${c}"/>`;
    s += `<text x="${x}" y="${y - 24}" text-anchor="middle" font-family="Libre Franklin, Arial" font-size="12" font-weight="800" letter-spacing="1.2" fill="${r.hop === 0 ? COLORS.origin : COLORS.ink}">${r.hop === 0 ? "ORIGIN" : "HOP " + r.hop}</text>`;
    s += `<text x="${x}" y="${y + 32}" text-anchor="middle" font-family="Libre Caslon Text, Georgia" font-size="13" font-style="italic" fill="${COLORS.ink}">${esc(r.source_type)}</text>`;
    s += `<text x="${x}" y="${y + 50}" text-anchor="middle" font-family="Libre Franklin, Arial" font-size="11.5" fill="#5f5a52">${esc(longDate(r.published).replace(/ \d{4}$/, ""))}</text>`;
  });
  return s + "</svg>";
}

function traceRows(id) {
  const rows = run(Q.trace, { post_id: id });
  let prev = new Set();
  rows.forEach((r) => { const t = new Set(r.techniques); r.added = r.hop === 0 ? [...t] : [...t].filter((x) => !prev.has(x)); prev = t; });
  return rows;
}

function doTrace() {
  const out = $("#trace-out");
  try {
    const rows = traceRows($("#headline").value);
    if (!rows.length) { out.innerHTML = `<p class="error">No chain found.</p>`; return; }
    const origin = rows[0], top = rows[rows.length - 1];
    const days = Math.round((Date.parse(top.published) - Date.parse(origin.published)) / 864e5);
    const techs = new Set(rows.flatMap((r) => r.techniques));
    let h = `<p class="kicker">Investigation &middot; The laundering of a claim</p>`;
    h += `<h2 class="headline">From ${ORIGIN_PHRASE[origin.source_type] ?? "Nowhere"} to ${esc(top.source)} in ${cap(word(days))} Days</h2>`;
    h += `<p class="deck">How "${esc(top.title)}" travelled ${word(top.hop)} hops through ${word(new Set(rows.map((r) => r.source)).size)} outlets, picking up ${word(techs.size)} propaganda techniques on the way to the national news.</p>`;
    h += `<p class="byline"><span>By the Propagraph Desk</span><span>${esc(longDate(top.published))}</span><span>Sources traced: ${rows.length}</span></p>`;
    h += `<div class="route">${routeMap(rows)}</div>`;
    h += `<p class="route-caption">The route. Each arrow is a <code>CITES</code> link stored in the graph; red marks the post that cites nothing, where the claim began.</p>`;
    h += `<div class="columns">`;
    h += `<p class="dropcap">On ${esc(longDate(origin.published))}, a post appeared on ${esc(origin.source)}, a source with ${Number(origin.followers).toLocaleString()} followers. It cited no one. ${word(days) === "no" ? "The same day" : cap(word(days)) + " days later"}, ${esc(top.source)}, with ${Number(top.followers).toLocaleString()} followers, carried the same claim to the nation.</p>`;
    h += `<p>Between them stand ${word(top.hop - 1)} intermediaries. Each rewrote the claim and cited the one before, so every version looked like it had a source. Below, the chain is printed from the newest link back to the first.</p>`;
    const fear = rows.find((r) => r.hop > 0 && r.added.length);
    if (fear) h += `<p class="pull">"${esc(fear.added[0])}" entered the story at hop ${fear.hop}, on ${esc(fear.source)}.</p>`;
    [...rows].reverse().forEach((r) => {
      const isO = r.hop === 0;
      const kept = r.techniques.filter((t) => !r.added.includes(t));
      h += `<article class="dispatch${isO ? " origin" : ""}">
        <p class="hop">${isO ? "The origin" : "Hop " + r.hop}<span class="tag ${isO ? "origin" : esc(r.source_type)}">${esc(r.source_type)}</span></p>
        <h3>${esc(r.source)}</h3>
        <p class="when">${esc(longDate(r.published))}, ${time(r.published)} &middot; ${Number(r.followers).toLocaleString()} followers</p>
        <p class="quote">"${esc(r.title)}." ${esc(r.text)}</p>
        ${r.added.length ? `<p class="added">${isO ? "Opens with" : "Adds"}: ${r.added.map((t) => `<span>${esc(t)}</span>`).join(", ")}</p>` : ""}
        ${!isO && kept.length ? `<p class="kept">Keeps: ${kept.map(esc).join(", ")}</p>` : ""}
      </article>`;
    });
    h += `</div>`;
    h += `<div class="box"><p class="kicker">How to read this</p><p>Technique labels come from the SemEval-2020 propaganda research benchmark. They describe the framing of each post, not the intent of its author.</p></div>`;
    out.innerHTML = h + queryBlock(Q.trace);
  } catch (e) { fail(out, e); }
}

// ---- The Network: 3D ----
let graph3d = null;
function doNetwork() {
  const el = $("#net-3d"), out = $("#net-out");
  if (typeof ForceGraph3D === "undefined") { fail(out, new Error("3D library failed to load.")); return; }
  try {
    const nid = $("#net-narrative").value, showRing = $("#net-ring").checked;
    const posts = run(Q.network_posts, { narrative_id: nid });
    const cites = run(Q.network_cites, { narrative_id: nid });
    const shares = run(Q.network_communities, { narrative_id: nid });
    const ring = showRing ? run(Q.network_ring, { narrative_id: nid }) : [];
    const gaps = run(Q.gaps, { narrative_id: nid });
    const reached = new Map(gaps.map((g) => [g.community, g.fact_check_arrived]));
    const headline = posts.filter((p) => p.source_type === "mainstream").sort((a, b) => a.id === "post-001" ? -1 : b.id === "post-001" ? 1 : b.published.localeCompare(a.published))[0];
    const path = headline ? traceRows(headline.id) : [];
    const onPath = new Set(path.map((r) => r.post_id));
    const originId = path[0]?.post_id;

    const nodes = posts.map((p) => ({ id: p.id, kind: "post", type: p.source_type, title: p.title, source: p.source, published: p.published,
      path: onPath.has(p.id), origin: p.id === originId }));
    const comms = new Map();
    shares.forEach((s) => comms.set(s.community, s.name));
    comms.forEach((name, id) => nodes.push({ id: "c:" + id, kind: "community", name, reached: reached.get(name) }));
    const ringIds = new Map();
    ring.forEach((r) => ringIds.set(r.account, r.handle));
    ringIds.forEach((handle, id) => nodes.push({ id: "a:" + id, kind: "ring", handle }));

    const links = cites.map((c) => ({ source: c.source, target: c.target, kind: "cites", path: onPath.has(c.source) && onPath.has(c.target) }));
    shares.forEach((s) => links.push({ source: "c:" + s.community, target: s.post, kind: "shared", value: s.shares }));
    ring.forEach((r) => links.push({ source: "a:" + r.account, target: r.post, kind: "amp" }));

    const nodeColor = (n) => n.kind === "community" ? (n.reached ? COLORS.reached : COLORS.missed)
      : n.kind === "ring" ? COLORS.ring : n.origin ? COLORS.origin : COLORS[n.type];
    const label = (n) => n.kind === "post" ? `<b>${esc(n.source)}</b> (${esc(n.type)})<br>${esc(n.title)}<br>${esc(day(n.published))}`
      : n.kind === "community" ? `<b>${esc(n.name)}</b><br>${n.reached ? "Fact-check arrived" : "Never saw the fact-check"}`
      : `<b>${esc(n.handle)}</b><br>Boosted within 10 minutes`;

    if (!graph3d) {
      graph3d = ForceGraph3D({ controlType: "orbit" })(el)
        .backgroundColor("#f5f0e6")
        .showNavInfo(false)
        .cooldownTicks(140)
        .warmupTicks(40)
        .nodeRelSize(4)
        .nodeOpacity(0.95)
        .linkOpacity(0.55)
        .linkDirectionalArrowRelPos(1)
        .linkDirectionalParticleSpeed(0.006)
        .linkDirectionalParticleWidth(2.6)
        .linkDirectionalParticleColor(() => COLORS.origin)
        .onNodeClick((n) => {
          const d = 90, r = 1 + d / Math.hypot(n.x, n.y, n.z);
          graph3d.cameraPosition({ x: n.x * r, y: n.y * r, z: n.z * r }, n, 900);
          $("#net-caption").innerHTML = n.kind === "post"
            ? `<b>${esc(n.source)}</b>, ${esc(n.type)}, ${esc(longDate(n.published))}: "${esc(n.title)}".${n.origin ? " This is where the claim began." : n.path ? " This post is on the laundering path." : ""}`
            : n.kind === "community" ? `<b>${esc(n.name)}</b>: members shared the narrative. ${n.reached ? "The fact-check reached them too." : "The fact-check never reached them."}`
            : `<b>${esc(n.handle)}</b> boosted posts in this narrative within ten minutes of publication, and belongs to no community.`;
        });
      window.addEventListener("resize", () => graph3d && graph3d.width(el.clientWidth));
    }
    graph3d.width(el.clientWidth).height(el.clientHeight)
      .nodeColor(nodeColor)
      .nodeVal((n) => n.kind === "community" ? 6 : n.kind === "ring" ? 0.6 : n.origin ? 10 : n.path ? 5 : 1)
      .nodeLabel(label)
      .linkColor((l) => l.path ? COLORS.origin : l.kind === "cites" ? "#5f5a52" : l.kind === "amp" ? "#e6d3cf" : "#d6cdbb")
      .linkWidth((l) => l.path ? 3 : l.kind === "cites" ? 0.6 : 0)
      .linkDirectionalArrowLength((l) => l.kind === "cites" ? 3.5 : 0)
      .linkDirectionalArrowColor((l) => l.path ? COLORS.origin : COLORS.ink)
      .linkDirectionalParticles((l) => l.path ? 4 : 0)
      .graphData({ nodes, links });
    graph3d.d3Force("link").distance((l) => l.kind === "cites" ? 30 : l.kind === "amp" ? 60 : 50);
    clearTimeout(doNetwork.fit);
    doNetwork.fit = setTimeout(() => graph3d.zoomToFit(700, 20), 1800);

    const missed = gaps.filter((g) => !g.fact_check_arrived).length;
    const parts = [`${posts.length} posts`, `${cites.length} citations`, `${comms.size} communities`].concat(showRing ? [`${ringIds.size} amplifier accounts`] : []);
    $("#net-caption").innerHTML = `This plate holds ${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}. The red thread is the laundering path behind ${esc(headline?.source ?? "the headline")}; the ${word(missed)} black ${missed === 1 ? "sphere is a community" : "spheres are communities"} that never saw the fact-check; the green ones did.`;
    out.innerHTML = queryBlock([Q.network_posts, Q.network_cites, Q.network_communities, Q.network_ring].join("\n\n"));
  } catch (e) { fail(out, e); }
}

// ---- Claim check ----
function doMatch() {
  const text = $("#match-text").value.trim(), out = $("#match-out");
  if (!text) return;
  try {
    const rows = run(Q.match, { embedding: embed(text), k: 5 });
    const votes = {};
    rows.forEach((r) => { if (r.narrative_id && r.score >= 0.45) (votes[r.narrative_id] ||= []).push(r); });
    const best = Object.values(votes).sort((a, b) => b.length - a.length || b[0].score - a[0].score)[0];
    let h = best
      ? `<span class="stamp">Known narrative</span><h3 class="headline small">${esc(best[0].narrative)}</h3><p class="deck">${cap(word(best.length))} of the five nearest posts on file carry this narrative. Closest similarity: ${best[0].score.toFixed(2)}.</p>`
      : `<span class="stamp clear">No match on file</span><h3 class="headline small">No known narrative matches this text.</h3>`;
    h += `<table><thead><tr><th>Nearest post</th><th>Source</th><th>Narrative</th><th class="num">Similarity</th></tr></thead><tbody>`;
    rows.forEach((r) => {
      h += `<tr><td>${esc(r.title)}</td><td><span class="tag ${esc(r.source_type)}">${esc(r.source_type)}</span> ${esc(r.source)}</td>
        <td>${esc(r.narrative_id || "none")}</td><td class="num"><span class="scorebar" style="width:${Math.max(0, r.score) * 60}px"></span>${r.score.toFixed(2)}</td></tr>`;
    });
    out.innerHTML = h + "</tbody></table>" + queryBlock(Q.match);
  } catch (e) { fail(out, e); }
}

// ---- Corrections ----
function doGaps() {
  const out = $("#gaps-out");
  try {
    const nid = $("#narrative").value;
    const rows = run(Q.gaps, { narrative_id: nid });
    const miss = rows.filter((r) => !r.fact_check_arrived);
    const max = Math.max(...rows.map((r) => r.exposed));
    let h = `<p class="kicker">Corrections</p>`;
    h += `<h2 class="headline">The Fact-Check That Never Arrived in ${cap(word(miss.length))} Communities</h2>`;
    h += `<p class="deck">The narrative reached ${word(rows.length)} communities. In ${word(miss.length)} of them, no member ever shared the fact-check, leaving ${miss.reduce((s, r) => s + r.exposed, 0)} exposed accounts without a correction.</p>`;
    h += `<p class="legend"><i style="background:var(--ink)"></i>members who shared the narrative<i style="background:var(--factcheck)"></i>members who shared the fact-check</p>`;
    rows.forEach((r) => {
      h += `<div class="ledger-row"><span class="ledger-name">${esc(r.community)}</span>
        <div class="ledger-bar" aria-label="${r.exposed} exposed, ${r.reached} reached"><span style="width:${(r.exposed / max) * 100}%"></span><span class="reached" style="width:${(r.reached / max) * 100}%"></span></div>
        <span class="ledger-state ${r.fact_check_arrived ? "yes" : "no"}">${r.fact_check_arrived ? `Reached ${r.reached} of ${r.exposed}` : `Never saw it &middot; ${r.exposed} exposed`}</span></div>`;
    });
    out.innerHTML = h + queryBlock(Q.gaps);
  } catch (e) { fail(out, e); }
}

// ---- Amplifiers ----
function doRings() {
  const out = $("#rings-out");
  try {
    const rows = run(Q.rings);
    const created = rows.map((r) => r.created).sort();
    const loners = rows.filter((r) => r.communities === 0).length;
    let h = `<p class="kicker">The Amplifiers</p>`;
    h += `<h2 class="headline">${rows.length} Accounts, One Week, Every Narrative</h2>`;
    h += `<p class="deck">These accounts boosted posts from two or more narratives within ten minutes of publication. All were created between ${esc(longDate(created[0]))} and ${esc(longDate(created[created.length - 1]))}, and ${word(loners)} of them belong to no community.</p>`;
    h += `<p class="byline"><span>A pattern, not a verdict</span><span>A human reviews every account</span></p>`;
    h += `<div class="classifieds">`;
    rows.forEach((r) => { h += `<div class="ad"><b>${esc(r.account)}</b>Opened ${esc(longDate(r.created))}. ${r.fast_boosts} fast boosts across ${r.narratives} narratives. Communities: ${r.communities}.</div>`; });
    out.innerHTML = h + "</div>" + queryBlock(Q.rings);
  } catch (e) { fail(out, e); }
}

// ---- Archive room ----
function doCypher() {
  const out = $("#cypher-out");
  try {
    const rows = run($("#cypher-text").value);
    if (!rows.length) { out.innerHTML = `<p class="legend">No rows.</p>`; return; }
    const cols = Object.keys(rows[0]);
    const cell = (v) => esc(typeof v === "object" && v !== null ? JSON.stringify(v).slice(0, 160) : v);
    out.innerHTML = `<table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.slice(0, 100).map((r) =>
      `<tr>${cols.map((c) => `<td>${cell(r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table><p class="legend">${rows.length} rows${rows.length > 100 ? " (first 100 shown)" : ""}</p>`;
  } catch (e) { fail(out, e); }
}

// ---- Live Desk: real coverage from GDELT, loaded into a second Relate graph ----
const FC_WORDS = /fact[- ]?check|debunk|\bhoax|\bhoaks|cek fakta|false claim|misleading|no evidence|fake news|bulo|verificaci/i;
const claimWords = (q) => new Set(tokens(q.toLowerCase().replace(/[a-z0-9]+:\S+/g, " ")));
function gdeltQuery(claim, lang) {
  const words = [...claimWords(claim)].sort((a, b) => b.length - a.length || (a < b ? -1 : a > b ? 1 : 0)).slice(0, 3);
  return (words.length ? [`repeat2:"${words[0]}"`, ...words.slice(1)].join(" ") : claim) + (lang ? ` sourcelang:${lang}` : "");
}
const gdeltTime = (s) => `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}T${s.slice(9, 11)}:${s.slice(11, 13)}:${s.slice(13, 15)}`;
function isFactCheck(a) {
  const dom = (a.domain || "").toLowerCase();
  return QL.factcheck_domains.some((d) => dom === d || dom.endsWith("." + d)) || FC_WORDS.test(a.title || "") || /fact-?check|cek-fakta|hoaks/i.test(a.url || "");
}
function shapeLive(articles, claim) {
  const words = claimWords(claim), posts = [], fcs = [], sources = new Map(), seen = new Set();
  articles.forEach((a, i) => {
    if (!a.url || seen.has(a.url)) return;
    const stems = new Set(tokens(a.title || "").map((t) => t.slice(0, 5)));
    if (words.size && [...words].filter((w) => stems.has(w.slice(0, 5))).length < Math.min(2, words.size)) return;
    seen.add(a.url);
    const fc = isFactCheck(a), dom = (a.domain || "unknown").toLowerCase();
    if (!sources.has(dom)) sources.set(dom, { domain: dom, type: fc ? "factcheck" : "outlet", country: a.sourcecountry || "Unknown" });
    const row = { id: "art-" + String(i + 1).padStart(3, "0"), title: (a.title || "").trim(), url: a.url,
      published: gdeltTime(a.seendate), language: a.language || "Unknown", domain: dom };
    if (fc) fcs.push(row); else posts.push({ ...row, embedding: embed(row.title) });
  });
  return { sources: [...sources.values()], posts, factchecks: fcs };
}
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
async function fetchGdelt(query, timespan) {
  const url = "https://api.gdeltproject.org/api/v2/doc/doc?" + new URLSearchParams({ query, mode: "ArtList", maxrecords: "250", format: "json", sort: "DateAsc", timespan });
  for (let attempt = 0; attempt < 5; attempt++) {
    let res = null;
    try { res = await fetch(url); } catch { res = null; }
    if (res && res.ok) {
      const body = await res.text();
      if (!body.trim().startsWith("{")) throw new Error("GDELT: " + body.trim().slice(0, 160));
      return JSON.parse(body).articles || [];
    }
    const wait = 20 + 15 * attempt;
    for (let s = wait; s > 0; s--) { $("#live-status").textContent = `GDELT asked us to slow down. Trying again in ${s} seconds (attempt ${attempt + 2} of 5)...`; await pause(1000); }
  }
  throw new Error("GDELT is refusing requests right now. Try again in a few minutes, or open the saved edition.");
}

function renderLive(claim, data) {
  const ldb = new RelateDb();
  const lrun = (q, p = null) => { const r = JSON.parse(ldb.execute(q, p ? JSON.stringify(p) : null)); if (r.error) throw new Error(r.error); return r.rows; };
  for (const s of QL.schema) lrun(s);
  ldb.begin();
  lrun(QL.loads.narrative, { id: "live", summary: claim, fetched: new Date().toISOString(), timespan: "" });
  lrun(QL.loads.sources, { rows: data.sources });
  lrun(QL.loads.posts, { rows: data.posts });
  lrun(QL.loads.factchecks, { rows: data.factchecks });
  lrun(QL.loads.echoes, { threshold: 0.6 });
  ldb.commit();
  const s = lrun(QL.cypher.live_summary)[0];
  const first = lrun(QL.cypher.live_first_seen);
  const chain = lrun(QL.cypher.live_chain, { post_id: null });
  const gaps = lrun(QL.cypher.live_gaps);
  const daily = lrun(QL.cypher.live_daily);
  const miss = gaps.filter((g) => !g.fact_check_published);
  const days = Math.max(1, Math.round((Date.parse(s.last_seen) - Date.parse(s.first_seen)) / 864e5));
  let h = `<p class="kicker">Wire check</p>`;
  h += `<h2 class="headline small">"${esc(claim)}" Ran in ${cap(word(s.articles))} Headline${s.articles === 1 ? "" : "s"} Across ${cap(word(s.countries))} ${s.countries === 1 ? "Country" : "Countries"} in ${cap(word(days))} Day${days === 1 ? "" : "s"}</h2>`;
  h += `<p class="deck">${s.outlets} outlets carried it. GDELT first saw it on ${esc(longDate(s.first_seen))}. The desk found ${word(s.fact_checks)} fact-check${s.fact_checks === 1 ? "" : "s"}${miss.length ? `, and none was published in ${word(miss.length)} of the countries where the claim ran` : ""}.</p>`;
  const maxD = Math.max(...daily.map((d) => d.articles));
  h += `<div class="daily" aria-label="Headlines per day">${daily.map((d) => `<span title="${esc(d.day)}: ${d.articles} headlines" style="height:${Math.max(4, (d.articles / maxD) * 60)}px"></span>`).join("")}</div>`;
  h += `<p class="route-caption">Headlines per day, ${esc(longDate(daily[0].day + "T00:00:00"))} to ${esc(longDate(daily[daily.length - 1].day + "T00:00:00"))}.</p>`;
  h += `<div class="columns">`;
  h += `<p class="dropcap">The first headline GDELT found came from ${esc(first[0].outlet)}${first[0].country ? " in " + esc(first[0].country) : ""}. The earliest ten are listed here as the wire printed them, each linked to its source.</p>`;
  first.forEach((r, i) => { h += `<article class="dispatch${i === 0 ? " origin" : ""}"><p class="hop">${i === 0 ? "First seen" : "No. " + (i + 1)}<span class="tag ${i === 0 ? "origin" : "mainstream"}">${esc(r.country || "unknown")}</span></p><h3>${esc(r.outlet)}</h3><p class="when">${esc(longDate(r.published))}, ${time(r.published)}</p><p class="quote"><a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a></p></article>`; });
  h += `</div>`;
  if (chain.length > 1) {
    h += `<h3 class="headline small">Near-Duplicate Headlines</h3><p class="deck">Each step links a headline to an earlier one in the same language, within 72 hours, whose wording is at least 0.6 similar: the sign of syndicated or copied copy. Inferred from wording, not proven.</p>`;
    h += `<table><thead><tr><th>Step</th><th>Seen</th><th>Outlet</th><th>Headline</th><th class="num">Similarity</th></tr></thead><tbody>`;
    [...chain].reverse().forEach((r) => { h += `<tr><td>${r.hop === 0 ? "Earliest" : r.hop}</td><td>${esc(longDate(r.published))}</td><td>${esc(r.outlet)}</td><td><a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a></td><td class="num">${r.similarity_to_previous ?? ""}</td></tr>`; });
    h += `</tbody></table>`;
  }
  h += `<h3 class="headline small">Where the Fact-Checks Were Missing</h3>`;
  gaps.forEach((g) => { h += `<div class="ledger-row"><span class="ledger-name">${esc(g.country || "Unknown")}</span><div class="ledger-bar"><span style="width:${(g.articles / Math.max(...gaps.map((x) => x.articles))) * 100}%"></span></div><span class="ledger-state ${g.fact_check_published ? "yes" : "no"}">${g.fact_check_published ? `${g.fact_checks} fact-check${g.fact_checks === 1 ? "" : "s"}` : "No fact-check found"} &middot; ${g.articles} headline${g.articles === 1 ? "" : "s"}</span></div>`; });
  return h + queryBlock([QL.loads.echoes, QL.cypher.live_chain, QL.cypher.live_gaps].join("\n\n"));
}

async function doLive(sample = false) {
  const out = $("#live-out"), status = $("#live-status");
  out.innerHTML = "";
  try {
    let claim, articles;
    if (sample) {
      const res = await fetch("live-sample.json", { cache: "reload" });
      if (!res.ok) throw new Error("No saved edition yet. Run: python -m propagraph live \"your claim\"");
      const saved = await res.json();
      claim = saved.claim; articles = saved.articles;
      status.textContent = `Saved edition: "${claim}", fetched from GDELT on ${longDate(saved.fetched)}.`;
    } else {
      claim = $("#live-claim").value.trim();
      if (!claim) return;
      status.textContent = "Asking GDELT...";
      articles = await fetchGdelt(gdeltQuery(claim, $("#live-lang").value), $("#live-span").value);
      status.textContent = `GDELT returned ${articles.length} articles.`;
    }
    const data = shapeLive(articles, claim);
    if (!data.posts.length) throw new Error(`GDELT returned ${articles.length} articles, but no headline mentions the claim. Try other key words or a longer window.`);
    out.innerHTML = renderLive(claim, data);
  } catch (e) { status.textContent = ""; fail(out, e); }
}

// ---- wiring ----
const firstRun = { gaps: doGaps, rings: doRings, match: doMatch, network: doNetwork };
document.querySelectorAll(".sections button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll(".sections button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
  document.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== "tab-" + b.dataset.tab));
  const t = b.dataset.tab;
  if (!db || !firstRun[t]) return;
  if (t === "network" ? !graph3d : !$(`#${t}-out`).innerHTML) firstRun[t]();
  else if (t === "network") graph3d.width($("#net-3d").clientWidth);
}));
$("#run-trace").addEventListener("click", doTrace);
$("#headline").addEventListener("change", doTrace);
$("#run-match").addEventListener("click", doMatch);
document.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => { $("#match-text").value = b.dataset.example; doMatch(); }));
$("#narrative").addEventListener("change", doGaps);
$("#net-narrative").addEventListener("change", doNetwork);
$("#net-ring").addEventListener("change", doNetwork);
$("#run-cypher").addEventListener("click", doCypher);
$("#run-live").addEventListener("click", () => doLive(false));
$("#run-live-sample").addEventListener("click", () => doLive(true));
boot().catch((e) => { const s = $("#status"); s.textContent = "The presses stopped: " + e.message; s.classList.add("err"); });
