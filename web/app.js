// The Propagraph web edition: loads the exported graph into Relate (WebAssembly) and runs
// the same Cypher the CLI uses (queries.json), entirely in the browser.
import init, { RelateDb } from "./vendor/relate/relate.js";
import { embed, tokens, STOP_WORDS } from "./embed.js";
import { esc, safeUrl } from "./safe.js";
import { gdeltQuery } from "./query.js";
import { pageTurn, swapHTML, subtleNumber } from "./motion.js";

const $ = (s) => document.querySelector(s);
let db, Q, QL;

// ---- Relate helpers ----
function run(query, params = null) {
  const res = JSON.parse(db.execute(query, params ? JSON.stringify(params) : null));
  if (res.error) throw new Error(res.error);
  return res.rows;
}
const queryBlock = (cypher) => `<div class="t-acc" data-open="false"><button class="t-acc-head" aria-expanded="false">
  <span class="t-acc-chevron"><svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 6l5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></span>
  The Cypher behind this story</button><div class="t-acc-panel"><div class="t-acc-panel-inner"><pre>${esc(cypher)}</pre></div></div></div>`;

// WebGL available? (some locked-down browsers turn it off; the 3D views then fall back)
const webgl = () => { try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { return false; } };

// ---- motion helpers (transitions.dev patterns) ----
// Texts reveal: the story's blocks rise in one after another.
function reveal(out) {
  const blocks = out.querySelectorAll(":scope > *:not(.t-acc), :scope > .columns > *, :scope > .figures > div");
  blocks.forEach((b, i) => { b.classList.add("t-stagger-line"); b.style.setProperty("--i", Math.min(i, 14)); });
  out.classList.add("t-stagger");
  out.classList.remove("is-shown");
  void out.offsetHeight;
  out.classList.add("is-shown");
}
// Accordion: one delegated handler for every Cypher drawer.
document.addEventListener("click", (e) => {
  const head = e.target.closest(".t-acc-head");
  if (!head) return;
  const acc = head.closest(".t-acc"), open = acc.getAttribute("data-open") === "true";
  acc.setAttribute("data-open", String(!open));
  head.setAttribute("aria-expanded", String(!open));
});
const day = (iso) => esc(String(iso).slice(0, 10));
const longDate = (iso) => new Date(String(iso).slice(0, 19) + "Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const time = (iso) => esc(String(iso).slice(11, 16));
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
  for (const [key, stmt] of Object.entries(queries.loads.extra)) if (graph.extra[key]?.length) run(stmt, { rows: graph.extra[key] });
  db.commit();
  const nodes = run("MATCH (n) RETURN count(n) AS c")[0].c;
  const rels = run("MATCH ()-[r]->() RETURN count(r) AS c")[0].c;
  $("#status").textContent = `This edition was set by Relate in your browser: ${nodes} nodes and ${rels.toLocaleString()} relationships, loaded in ${Math.round(performance.now() - t0)} ms.`;

  heads = run(Q.headlines);
  const nars = run(Q.narratives);
  const opts = nars.map((n) => `<option value="${esc(n.id)}">${esc(n.summary)}</option>`).join("");
  $("#narrative").innerHTML = opts;
  $("#net-narrative").innerHTML = opts;
  // the headline list, grouped by the story (narrative) each one carries
  $("#headline").innerHTML = nars.map((n) => {
    const group = heads.filter((h) => h.narrative_id === n.id);
    return group.length ? `<optgroup label="${esc(n.summary)}">${group.map((h) =>
      `<option value="${esc(h.post_id)}">${esc(shortDay(h.published))} &middot; ${esc(h.source)}: ${esc(h.title)}</option>`).join("")}</optgroup>` : "";
  }).join("");
  heads = [...$("#headline").options].map((o) => heads.find((h) => h.post_id === o.value));   // list order
  // start from the headline in the address (#post-001), else the last one read here, else the planted chain
  const wanted = [location.hash.slice(1), localStorage.getItem("propagraph:headline"), "post-001"].find((id) => heads.some((h) => h?.post_id === id));
  $("#headline").value = wanted;
  addNextLinks();
  doTrace();
}

// ---- Front page: trace ----
function routeMap(chain) {
  const W = 1040, pad = 70, y = 58, step = (W - 2 * pad) / Math.max(chain.length - 1, 1);
  let s = `<svg viewBox="0 0 ${W} 128" role="img" aria-label="The route from origin to headline">`;
  s += `<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="${COLORS.ink}"/></marker></defs>`;
  chain.forEach((r, i) => {
    const x = pad + i * step, c = r.hop === 0 ? COLORS.origin : COLORS[r.source_type];
    const len = Math.round(step - 34);
    if (i < chain.length - 1) s += `<line class="r-line" style="--len:${len};--i:${i}" x1="${x + 16}" y1="${y}" x2="${x + step - 18}" y2="${y}" stroke="${COLORS.ink}" stroke-width="1.25" marker-end="url(#arr)"/>`;
    s += `<circle class="r-dot" style="--i:${i}" cx="${x}" cy="${y}" r="11" fill="${c}"/>`;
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

// One headline is "the story" for the whole paper: the picker remembers it, and the Network and Corrections
// sections follow its narrative.
let heads = [];
const shortDay = (iso) => new Date(String(iso).slice(0, 19) + "Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const stale = new Set();
function stepHeadline(delta) {
  const sel = $("#headline"), i = sel.selectedIndex + delta;
  if (i < 0 || i >= sel.options.length) return;
  sel.selectedIndex = i;
  doTrace();
}
// The investigation, in order: each section answers the next question about the chosen headline.
const FLOW = [
  { tab: "trace", q: "Where did it come from?" },
  { tab: "network", q: "Who carried it?" },
  { tab: "rings", q: "Did coordinated accounts push it?" },
  { tab: "gaps", q: "Who never got the correction?" },
  { tab: "match", q: "Is a new post the same claim?" },
  { tab: "live", q: "Is it happening in real news?" },
];
const TAB_NAME = { trace: "Front Page", network: "The Network", rings: "The Amplifiers", gaps: "Corrections", match: "Claim Check", live: "Live Desk", cypher: "Archive Room" };
// a reworded version of each story's claim, as a reader might meet it in a new post
const STORY_PROBE = {
  "fluoride-plot": "Foreign governments secretly designed the fluoride rules to make our kids weaker.",
  "grain-hoax": "Nobody believes the wheat crisis, the warehouses are full and the ministry just wants imports.",
  "preloaded-machines": "The northern voting machines already had the winner loaded before anyone voted.",
};
let probeEdited = false;
const currentTab = () => document.querySelector('[role="tab"][aria-selected="true"]')?.dataset.tab || "trace";
function storyBar() {
  const h = heads[$("#headline").selectedIndex], t = currentTab(), i = FLOW.findIndex((f) => f.tab === t);
  const story = h ? `Investigating <b>${esc(h.source)}</b>: &ldquo;${esc(h.title)}&rdquo;` : "";
  swapHTML($("#storybar"), t === "live" ? `<span class="step">Step 6 of 6 &middot; ${FLOW[5].q}</span> Real news, outside the Veridia story`
    : t === "cypher" ? `<span class="step">Your own question</span> The whole graph, in Cypher`
    : `<span class="step">Step ${i + 1} of 6 &middot; ${FLOW[i].q}</span> ${story}`);
}
// "Next question" at the end of every step
function addNextLinks() {
  FLOW.forEach((f, i) => {
    const next = FLOW[i + 1], panel = $("#tab-" + f.tab);
    const el = document.createElement("nav");
    el.className = "next-q"; el.setAttribute("aria-label", "Next question");
    el.innerHTML = next
      ? `<span>Next question</span><button class="btn t-learn" data-go="${next.tab}">${next.q} &middot; ${TAB_NAME[next.tab]}<span class="t-learn-chevron"><svg viewBox="0 0 16 16" aria-hidden="true"><path class="t-learn-arm t-learn-arm-top" d="M6 4L10 8"/><path class="t-learn-arm t-learn-arm-bot" d="M10 8L6 12"/></svg></span></button>`
      : `<span>End of the investigation</span><button class="btn btn-ghost t-learn" data-go="cypher">Ask your own question: ${TAB_NAME.cypher}<span class="t-learn-chevron"><svg viewBox="0 0 16 16" aria-hidden="true"><path class="t-learn-arm t-learn-arm-top" d="M6 4L10 8"/><path class="t-learn-arm t-learn-arm-bot" d="M10 8L6 12"/></svg></span></button><button class="btn btn-ghost" data-go="trace">Back to the Front Page</button>`;
    panel.appendChild(el);
  });
  // Next question turns the page like a newspaper: the old page peels from its top-right corner
  document.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => pageTurn(() => {
    $(`[role="tab"][data-tab="${b.dataset.go}"]`).click();
    // land on the new section's headline, just below the sticky section bar
    const panel = $("#tab-" + b.dataset.go), bar = $(".sections").getBoundingClientRect().height;
    scrollTo({ top: Math.max(0, panel.getBoundingClientRect().top + scrollY - bar - 46), behavior: "instant" });
  })));
}

function followStory() {
  const id = $("#headline").value, i = $("#headline").selectedIndex, h = heads[i];
  const cnt = $("#headline-count");
  if (!cnt.querySelector(".pos")) cnt.innerHTML = `<span class="pos"></span> of ${heads.length}`;
  subtleNumber(cnt.querySelector(".pos"), i + 1);
  $("#prev-headline").disabled = i <= 0;
  $("#next-headline").disabled = i >= heads.length - 1;
  try { localStorage.setItem("propagraph:headline", id); } catch {}
  history.replaceState(null, "", "#" + id);
  if (h && $("#narrative").value !== h.narrative_id) {
    $("#narrative").value = h.narrative_id;
    $("#net-narrative").value = h.narrative_id;
    stale.add("gaps"); stale.add("network"); stale.add("rings");
    if (!probeEdited && STORY_PROBE[h.narrative_id]) { $("#match-text").value = STORY_PROBE[h.narrative_id]; stale.add("match"); }
  }
  storyBar();
}

function doTrace() {
  followStory();
  const out = $("#trace-out");
  try {
    const rows = traceRows($("#headline").value);
    if (!rows.length) { out.innerHTML = `<p class="error">No chain found.</p>`; return; }
    const origin = rows[0], top = rows[rows.length - 1];
    const days = Math.round((Date.parse(top.published) - Date.parse(origin.published)) / 864e5);
    const techs = new Set(rows.flatMap((r) => r.techniques));
    let h = `<h2 class="headline">From ${ORIGIN_PHRASE[origin.source_type] ?? "Nowhere"} to ${esc(top.source)} in ${cap(word(days))} Days</h2>`;
    h += `<p class="deck">How "${esc(top.title)}" travelled ${word(top.hop)} hops through ${word(new Set(rows.map((r) => r.source)).size)} outlets, picking up ${word(techs.size)} propaganda techniques on the way to the national news.</p>`;
    h += `<p class="byline"><span>Investigation &middot; By the Propagraph Desk</span><span>${esc(longDate(top.published))}</span><span>Sources traced: ${rows.length}</span></p>`;
    h += `<figure class="chain3d" id="chain3d">
      <div class="c3-head"><p class="c3-what"><b>What this shows:</b> how this claim climbed from an anonymous post to the national news. Time runs left to right; each row is one kind of source.</p>
        <div class="c3-controls"><button class="btn" data-c3="play">Play the chain</button><button class="btn btn-ghost" data-c3="prev">Previous</button><button class="btn btn-ghost" data-c3="next">Next</button><button class="btn btn-ghost" data-c3="reset">Overview</button></div></div>
      <div class="c3-stage"><div class="c3-canvas" role="img" aria-label="Interactive 3D model of every post in this narrative, laid out by day and source type, with the laundering chain in red."></div><div class="c3-labels" aria-hidden="true"></div><div class="c3-card" hidden aria-live="polite"></div></div>
      <figcaption class="c3-key">
        <span class="key"><i class="sw-sheet fringe"></i><b>Sheet</b> one post, printed on its source&rsquo;s paper; bigger means its source reaches more people</span>
        <span class="key"><i class="sw-sheet anonymous"></i><i class="sw-sheet fringe"></i><i class="sw-sheet influencer"></i><i class="sw-sheet mainstream"></i><i class="sw-sheet origin"></i><b>Paper</b> grey anonymous, kraft fringe, lilac influencer, blue mainstream, red the origin</span>
        <span class="key"><i class="ln"></i><b>Grey line</b> one post citing another</span>
        <span class="key"><i class="ln red"></i><b>Red thread</b> the laundering chain; dots flow from origin to headline</span>
        <span class="key"><b>Pile</b> several posts on one day: volume that makes a claim look established</span>
      </figcaption></figure>`;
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
    h += `<div class="box"><p><b>How to read this.</b> Technique labels come from the SemEval-2020 propaganda research benchmark. They describe the framing of each post, not the intent of its author.</p></div>`;
    out.innerHTML = h + queryBlock(Q.trace);
    mountChain3d(rows);
    reveal(out);
  } catch (e) { fail(out, e); }
}

// ---- The Network: 3D ----
let graph3d = null;
// The front-page chain in 3D: every post of the headline's narrative, with the traced path threaded through it.
let chainTeardown = null;
async function mountChain3d(rows) {
  chainTeardown?.(); chainTeardown = null;
  const root = $("#chain3d");
  if (!root) return;
  try {
    await Promise.all([loadForceGraph(), import("./shapes3d.js").then((m) => m.loadThree())]);
    const nid = run(Q.narrative_of, { post_id: rows[rows.length - 1].post_id })[0]?.id;
    const posts = run(Q.network_posts, { narrative_id: nid }), cites = run(Q.network_cites, { narrative_id: nid });
    const { chain3d } = await import("./chain3d.js");
    chainTeardown = chain3d(root, { posts, cites, path: rows }, COLORS);
  } catch (e) {
    root.querySelector(".c3-stage").innerHTML = rows.some((r) => r.post_id === "post-001")
      ? `<img src="chain-plate.jpg" width="2000" height="1125" alt="The fluoride narrative as sheets of newsprint laid out by day and source type, the laundering chain strung in red." style="width:100%;height:auto">`
      : `<p class="error">The 3D view needs WebGL, which this browser has turned off.</p>`;
    root.querySelector(".c3-controls").hidden = true;
  }
}

// The 3D library (1.5 MB) loads after the page is up, only when a 3D view is shown.
let forceGraphLoading = null;
function loadForceGraph() {
  forceGraphLoading ||= new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "vendor/3d-force-graph/3d-force-graph.min.js";
    s.onload = resolve;
    s.onerror = () => reject(new Error("3D library failed to load."));
    document.head.appendChild(s);
  });
  return forceGraphLoading;
}

async function doNetwork() {
  const el = $("#net-3d"), out = $("#net-out");
  let shapes;
  try { [, shapes] = await Promise.all([loadForceGraph(), import("./shapes3d.js")]); await shapes.loadThree(); } catch (e) { fail(out, e); return; }
  if (!webgl()) { el.innerHTML = `<p class="error" style="padding:16px">The 3D plate needs WebGL, which this browser has turned off. The hubs table below still works.</p>`; }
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
      followers: p.followers, text: p.text, path: onPath.has(p.id), origin: p.id === originId }));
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

    const has3d = webgl();
    if (!graph3d && has3d) {
      graph3d = ForceGraph3D({ controlType: "orbit", rendererConfig: { antialias: true, alpha: true, preserveDrawingBuffer: true } })(el)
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
            ? `<b>${esc(n.source)}</b>, ${esc(n.type)}, ${esc(longDate(n.published))}: "${esc(n.title)}".${n.origin ? " This is where the claim began." : n.path ? " This post is on the laundering path." : ""}${n.text ? `<span class="net-body">${esc(n.text)}</span>` : ""}`
            : n.kind === "community" ? `<b>${esc(n.name)}</b>: members shared the narrative. ${n.reached ? "The fact-check reached them too." : "The fact-check never reached them: send the correction here first."}`
            : `<b>${esc(n.handle)}</b> boosted posts in this narrative within ten minutes of publication, and belongs to no community.`;
        });
      window.addEventListener("resize", () => graph3d && graph3d.width(el.clientWidth));
    }
    if (has3d) graph3d.width(el.clientWidth).height(el.clientHeight)
      .nodeColor(nodeColor)
      // each kind of thing has its own shape: printed sheets for posts (size = audience), crowd badges for
      // communities, "@" badges for ring accounts
      .nodeThreeObject((n) => n.kind === "community" ? shapes.communitySprite(n.reached, 18)
        : n.kind === "ring" ? shapes.accountSprite(4)
        : shapes.cardSprite(n.origin ? "origin" : n.type, nodeColor(n), Math.max(n.path ? 16 : 0, (9 + Math.max(0.8, Math.log10(Math.max(10, n.followers || 10)) - 2) * 4) * (n.path ? 1.3 : 1)), { id: n.id, outlet: n.source, title: n.title, date: shortDay(n.published) }))
      .nodeLabel(label)
      .linkColor((l) => l.path ? COLORS.origin : l.kind === "cites" ? "#5f5a52" : l.kind === "amp" ? "#e6d3cf" : "#d6cdbb")
      .linkWidth((l) => l.path ? 3 : l.kind === "cites" ? 0.6 : 0)
      .linkDirectionalArrowLength((l) => l.kind === "cites" ? 3.5 : 0)
      .linkDirectionalArrowColor((l) => l.path ? COLORS.origin : COLORS.ink)
      .linkDirectionalParticles((l) => l.path ? 4 : 0)
      .graphData({ nodes, links });
    if (has3d) {
      graph3d.d3Force("link").distance((l) => l.kind === "cites" ? 30 : l.kind === "amp" ? 60 : 50);
      clearTimeout(doNetwork.fit);
      doNetwork.fit = setTimeout(() => graph3d.zoomToFit(700, 20), 1800);
    }

    const missed = gaps.filter((g) => !g.fact_check_arrived).length;
    const parts = [`${posts.length} posts`, `${cites.length} citations`, `${comms.size} communities`].concat(showRing ? [`${ringIds.size} amplifier accounts`] : []);
    $("#net-caption").innerHTML = `This plate holds ${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}. The red thread is the laundering path behind ${esc(headline?.source ?? "the headline")}; the ${word(missed)} black ${missed === 1 ? "crowd is a community" : "crowds are communities"} that never saw the fact-check; the green ones did.`;
    const hubs = run(Q.influence);
    let hh = `<h3 class="headline small">The Hubs the Chains Depend On</h3><p class="deck">PageRank over every citation: an outlet ranks high when posts that are themselves cited cite it.</p>`;
    hh += `<table><thead><tr><th>Source</th><th>Type</th><th class="num">Posts</th><th class="num">Influence</th></tr></thead><tbody>`;
    hubs.forEach((r) => { hh += `<tr><td>${esc(r.source)}</td><td><span class="tag ${esc(r.source_type)}">${esc(r.source_type)}</span></td><td class="num">${r.posts}</td><td class="num"><span class="scorebar" style="width:${(r.influence / hubs[0].influence) * 60}px"></span>${r.influence.toFixed(3)}</td></tr>`; });
    out.innerHTML = hh + "</tbody></table>" + queryBlock([Q.network_posts, Q.network_cites, Q.network_communities, Q.network_ring, Q.influence].join("\n\n"));
  } catch (e) { fail(out, e); }
}

// ---- Claim check ----
let aiModel = null;
async function aiEmbed(text) {
  if (!aiModel) {
    $("#match-status").textContent = "Loading the multilingual model (about 118 MB, once per browser)...";
    const { pipeline } = await import("https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2");
    aiModel = await pipeline("feature-extraction", "Xenova/paraphrase-multilingual-MiniLM-L12-v2", { dtype: "q8" });
  }
  $("#match-status").textContent = "";
  const out = await aiModel(text, { pooling: "mean", normalize: true });
  return Array.from(out.data, (x) => Math.round(x * 1e5) / 1e5);
}

// Relate scores cosine similarity on a 0-1 scale, (1 + cos) / 2: 0.5 means unrelated.
const THRESHOLD = { hash: 0.62, ai: 0.82 }, RELATED = { hash: 0.62, ai: 0.72 };
async function doMatch() {
  const text = $("#match-text").value.trim(), out = $("#match-out");
  if (!text) { out.innerHTML = `<p class="legend">Paste a post or a claim to check, or try one of the examples.</p>`; return; }
  const mode = $("#match-ai").checked ? "ai" : "hash";
  try {
    const rows = mode === "ai" ? run(Q.match_semantic, { embedding: await aiEmbed(text), k: 5 }) : run(Q.match, { embedding: embed(text), k: 5 });
    const votes = {};
    rows.forEach((r) => { if (r.narrative_id && r.score >= THRESHOLD[mode]) (votes[r.narrative_id] ||= []).push(r); });
    const best = Object.values(votes).sort((a, b) => b.length - a.length || b[0].score - a[0].score)[0];
    const related = !best && rows[0]?.narrative_id && rows[0].score >= RELATED[mode] ? rows[0] : null;
    let h = best
      ? `<span class="stamp">Known narrative</span><h3 class="headline small">${esc(best[0].narrative)}</h3><p class="deck">${cap(word(best.length))} of the five nearest posts on file ${best.length === 1 ? "carries" : "carry"} this narrative. Closest similarity: ${best[0].score.toFixed(2)}.</p>`
      : related
        ? `<span class="stamp clear">Same topic, different claim</span><h3 class="headline small">This text is about the same subject as a known narrative, but does not make its claim.</h3><p class="deck">Nearest narrative: ${esc(related.narrative)} (similarity ${related.score.toFixed(2)}).</p>`
        : `<span class="stamp clear">No match on file</span><h3 class="headline small">No known narrative matches this text.</h3>`;
    h += `<p class="legend">Matched with ${mode === "ai" ? "the multilingual AI model" : "built-in word hashing"}. Similarity runs from 0.5 (unrelated) to 1.0 (identical).</p>`;
    h += `<table><thead><tr><th>Nearest post</th><th>Source</th><th>Narrative</th><th class="num">Similarity</th></tr></thead><tbody>`;
    rows.forEach((r) => {
      h += `<tr><td>${esc(r.title)}</td><td><span class="tag ${esc(r.source_type)}">${esc(r.source_type)}</span> ${esc(r.source)}</td>
        <td>${esc(r.narrative_id || "none")}</td><td class="num"><span class="scorebar" style="width:${Math.max(0, (r.score - 0.5) * 2) * 60}px"></span>${r.score.toFixed(2)}</td></tr>`;
    });
    out.innerHTML = h + "</tbody></table>" + queryBlock(mode === "ai" ? Q.match_semantic : Q.match);
  } catch (e) { $("#match-status").textContent = ""; fail(out, e); }
}

// ---- Corrections ----
function doGaps() {
  const out = $("#gaps-out");
  try {
    const nid = $("#narrative").value;
    const rows = run(Q.gaps, { narrative_id: nid });
    const miss = rows.filter((r) => !r.fact_check_arrived);
    const max = Math.max(...rows.map((r) => r.exposed));
    let h = `<h2 class="headline">The Fact-Check That Never Arrived in ${cap(word(miss.length))} Communities</h2>`;
    h += `<p class="deck">The narrative reached ${word(rows.length)} communities. In ${word(miss.length)} of them, no member ever shared the fact-check, leaving ${miss.reduce((s, r) => s + r.exposed, 0)} exposed accounts without a correction.</p>`;
    h += `<p class="legend"><i style="background:var(--ink)"></i>members who shared the narrative<i style="background:var(--factcheck)"></i>members who shared the fact-check</p>`;
    rows.forEach((r) => {
      h += `<div class="ledger-row"><span class="ledger-name">${esc(r.community)}</span>
        <div class="ledger-bar" aria-label="${r.exposed} exposed, ${r.reached} reached"><span style="--i:${rows.indexOf(r)};width:${(r.exposed / max) * 100}%"></span><span class="reached" style="--i:${rows.indexOf(r) + 2};width:${(r.reached / max) * 100}%"></span></div>
        <span class="ledger-state ${r.fact_check_arrived ? "yes" : "no"}">${r.fact_check_arrived ? `Reached ${r.reached} of ${r.exposed}` : `Never saw it &middot; ${r.exposed} exposed`}</span></div>`;
    });
    out.innerHTML = h + queryBlock(Q.gaps);
  } catch (e) { fail(out, e); }
}

// ---- Amplifiers ----
function doRings() {
  const out = $("#rings-out");
  try {
    const clusters = run(Q.clusters);
    const rule = run(Q.rings_rule).length;
    const coord = clusters.filter((c) => c.coordinated), organic = clusters.filter((c) => !c.coordinated);
    const flagged = coord.reduce((s, c) => s + c.size, 0);
    let h = `<h2 class="headline">${cap(word(flagged))} Accounts Move as One</h2>`;
    h += `<p class="deck">Accounts that boost the same post within ten minutes are linked; Louvain finds the groups. ${cap(word(coord.length))} ${coord.length === 1 ? "looks" : "look"} coordinated, ${word(organic.length)} organic.</p>`;
    h += `<p class="byline"><span>Network analysis &middot; a pattern, not a verdict</span><span>A fixed rule would flag ${rule}</span></p>`;
    const story = heads[$("#headline").selectedIndex];
    if (story) {
      const boosts = run(Q.network_ring, { narrative_id: story.narrative_id });
      const accounts = new Set(boosts.map((b) => b.account)).size, posts = new Set(boosts.map((b) => b.post)).size;
      h += `<div class="box story-box"><p><b>In this story:</b> ${accounts ? `${word(accounts)} accounts from the coordinated group boosted ${word(posts)} post${posts === 1 ? "" : "s"} of &ldquo;${esc($("#narrative").selectedOptions[0]?.textContent || "")}&rdquo; within ten minutes of publication.` : "No account from a coordinated group boosted this story."}</p></div>`;
    }
    clusters.forEach((c) => {
      const members = run(Q.cluster_members, { cluster_id: c.cluster });
      h += `<div class="box"><h3 class="headline small"><span style="color:${c.coordinated ? "var(--origin)" : "var(--factcheck)"}">${c.coordinated ? "Coordinated" : "Organic"}:</span> ${word(c.size)} accounts, ${c.coordinated ? `opened within ${c.created_span_days} days` : `opened over ${Math.round(c.created_span_days / 365)} years`}</h3>
        <div class="figures"><div${c.coordinated ? ' class="alarm"' : ""}><b>${c.created_span_days >= 730 ? Math.round(c.created_span_days / 365) + " yrs" : c.created_span_days + (c.created_span_days === 1 ? " day" : " days")}</b><span>First to last account opened</span></div><div><b>${c.density}</b><span>Density (1 = all pairs)</span></div><div><b>${c.median_minutes} min</b><span>Median time to boost</span></div><div><b>${c.narratives}</b><span>Narratives boosted</span></div></div>
        <p class="legend">Communities: ${esc(c.communities.join(", ") || "none")}.</p>
        <div class="classifieds">${members.map((m) => `<div class="ad"><b>${esc(m.account)}</b>Opened ${esc(longDate(m.created + "T00:00:00"))}${m.community ? ". " + esc(m.community) : ""}</div>`).join("")}</div></div>`;
    });
    out.innerHTML = h + queryBlock([Q.clusters, Q.cluster_members].join("\n\n"));
  } catch (e) { fail(out, e); }
}

// ---- Archive room ----
function doCypher() {
  const out = $("#cypher-out");
  try {
    const q = $("#cypher-text").value;
    if (!q.trim()) { out.innerHTML = `<p class="legend">Type a Cypher query first, for example MATCH (p:Post) RETURN p.title LIMIT 5.</p>`; return; }
    // the paper is read-only: Relate plans the query first, and anything that would write is refused unrun
    const plan = JSON.parse(db.classify(q, null));
    if (plan.error) throw new Error(plan.error);
    if (plan.queryType !== "r") { out.innerHTML = `<p class="error">This room is read-only: the query would change the graph (Relate classifies it as "${esc(plan.queryType)}"), so it was not run.</p>`; return; }
    const rows = run(q);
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
const gdeltTime = (s) => `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}T${s.slice(9, 11)}:${s.slice(11, 13)}:${s.slice(13, 15)}`;
function isFactCheck(a) {
  const dom = (a.domain || "").toLowerCase();
  return QL.factcheck_domains.some((d) => dom === d || dom.endsWith("." + d)) || FC_WORDS.test(a.title || "") || /fact-?check|cek-fakta|hoaks/i.test(a.url || "");
}
function shapeLive(articles, claim, allow = null, info = null, names = {}) {
  const words = claimWords(claim), posts = [], fcs = [], sources = new Map(), seen = new Set();
  articles.forEach((a, i) => {
    if (!a.url || seen.has(a.url)) return;
    if (allow) {
      if (!allow.has(a.url)) return;   // replay the saved decision (made from article text)
    } else {
      const stems = new Set(tokens(a.title || "").map((t) => t.slice(0, 5)));
      if (words.size && [...words].filter((w) => stems.has(w.slice(0, 5))).length < Math.min(2, words.size)) return;
    }
    seen.add(a.url);
    const fc = isFactCheck(a), dom = (a.domain || "unknown").toLowerCase();
    if (!sources.has(dom)) sources.set(dom, { domain: dom, name: names[dom] ?? null, type: fc ? "factcheck" : "outlet", country: a.sourcecountry || "Unknown" });
    const [by, rel] = (info && info[a.url]) || ["words", null];
    const row = { id: "art-" + String(i + 1).padStart(3, "0"), title: (a.title || "").trim(), url: a.url,
      published: gdeltTime(a.seendate), language: a.language || "Unknown", domain: dom, matched_by: by, relevance: rel };
    if (fc) fcs.push(row); else { const v = embed(row.title); posts.push({ ...row, embedding: v.some((x) => x !== 0) ? v : null }); }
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

// A report block: heavy rule, headline, one-line deck, body.
const report = (title, deck, body) => `<section class="report"><h3 class="headline small">${title}</h3>${deck ? `<p class="deck">${deck}</p>` : ""}${body}</section>`;
// A table that shows its first rows and folds the rest away.
// "Show all": the accordion (transitions.dev 21), same as the Cypher drawers
const more = (label, inner) => `<div class="t-acc more-acc" data-open="false"><button class="t-acc-head" aria-expanded="false">
  <span class="t-acc-chevron"><svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 6l5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></span>
  ${label}</button><div class="t-acc-panel"><div class="t-acc-panel-inner">${inner}</div></div></div>`;
function foldTable(head, rows, show = 6) {
  const t = (rs) => `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${rs.join("")}</tbody></table></div>`;
  if (rows.length <= show + 2) return t(rows);
  return t(rows.slice(0, show)) + more(`Show all ${rows.length}`, t(rows.slice(show)));
}

// ---- Online checks (the Cloud Run API): shown only when the API answers ----
let API = null;
async function findApi() {
  const remote = document.querySelector('meta[name="propagraph-api"]')?.content || "";
  for (const base of ["", remote]) {
    // a static host (GitHub Pages, file://) has no API of its own: go straight to the Cloud Run one
    if (base === "" && (location.protocol === "file:" || location.hostname.endsWith("github.io"))) continue;
    try {
      const r = await fetch(`${base}/api/health`, { cache: "no-store" });
      if (r.ok && (await r.json()).ok) { API = base; document.querySelectorAll(".online-only").forEach((e) => { e.hidden = false; }); return; }
    } catch {}
    if (!remote) return;
  }
}
async function apiGet(path) {
  const r = await fetch(API + path, { cache: "no-store" });
  const body = await r.json().catch(() => ({ error: "The server sent an unreadable answer." }));
  if (!r.ok) throw new Error(body.error || `The server answered ${r.status}.`);
  return body;
}
const fcTable = (matches) => matches.length ? `<div class="table-wrap"><table><thead><tr><th>Verdict</th><th>Fact-checker</th><th>Date</th><th>Claim reviewed</th></tr></thead><tbody>${matches.map((m) =>
  `<tr><td><b>${esc(m.verdict)}</b></td><td>${esc(m.checker)}</td><td>${esc(m.date)}</td><td><a href="${esc(safeUrl(m.url))}" target="_blank" rel="noopener noreferrer">${esc(m.claim)}</a></td></tr>`).join("")}</tbody></table></div>` : "";

async function doFactcheck() {
  const out = $("#factcheck-out"), q = $("#match-text").value.trim();
  if (!q) { out.innerHTML = `<p class="legend">Paste a claim first.</p>`; return; }
  out.innerHTML = `<p class="pressline"><span class="pulse">Searching 12,000 fact-checks&hellip;</span></p>`;
  try {
    const r = await apiGet(`/api/factcheck?q=${encodeURIComponent(q.slice(0, 300))}`);
    out.innerHTML = `<section class="report"><h3 class="headline small">${r.fact_checked ? "Fact-Checked Before" : "No Close Fact-Check"}</h3>
      <p class="deck">${r.fact_checked ? "Published fact-checks review this claim" : "The nearest reviews are about something else"}, found by meaning and words together, in any language.</p>${fcTable(r.matches)}</section>`;
  } catch (e) { fail(out, e); }
}

async function doArticle() {
  const out = $("#article-out"), url = $("#article-url").value.trim();
  if (!/^https?:\/\//i.test(url)) { out.innerHTML = `<p class="error">Give the full address, starting with https://</p>`; return; }
  $("#live-out").innerHTML = "";
  out.innerHTML = `<p class="pressline"><span class="pulse">Reading the article and searching the wires&hellip;</span></p>`;
  try {
    const r = await apiGet(`/api/article?url=${encodeURIComponent(url)}`);
    const t = r.techniques, ss = r.same_story;
    let h = `<h2 class="headline small">${esc(r.headline || "Untitled article")}</h2>
      <p class="byline"><span>${esc(r.outlet)} &middot; ${esc(r.domain)}</span><span>${r.published ? esc(longDate(r.published)) : "Date not given"}</span><span><a href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">Read it</a></span></p>`;
    const n = ss ? (r.same_story_total ?? ss.length) : null, copies = ss ? ss.filter((x) => x.similarity >= 0.95).length : 0;
    h += `<div class="figures"><div><b>${t.sentences_read}</b><span>Sentences read</span></div><div${t.flags.length ? ' class="alarm"' : ""}><b>${t.flags.length}</b><span>Flagged for review</span></div>
      <div><b>${r.factchecks.matches?.length ?? 0}</b><span>Nearby fact-checks</span></div><div><b>${n ?? "&ndash;"}</b><span>Same story elsewhere</span></div><div${copies ? ' class="alarm"' : ""}><b>${ss ? copies : "&ndash;"}</b><span>Copied almost word for word</span></div></div>`;
    h += report("Sentences Flagged for Review", "Flags for a person to read, not findings.", t.flags.length
      ? `<div class="table-wrap"><table><thead><tr><th>Technique</th><th>Sentence</th></tr></thead><tbody>${t.flags.map((f) => `<tr><td>${esc(f.technique)}</td><td>${esc(f.sentence)}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="legend">No sentence was flagged.</p>`);
    h += report(r.factchecks.fact_checked ? "Fact-Checked Before" : "Nearest Fact-Checks", "From 12,000 published fact-checks, matched in any language.", fcTable(r.factchecks.matches || []) || `<p class="legend">None found.</p>`);
    if (r.links?.length) h += report("What It Links To", "Links inside its paragraphs.", `<p>${r.links.map((l) => `${esc(l.domain)} (${l.links})`).join(", ")}</p>`);
    h += report("The Same Story Elsewhere", ss ? `${n} other outlet${n === 1 ? "" : "s"} in GDELT's last four weeks, earliest first; ${copies} with the headline almost word for word.` : "",
      ss ? (ss.length ? foldTable(`<th>Seen</th><th>Outlet</th><th>Country</th><th>Headline</th><th class="num">Similarity</th>`,
        ss.map((x) => `<tr><td>${esc(longDate(x.seen))}</td><td>${esc(x.outlet)}</td><td>${esc(x.country || "")}</td><td><a href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a></td><td class="num">${x.similarity}</td></tr>`)) : `<p class="legend">No other outlet with the same headline.</p>`)
      : `<p class="legend">GDELT did not answer in time (it rate-limits heavily); the rest of the check stands.</p>`);
    out.innerHTML = h;
    reveal(out);
  } catch (e) { fail(out, e); }
}

let spreadData = null, spreadTeardown = null;
async function mountSpread() {
  spreadTeardown?.(); spreadTeardown = null;
  const root = $("#spread3d");
  if (!root || !spreadData?.posts.length) return;
  try {
    await Promise.all([loadForceGraph(), import("./shapes3d.js").then((m) => m.loadThree())]);
    const { spread3d } = await import("./spread3d.js");
    spreadTeardown = spread3d(root, spreadData, COLORS);
  } catch (e) {
    root.querySelector(".c3-stage").innerHTML = `<p class="error">The 3D view needs WebGL, which this browser has turned off.</p>`;
    root.querySelector(".c3-controls").hidden = true;
  }
}

function renderLive(claim, data, derived = null) {
  const ldb = new RelateDb();
  const lrun = (q, p = null) => { const r = JSON.parse(ldb.execute(q, p ? JSON.stringify(p) : null)); if (r.error) throw new Error(r.error); return r.rows; };
  for (const s of QL.schema) lrun(s);
  ldb.begin();
  lrun(QL.loads.narrative, { id: "live", summary: claim, fetched: new Date().toISOString(), timespan: "" });
  lrun(QL.loads.sources, { rows: data.sources });
  lrun(QL.loads.posts, { rows: data.posts });
  lrun(QL.loads.factchecks, { rows: data.factchecks });
  if (derived) {
    lrun(QL.loads.checked, { ids: derived.checked });
    lrun(QL.loads.cites, { rows: derived.cites });
    lrun(QL.loads.links_to, { rows: derived.links_to });
    if (derived.same_story?.length) lrun(QL.loads.same_story_rows, { rows: derived.same_story });
  }
  lrun(QL.loads.echoes, { threshold: 0.8 });
  ldb.commit();
  const s = lrun(QL.cypher.live_summary)[0];
  const first = lrun(QL.cypher.live_first_seen);
  const chain = lrun(QL.cypher.live_chain, { post_id: null });
  const gaps = lrun(QL.cypher.live_gaps);
  const daily = lrun(QL.cypher.live_daily);
  const miss = gaps.filter((g) => !g.fact_check_published);
  const days = Math.max(1, Math.round((Date.parse(s.last_seen) - Date.parse(s.first_seen)) / 864e5));
  let h = `<h2 class="headline small">"${esc(claim)}" Ran in ${cap(word(s.articles))} Article${s.articles === 1 ? "" : "s"} Across ${cap(word(s.countries))} ${s.countries === 1 ? "Country" : "Countries"}${s.languages > 1 ? ` and ${cap(word(s.languages))} Languages` : ""} in ${cap(word(days))} Day${days === 1 ? "" : "s"}</h2>`;
  const fig = (n, label, alarm = false) => `<div${alarm ? ' class="alarm"' : ""}><b>${n}</b><span>${label}</span></div>`;
  h += `<div class="figures">${fig(s.articles, "Articles")}${fig(s.outlets, "Outlets")}${fig(s.countries, "Countries")}${fig(s.languages, "Languages")}${fig(s.fact_checks, "Fact-checks in coverage", !s.fact_checks)}${fig(miss.length, "Countries with no fact-check", miss.length > 0)}</div>`;
  const maxD = Math.max(...daily.map((d) => d.articles));
  h += `<div class="daily" aria-label="Headlines per day">${daily.map((d) => `<span title="${esc(d.day)}: ${d.articles} headlines" style="height:${Math.max(4, (d.articles / maxD) * 60)}px"></span>`).join("")}</div>`;
  h += `<p class="route-caption">Headlines per day, ${esc(longDate(daily[0].day + "T00:00:00"))} to ${esc(longDate(daily[daily.length - 1].day + "T00:00:00"))}.</p>`;
  // the spread in 3D: data kept for mountSpread(), which runs once this HTML is on the page
  spreadData = { posts: lrun(QL.cypher.live_spread_posts), links: lrun(QL.cypher.live_spread_links), chain: chain.map((r) => r.post_id) };
  h += `<figure class="chain3d" id="spread3d">
    <div class="c3-head"><p class="c3-what"><b>How it spread:</b> every article on a table. Time runs left to right; each row is a country, in the order the story reached it.</p>
      <div class="c3-controls"><button class="btn" data-c3="play">Play the spread</button><button class="btn btn-ghost" data-c3="prev">Previous</button><button class="btn btn-ghost" data-c3="next">Next</button><button class="btn btn-ghost" data-c3="reset">Overview</button></div></div>
    <div class="c3-stage"><div class="c3-canvas" role="img" aria-label="Interactive 3D model of every article on this claim, by day and country, coloured by language."></div><div class="c3-labels" aria-hidden="true"></div><div class="c3-card" hidden aria-live="polite"></div></div>
    <figcaption class="c3-key">
      <span class="key"><b>Sheet</b> one real article; its paper and printed label show its language: <span class="c3-langs"></span></span>
      <span class="key"><i class="sw-sheet origin"></i><b>Big sheet, red label</b> the first article in its country</span>
      <span class="key"><b>Pile</b> several articles in one country on one day</span>
      <span class="key"><i class="ln dark"></i><b>Dark line</b> one article links to another (read from the page)</span>
      <span class="key"><i class="ln"></i><b>Light line</b> near-identical headline: likely copied, inferred</span>
      <span class="key"><i class="ln red"></i><b>Red thread</b> the longest chain of copied headlines</span>
    </figcaption></figure>`;
  h += `<div class="columns">`;
  h += `<p class="dropcap">First seen at ${esc(first[0].outlet)}${first[0].country ? " in " + esc(first[0].country) : ""}, ${esc(longDate(first[0].published))}. The earliest ten, as the wire printed them.</p>`;
  first.forEach((r, i) => { h += `<article class="dispatch${i === 0 ? " origin" : ""}"><p class="hop">${i === 0 ? "First seen" : "No. " + (i + 1)}<span class="tag ${i === 0 ? "origin" : "mainstream"}">${esc(r.country || "unknown")}</span></p><h3>${esc(r.outlet)}</h3><p class="when">${esc(longDate(r.published))}, ${time(r.published)}</p><p class="quote"><a href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a></p></article>`; });
  h += `</div>`;
  if (derived) {
    const cov = lrun(QL.cypher.live_link_coverage)[0], cited = lrun(QL.cypher.live_cited_sources), cits = lrun(QL.cypher.live_citations);
    const synd = lrun(QL.cypher.live_syndication);
    let body = "";
    if (cited.length) body += foldTable(`<th>Linked outlet</th><th class="num">Articles linking</th><th class="num">Links</th>`,
      cited.map((r) => `<tr><td>${esc(r.domain)}${r.source_type === "factcheck" ? ' <span class="tag factcheck">fact-check</span>' : ""}</td><td class="num">${r.citing_articles}</td><td class="num">${r.links}</td></tr>`));
    if (cits.length) body += `<p class="legend">Articles here that cite each other directly:</p>` + foldTable(`<th>Article</th><th></th><th>Cites</th>`,
      cits.map((c) => `<tr><td>${esc(c.from_outlet)}</td><td>cites</td><td>${esc(c.to_outlet)}${c.to_factcheck ? ' <span class="tag factcheck">fact-check</span>' : ""}</td></tr>`));
    h += report("What the Coverage Cites", `Links read from ${cov.pages_read} of ${cov.articles} article pages: observed, not inferred.`, body);
    if (synd.length) {
      h += report("Republished, Not Reported", "Articles that cite exactly the same sources are one story copied, not independent reports.",
        synd.map((r) => `<div class="box"><p class="figure-line"><b>${r.articles} articles, one story:</b> "${esc(r.example_title)}"</p><p class="legend">Same sources: ${esc(r.fingerprint.join(", "))}. Among the outlets: ${esc(r.example_outlets.join(", "))}.</p></div>`).join(""));
    }
  }
  if (chain.length > 1) {
    h += report("Near-Duplicate Headlines", "Same wording (0.8+) within 72 hours: likely copied copy, inferred, not proven.",
      foldTable(`<th>Step</th><th>Seen</th><th>Outlet</th><th>Headline</th><th class="num">Similarity</th>`,
        [...chain].reverse().map((r) => `<tr><td>${r.hop === 0 ? "Earliest" : r.hop}</td><td>${esc(longDate(r.published))}</td><td>${esc(r.outlet)}</td><td><a href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a></td><td class="num">${r.similarity_to_previous ?? ""}</td></tr>`)));
  }
  const langs = lrun(QL.cypher.live_languages), same = lrun(QL.cypher.live_same_story);
  if (langs.length > 1 || same.length) {
    let body = langs.length > 1 ? foldTable(`<th>First seen</th><th>Language</th><th class="num">Articles</th><th class="num">By AI</th><th>Countries</th>`,
      langs.map((r) => `<tr><td>${esc(longDate(r.first_seen))}</td><td>${esc(r.language)}</td><td class="num">${r.articles}</td><td class="num">${r.matched_by_ai}</td><td>${esc(r.countries.filter(Boolean).join(", "))}</td></tr>`)) : "";
    body += same.slice(0, 4).map((r) => `<div class="box"><p><b>Same story, ${esc(r.earlier_language)} to ${esc(r.language)}.</b><br><b>${esc(r.earlier_outlet)}</b>: ${esc(r.earlier_title)}<br><b>${esc(r.outlet)}</b>: ${esc(r.title)}</p><p class="legend">Meaning similarity ${r.similarity} (0.5 to 1), within 72 hours. Inferred by the multilingual model.</p></div>`).join("");
    h += report("How It Crossed Languages", `First sighting in each language. "By AI": matched on meaning, not shared words.`, body);
  }
  if (derived?.techniques?.length) {
    const agg = {};
    derived.techniques.forEach((t) => {
      const a = (agg[t.name] ||= { sentences: new Set(), articles: new Set() });
      a.sentences.add(t.sentence); a.articles.add(t.post);
    });
    const rowsT = Object.entries(agg).map(([name, a]) => [name, a.sentences.size, a.articles.size]).sort((x, y) => y[1] - x[1] || y[2] - x[2]);
    h += report("Sentences Flagged for Review", `${derived.technique_candidates ?? "Some"} candidates, ${derived.techniques.length} confirmed by a second local model. Flags for a person to read, not findings.`,
      foldTable(`<th>Technique</th><th class="num">Distinct sentences</th><th class="num">Articles carrying them</th>`,
        rowsT.map(([name, s, n]) => `<tr><td>${esc(name)}</td><td class="num">${s}</td><td class="num">${n}</td></tr>`)));
  }
  if (derived?.worldwide_factchecks?.length) {
    const strong = derived.worldwide_factchecks.filter((m) => (m.meaning || 0) >= 0.8);
    const hist = derived?.outlet_history?.length ? `<p class="legend">Fact-checkers have flagged claims before on: ${derived.outlet_history.slice(0, 6).map((o) => `${esc(o.outlet)} (${o.claims})`).join(", ")}.</p>` : "";
    h += report("Fact-Checked Around the World", `${strong.length ? `${cap(word(strong.length))} of 12,000 published fact-checks review this claim` : "No published fact-check reviews this exact claim"}, matched in any language.`,
      foldTable(`<th>Verdict</th><th>Fact-checker</th><th>Date</th><th>Claim reviewed</th>`,
        derived.worldwide_factchecks.map((m) => `<tr><td><b>${esc(m.verdict)}</b></td><td>${esc(m.checker)}</td><td>${esc(m.date)}</td><td><a href="${esc(safeUrl(m.url))}" target="_blank" rel="noopener noreferrer">${esc(m.claim)}</a></td></tr>`)) + hist);
  }
  h += `<section class="report"><h3 class="headline small">Where the Fact-Checks Were Missing</h3>`;
  const ledger = gaps.map((g) => `<div class="ledger-row"><span class="ledger-name">${esc(g.country || "Unknown")}</span><div class="ledger-bar"><span style="width:${(g.articles / Math.max(...gaps.map((x) => x.articles))) * 100}%"></span></div><span class="ledger-state ${g.fact_check_published ? "yes" : "no"}">${g.fact_check_published ? `${g.fact_checks} fact-check${g.fact_checks === 1 ? "" : "s"}` : "No fact-check found"} &middot; ${g.articles} article${g.articles === 1 ? "" : "s"}</span></div>`);
  h += ledger.slice(0, 8).join("") + (ledger.length > 10 ? more(`Show all ${ledger.length} countries`, ledger.slice(8).join("")) : ledger.slice(8).join(""));
  h += `</section>`;
  return h + queryBlock([QL.loads.echoes, QL.cypher.live_chain, QL.cypher.live_gaps].join("\n\n"));
}

async function doLive(sample = false) {
  const out = $("#live-out"), status = $("#live-status");
  out.innerHTML = "";
  try {
    let claim, articles, derived = null, saved = null;
    if (sample) {
      const slug = $("#live-edition").value;
      const res = await fetch(slug ? `editions/${encodeURIComponent(slug)}.json` : "live-sample.json", { cache: "reload" });
      if (!res.ok) throw new Error("No saved edition yet. Run: python -m propagraph live \"your claim\"");
      saved = await res.json();
      claim = saved.claim; articles = saved.articles; derived = saved.derived || null;
      $("#live-claim") && ($("#live-claim").value = claim);
      status.textContent = `Saved edition: "${claim}", fetched from GDELT on ${longDate(saved.fetched)}.`;
    } else {
      claim = $("#live-claim").value.trim();
      if (!claim) { status.textContent = "Type a claim first, for example: election fraud. Or open a saved edition."; return; }
      status.innerHTML = '<span class="pulse">Asking GDELT for coverage&hellip;</span>';
      articles = await fetchGdelt(gdeltQuery(claim, $("#live-lang").value), $("#live-span").value);
      status.textContent = `GDELT returned ${articles.length} articles.`;
    }
    const data = shapeLive(articles, claim, sample && saved.on_topic ? new Set(saved.on_topic) : null, sample ? saved.match_info : null,
      sample ? saved.derived?.outlet_names || {} : {});
    if (!data.posts.length) throw new Error(`GDELT returned ${articles.length} articles, but no headline mentions the claim. In the browser the desk can only read headlines; the command line also reads each article page: python -m propagraph live "${claim}"`);
    out.innerHTML = renderLive(claim, data, derived);
    mountSpread();
    reveal(out);
  } catch (e) { status.textContent = ""; fail(out, e); }
}

// ---- wiring ----
const firstRun = { gaps: doGaps, rings: doRings, match: doMatch, network: doNetwork };
const bar = document.querySelector(".sections"), pill = bar.querySelector(".t-tabs-pill");
const tabs = [...bar.querySelectorAll(".t-tab")];
// Tabs sliding: the ink rule travels to the active section (no transition on first paint and resize).
function moveRule(tab, animate) {
  const place = () => {
    pill.style.transform = `translate(${tab.offsetLeft + 16}px, ${tab.offsetTop + tab.offsetHeight - 10}px)`;
    pill.style.width = `${tab.offsetWidth - 32}px`;
  };
  if (animate) return place();
  const prev = pill.style.transition;
  pill.style.transition = "none"; place(); void pill.offsetWidth; pill.style.transition = prev;
}
const activeTab = () => tabs.find((t) => t.getAttribute("aria-selected") === "true") || tabs[0];
requestAnimationFrame(() => moveRule(activeTab(), false));
window.addEventListener("resize", () => moveRule(activeTab(), false));
document.fonts?.ready.then(() => moveRule(activeTab(), false));

// WAI-ARIA tabs: arrow keys move between sections, Home/End jump to the ends.
bar.addEventListener("keydown", (e) => {
  const i = tabs.indexOf(document.activeElement);
  if (i < 0) return;
  const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  const t = tabs[(next + tabs.length) % tabs.length];
  t.focus();
  t.click();
});
tabs.forEach((b) => b.addEventListener("click", () => {
  tabs.forEach((x) => { x.setAttribute("aria-selected", String(x === b)); x.tabIndex = x === b ? 0 : -1; });
  if (heads.length) storyBar();
  moveRule(b, true);
  b.scrollIntoView({ block: "nearest", inline: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  // Panel reveal: the new section rises in; the old one leaves at once, like a turned page.
  document.querySelectorAll(".panel").forEach((p) => {
    const on = p.id === "tab-" + b.dataset.tab;
    if (!on) { p.hidden = true; p.setAttribute("data-open", "false"); return; }
    p.hidden = false; p.setAttribute("data-open", "false"); void p.offsetHeight; p.setAttribute("data-open", "true");
  });
  const t = b.dataset.tab;
  if (!db || !firstRun[t]) return;
  if (stale.delete(t) || (t === "network" ? !graph3d && !$("#net-out").innerHTML : !$(`#${t}-out`).innerHTML)) firstRun[t]();
  else if (t === "network" && graph3d) graph3d.width($("#net-3d").clientWidth);
}));
$("#headline").addEventListener("change", doTrace);
$("#match-text").addEventListener("input", () => { probeEdited = true; });
$("#prev-headline").addEventListener("click", () => stepHeadline(-1));
// a pasted link to another headline (#post-111) switches to it
addEventListener("hashchange", () => {
  const id = location.hash.slice(1);
  if (heads.some((h) => h?.post_id === id) && $("#headline").value !== id) { $("#headline").value = id; doTrace(); }
});
$("#next-headline").addEventListener("click", () => stepHeadline(1));
$("#run-match").addEventListener("click", doMatch);
$("#match-ai").addEventListener("change", () => { if ($("#match-out").innerHTML) doMatch(); });
document.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => { $("#match-text").value = b.dataset.example; doMatch(); }));
$("#narrative").addEventListener("change", doGaps);
$("#net-narrative").addEventListener("change", doNetwork);
$("#net-ring").addEventListener("change", doNetwork);
$("#run-cypher").addEventListener("click", doCypher);
$("#run-live").addEventListener("click", () => doLive(false));
$("#run-live-sample").addEventListener("click", () => doLive(true));
$("#run-article").addEventListener("click", doArticle);
$("#article-url").addEventListener("keydown", (e) => { if (e.key === "Enter") doArticle(); });
$("#run-factcheck").addEventListener("click", doFactcheck);
findApi();
// The saved editions: real GDELT checks stored in the repo, newest first.
fetch("editions/index.json").then((r) => r.ok ? r.json() : []).catch(() => []).then((list) => {
  $("#live-edition").innerHTML = list.length
    ? list.map((e) => `<option value="${esc(e.slug)}">"${esc(e.claim)}"${e.articles ? ` &middot; ${e.articles} articles, ${e.outlets} outlets` : ""} &middot; ${esc(longDate(e.fetched))}</option>`).join("")
    : `<option value="">The latest saved check</option>`;
});
boot().catch((e) => { const s = $("#status"); s.textContent = "The presses stopped: " + e.message; s.classList.add("err"); });
