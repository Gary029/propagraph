// Real coverage in 3D: how one claim spread across countries and languages.
// Time runs left to right; each row is a country, in the order the story reached it. Every article is a printed
// sheet, its paper and label showing its language; a pile is several articles in one country on one day.
// A dark line is a link one article makes to another (read from the page); a light line is a near-identical
// headline (inferred, not proof); the red thread is the longest chain of copied headlines.
import { esc, safeUrl } from "./safe.js";
import { dropIn, flatSheet, lift, pose, table } from "./shapes3d.js";
import { hideCard, showCard } from "./motion.js";

const DAY_X = 30, ROW_Z = 46, STACK_Y = 1.6, MAX_ROWS = 7;
// one paper per language, in order of how much of the coverage it carries
const PAPERS = ["#e0cba5", "#c3d3e4", "#d6cbe2", "#cfdcc4", "#ead0c2", "#d9d3c4"];
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const fmtDay = (iso) => new Date(iso + (String(iso).endsWith("Z") ? "" : "Z")).toLocaleDateString("en-GB", { day: "numeric", month: "long", timeZone: "UTC" });
const fmtShort = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

/**
 * root: element with .c3-canvas, .c3-labels, .c3-card, .c3-key and controls (data-c3="play|prev|next|reset").
 * data: { posts: [{id,title,published,outlet,country,language,matched_by}], links: [{source,target,kind}], chain: [post ids, earliest first] }
 */
export function spread3d(root, data, colors) {
  const canvas = root.querySelector(".c3-canvas"), labels = root.querySelector(".c3-labels"), card = root.querySelector(".c3-card");
  const ts = (iso) => Date.parse(String(iso).endsWith("Z") ? iso : iso + "Z");
  const t0 = Math.min(...data.posts.map((p) => ts(p.published)));
  const days = (iso) => (ts(iso) - t0) / 864e5;
  const span = Math.max(1, Math.ceil(Math.max(...data.posts.map((p) => days(p.published)))));
  const x0 = -(span * DAY_X) / 2;

  // rows: countries in the order the story reached them; the rest share one row
  const firstIn = new Map();
  data.posts.forEach((p) => { if (!firstIn.has(p.country)) firstIn.set(p.country, p); });
  const order = [...firstIn.keys()];
  const shown = order.length > MAX_ROWS ? order.slice(0, MAX_ROWS - 1) : order;
  const rowOf = (c) => shown.includes(c) ? shown.indexOf(c) : shown.length;
  const narrow = canvas.clientWidth < 640;
  const rows = order.length > MAX_ROWS ? [...shown, narrow ? `+${order.length - shown.length} more` : `${order.length - shown.length} more countries`] : shown;
  const z0 = -((rows.length - 1) * ROW_Z) / 2;

  // papers: one per language, most common first
  const langs = Object.entries(data.posts.reduce((m, p) => (m[p.language] = (m[p.language] || 0) + 1, m), {}))
    .sort((a, b) => b[1] - a[1]).map(([l]) => l);
  const paper = (l) => PAPERS[Math.min(langs.indexOf(l), PAPERS.length - 1)];

  const chainIdx = new Map(data.chain.map((id, i) => [id, i]));
  const firsts = new Set([...firstIn.values()].map((p) => p.id));
  // piles: articles in one row on one day; a big pile is squeezed so it stays on screen, and gets a count label
  const pileKey = (p) => rowOf(p.country) + ":" + Math.floor(days(p.published));
  const pileSize = data.posts.reduce((m, p) => (m[pileKey(p)] = (m[pileKey(p)] || 0) + 1, m), {});
  const pile = new Map();
  const nodes = data.posts.map((p) => {
    const row = rowOf(p.country), key = pileKey(p);
    const k = pile.get(key) || 0; pile.set(key, k + 1);
    const step = STACK_Y * Math.min(1, 16 / pileSize[key]);
    return { ...p, row, first: firsts.has(p.id), pileKey: key, fx: x0 + days(p.published) * DAY_X, fy: step * k, fz: z0 + row * ROW_Z };
  });
  const byId = new Map(nodes.map((n) => [n.id, n]));
  // LIKELY_ECHOES and CITES point from the later article to the earlier one; draw them earlier -> later
  const links = data.links.filter((l) => byId.has(l.source) && byId.has(l.target)).map((l) => {
    const red = chainIdx.has(l.source) && chainIdx.has(l.target) && Math.abs(chainIdx.get(l.source) - chainIdx.get(l.target)) === 1;
    return { source: l.target, target: l.source, kind: l.kind, red };
  });
  const xEnd = x0 + span * DAY_X + 14;
  rows.forEach((_, r) => {
    nodes.push({ id: "row-a:" + r, guide: true, fx: x0 - 14, fy: -0.4, fz: z0 + r * ROW_Z }, { id: "row-b:" + r, guide: true, fx: xEnd, fy: -0.4, fz: z0 + r * ROW_Z });
    links.push({ source: "row-a:" + r, target: "row-b:" + r, kind: "guide" });
  });

  const G = ForceGraph3D({ controlType: "orbit", rendererConfig: { antialias: true, alpha: true, preserveDrawingBuffer: true } })(canvas)
    .backgroundColor("#efe8da").showNavInfo(false)
    .width(canvas.clientWidth).height(canvas.clientHeight)
    .cooldownTicks(1).warmupTicks(1)
    .nodeVisibility((n) => !n.guide)
    .nodeThreeObject((n) => n.guide ? null : flatSheet("article", n.first ? colors.origin : colors.ink, n.first ? 16 : 11,
      n.language.toUpperCase().slice(0, 12), paper(n.language), { id: n.id, outlet: n.outlet, title: n.title, date: fmtShort(n.published) }))
    .nodeLabel((n) => n.guide ? "" : `<b>${esc(n.outlet)}</b><br>${esc(n.country)} &middot; ${esc(n.language)}`)
    .linkColor((l) => l.kind === "guide" ? "#cbbfa6" : l.red ? colors.origin : l.kind === "CITES" ? "#2b2925" : "#a59d8e")
    .linkWidth((l) => l.red ? 2.4 : l.kind === "CITES" ? 0.8 : l.kind === "guide" ? 0.4 : 0.3).linkOpacity(0.75)
    .linkCurvature((l) => l.kind === "guide" ? 0 : 0.3).linkCurveRotation((l) => l.kind === "guide" ? 0 : Math.PI / 2)
    .linkDirectionalParticles((l) => l.red && !reduceMotion() ? 3 : 0)
    .linkDirectionalParticleWidth(2.2).linkDirectionalParticleSpeed(0.008).linkDirectionalParticleColor(() => colors.origin)
    .graphData({ nodes, links });
  const top = table(xEnd - x0 + 50, (rows.length - 1) * ROW_Z + 70, span + 1);
  top.position.set((x0 - 30 + xEnd + 20) / 2, -1.2, 0);
  G.scene().add(top);
  // entrance: the sheets settle onto the table in date order, once their 3D objects exist
  let landed = false;
  G.onEngineStop(() => {
    if (landed) return;
    landed = true;
    dropIn(nodes.filter((n) => !n.guide).sort((a, b) => a.published.localeCompare(b.published)).map((n) => n.__threeObj));
  });

  const aspect = Math.max(0.5, canvas.clientWidth / Math.max(1, canvas.clientHeight));
  const far = Math.max(220, span * DAY_X * 0.7, rows.length * ROW_Z * 0.9) * Math.max(1, 1.7 / aspect);
  const cx = aspect < 1.2 ? -12 - span * DAY_X * 0.2 : -12;
  const home = () => G.cameraPosition({ x: cx, y: far * 1.05, z: far * 0.85 }, { x: cx, y: 0, z: 14 }, reduceMotion() ? 0 : 900);
  home();

  // labels: country rows, days, and "first in <country>" tags
  const tags = [];
  const addTag = (cls, text, pos) => { const d = document.createElement("div"); d.className = "c3-tag " + cls; d.textContent = text; labels.appendChild(d); tags.push({ d, pos }); };
  rows.forEach((name, r) => addTag("lane", name, { x: x0 - 16, y: 0, z: z0 + r * ROW_Z }));
  for (let d = 0; d <= span; d += span > 9 ? 2 : 1) addTag("tick", fmtShort(new Date(t0 + d * 864e5).toISOString()), { x: x0 + d * DAY_X, y: -6, z: z0 + (rows.length - 1) * ROW_Z + 26 });
  const steps = nodes.filter((n) => n.first && n.row < shown.length).sort((a, b) => a.published.localeCompare(b.published));
  steps.forEach((n, i) => addTag(i === 0 ? "hop origin" : "hop", i === 0 ? "First seen" : "First in " + n.country, { x: n.fx, y: n.fy, z: n.fz }));
  // count labels on the big piles: a burst of near-identical copies on one day is the mark of syndication
  Object.entries(pileSize).filter(([, n]) => n >= 8).forEach(([key, n]) => {
    const topSheet = nodes.filter((x) => x.pileKey === key).reduce((a, b) => (b.fy > a.fy ? b : a));
    addTag("pilecount", `${n} articles in one day`, { x: topSheet.fx, y: topSheet.fy + 4, z: topSheet.fz });
  });
  let raf = 0;
  const place = () => {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    tags.forEach(({ d, pos }) => {
      const s = G.graph2ScreenCoords(pos.x, pos.y, pos.z);
      d.style.transform = `translate(${s.x}px, ${s.y}px)`;
      d.style.visibility = s.x > -40 && s.x < w + 40 && s.y > -20 && s.y < h + 20 ? "visible" : "hidden";
    });
    raf = requestAnimationFrame(place);
  };
  place();

  const count = (c) => data.posts.filter((p) => p.country === c).length;
  const describe = (n, i) => {
    const lead = i === 0 ? "First seen anywhere" : i >= 0 ? `Reaches ${esc(n.country)}, step ${i + 1} of ${steps.length}` : esc(n.country);
    const after = count(n.country) - 1;
    const why = i === 0 ? "The earliest article GDELT saw on this claim."
      : i > 0 ? `${after ? `${after} more article${after === 1 ? "" : "s"} in ${esc(n.country)} followed.` : "The only article from this country."}${n.matched_by === "ai" ? " Matched on meaning by the multilingual model: it shares no key words with the claim." : ""}`
      : chainIdx.has(n.id) ? "Part of the longest chain of near-identical headlines: likely copied, not proven." : "";
    return `<p class="c3-step">${lead}</p><h4>${esc(n.outlet)}</h4><p class="c3-meta">${esc(n.country)} &middot; ${esc(n.language)} &middot; ${esc(fmtDay(n.published))}</p><p class="c3-title">${esc(n.title)}</p>${why ? `<p class="c3-why">${why}</p>` : ""}${n.url ? `<p class="c3-open"><a href="${esc(safeUrl(n.url))}" target="_blank" rel="noopener noreferrer">Read the article at ${esc(n.outlet)} &rarr;</a></p>` : ""}`;
  };
  let opened = null;
  const focus = (n, i) => {
    if (opened !== n) { lift(opened?.__threeObj, false); lift(n.__threeObj, true); opened = n; }
    G.cameraPosition({ x: n.fx + 10, y: n.fy + 70, z: n.fz + 98 }, { x: n.fx, y: n.fy, z: n.fz }, reduceMotion() ? 0 : 1100);
    showCard(card, describe(n, i));
  };
  let step = -1, timer = 0;
  const playBtn = root.querySelector('[data-c3="play"]');
  const go = (i) => { step = Math.max(0, Math.min(steps.length - 1, i)); focus(steps[step], step); };
  const stop = () => { clearInterval(timer); timer = 0; playBtn.textContent = "Play the spread"; };
  const play = () => {
    if (timer) return stop();
    playBtn.textContent = "Pause";
    go(step >= steps.length - 1 ? 0 : step + 1);
    timer = setInterval(() => step >= steps.length - 1 ? stop() : go(step + 1), 3400);
  };
  const on = (k, f) => root.querySelector(`[data-c3="${k}"]`).addEventListener("click", f);
  on("play", play);
  on("prev", () => { stop(); go(step - 1); });
  on("next", () => { stop(); go(step + 1); });
  on("reset", () => { stop(); step = -1; hideCard(card); lift(opened?.__threeObj, false); opened = null; home(); });
  // hover: a sheet lifts a little under the pointer
  G.onNodeHover((n, prev) => {
    if (prev && !prev.guide && prev !== opened) pose(prev.__threeObj, "rest", 220);
    if (n && !n.guide && n !== opened) pose(n.__threeObj, "hover", 220);
    canvas.style.cursor = n && !n.guide ? "pointer" : "";
  });
  G.onNodeClick((n) => { if (n.guide) return; stop(); const i = steps.indexOf(n); if (i >= 0) step = i; focus(n, i); });
  canvas.addEventListener("pointerdown", () => timer && stop());
  const onResize = () => G.width(canvas.clientWidth).height(canvas.clientHeight);
  addEventListener("resize", onResize);

  // the key lists the language papers actually used
  root.querySelector(".c3-langs").innerHTML = langs.slice(0, PAPERS.length).map((l) =>
    `<i class="sw-sheet" style="background:${paper(l)}"></i>${esc(l)}`).join(" ");
  return () => { stop(); cancelAnimationFrame(raf); removeEventListener("resize", onResize); G._destructor?.(); canvas.innerHTML = ""; labels.innerHTML = ""; };
}
