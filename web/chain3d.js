// The chain in 3D: every post of one narrative on a table, time left to right, one row per kind of source.
// Each mark has one job: a printed sheet is a post (paper tinted by the kind of source, size = the audience of its
// source), a pile is several posts on one day, a grey line is one post citing another, and the red thread is the
// laundering chain with dots flowing from the origin towards the headline.
import { esc } from "./safe.js";
import { dropIn, flatSheet, lift, pose, table } from "./shapes3d.js";
import { hideCard, showCard } from "./motion.js";

const LANES = ["anonymous", "fringe", "influencer", "mainstream"];
const LANE_NAME = { anonymous: "Anonymous", fringe: "Fringe sites", influencer: "Influencers", mainstream: "Mainstream news" };
const LANE_Z = { anonymous: -96, fringe: -32, influencer: 32, mainstream: 96 };
const DAY_X = 34, STACK_Y = 1.7;   // sheets in a pile sit on top of each other
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

const fmtDay = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", timeZone: "UTC" });
const fmtFollowers = (n) => n >= 1e6 ? (n / 1e6).toFixed(1) + " million" : Number(n).toLocaleString("en-GB");
const fmtShort = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

/**
 * root: element holding .c3-canvas, .c3-labels, .c3-card, and the controls (data-c3="play|prev|next|reset").
 * data: { posts: [{id,title,published,source,source_type,followers}], cites: [{source,target}], path: trace rows (hop 0 = origin) }
 */
export function chain3d(root, data, colors) {
  const canvas = root.querySelector(".c3-canvas"), labels = root.querySelector(".c3-labels"), card = root.querySelector(".c3-card");
  const t0 = Math.min(...data.posts.map((p) => Date.parse(p.published)));
  const days = (iso) => (Date.parse(iso) - t0) / 864e5;
  const span = Math.max(1, Math.ceil(Math.max(...data.posts.map((p) => days(p.published)))));
  const x0 = -(span * DAY_X) / 2;
  const pathIds = data.path.map((r) => r.post_id), hopOf = new Map(pathIds.map((id, i) => [id, i]));

  // stack posts that share a row and a day, so a busy day reads as a taller pile
  const pile = new Map();
  const nodes = [...data.posts].sort((a, b) => a.published.localeCompare(b.published)).map((p) => {
    const key = p.source_type + ":" + Math.floor(days(p.published));
    const k = pile.get(key) || 0; pile.set(key, k + 1);
    const onPath = hopOf.has(p.id);
    return { ...p, onPath, hop: hopOf.get(p.id), origin: hopOf.get(p.id) === 0,
      fx: x0 + days(p.published) * DAY_X, fy: STACK_Y * k, fz: LANE_Z[p.source_type] ?? 0 };
  });
  const byId = new Map(nodes.map((n) => [n.id, n]));
  // CITES points from the newer post to the older one; the drawn thread runs origin -> headline so its dots flow forward
  const links = data.cites.filter((c) => byId.has(c.source) && byId.has(c.target)).map((c) => {
    const path = hopOf.has(c.source) && hopOf.has(c.target) && hopOf.get(c.source) === hopOf.get(c.target) + 1;
    return path ? { source: c.target, target: c.source, path } : { source: c.source, target: c.target, path };
  });
  // the table: faint lane rules and a time axis, drawn as links between invisible anchor points
  const xEnd = x0 + span * DAY_X + 14;
  LANES.forEach((l) => {
    nodes.push({ id: "lane-a:" + l, guide: true, fx: x0 - 14, fy: -0.4, fz: LANE_Z[l] }, { id: "lane-b:" + l, guide: true, fx: xEnd, fy: -0.4, fz: LANE_Z[l] });
    links.push({ source: "lane-a:" + l, target: "lane-b:" + l, guide: true });
  });

  const audience = (n) => Math.max(1, Math.log10(Math.max(10, n.followers || 10)) - 1.5);
  const color = (n) => n.origin ? colors.origin : colors[n.source_type] || colors.ink;
  const G = ForceGraph3D({ controlType: "orbit", rendererConfig: { antialias: true, alpha: true, preserveDrawingBuffer: true } })(canvas)
    .backgroundColor("#efe8da").showNavInfo(false)
    .width(canvas.clientWidth).height(canvas.clientHeight)
    .cooldownTicks(1).warmupTicks(1)
    .nodeVisibility((n) => !n.guide).linkVisibility(() => true)
    .nodeThreeObject((n) => n.guide ? null : flatSheet(n.origin ? "origin" : n.source_type, color(n), Math.max(n.onPath ? 15 : 0, (9 + audience(n) * 3.2) * (n.onPath ? 1.2 : 1)),
      null, null, { id: n.id, outlet: n.source, title: n.title, date: fmtShort(n.published) }))
    .nodeLabel((n) => n.guide ? "" : `<b>${esc(n.source)}</b><br>${esc(fmtDay(n.published))}`)
    .linkColor((l) => l.guide ? "#cbbfa6" : l.path ? colors.origin : "#8d867a")
    .linkWidth((l) => l.path ? 2.6 : l.guide ? 0.4 : 0.35).linkOpacity(0.7)
    .linkCurvature((l) => l.path ? 0.35 : 0).linkCurveRotation((l) => l.path ? Math.PI / 2 : 0)
    .linkDirectionalParticles((l) => l.path && !reduceMotion() ? 3 : 0)
    .linkDirectionalParticleWidth(2.4).linkDirectionalParticleSpeed(0.008)
    .linkDirectionalParticleColor(() => colors.origin)
    .graphData({ nodes, links });
  // the table everything is laid out on
  const tableW = xEnd - x0 + 50, tableD = 2 * LANE_Z.mainstream + 80;
  const top = table(tableW, tableD, span + 1);
  top.position.set((x0 - 30 + xEnd + 20) / 2, -1.2, 10);
  G.scene().add(top);
  // entrance: the sheets settle onto the table in date order, once their 3D objects exist
  let landed = false;
  G.onEngineStop(() => {
    if (landed) return;
    landed = true;
    dropIn(nodes.filter((n) => !n.guide).sort((a, b) => a.published.localeCompare(b.published)).map((n) => n.__threeObj));
  });

  // a three-quarter view from above the table, far enough back to hold every day and every row
  // narrow screens need the camera further back to keep every row and day in view
  const aspect = Math.max(0.5, canvas.clientWidth / Math.max(1, canvas.clientHeight));
  const far = Math.max(230, span * DAY_X * 0.72) * Math.max(1, 1.7 / aspect);
  const cx = aspect < 1.2 ? -12 - span * DAY_X * 0.2 : -12;     // leave room for the row names on narrow screens
  const home = () => G.cameraPosition({ x: cx, y: far * 1.05, z: far * 0.78 }, { x: cx, y: 0, z: 8 }, reduceMotion() ? 0 : 900);
  home();

  // HTML labels pinned to 3D points: row names, day ticks, hop tags
  const tags = [];
  const addTag = (cls, html, pos) => { const d = document.createElement("div"); d.className = "c3-tag " + cls; d.innerHTML = html; labels.appendChild(d); tags.push({ d, pos }); };
  const SHORT = { anonymous: "Anon.", fringe: "Fringe", influencer: "Influencers", mainstream: "Mainstream" };
  LANES.forEach((l) => addTag("lane", aspect < 1.2 ? SHORT[l] : LANE_NAME[l], { x: x0 - 16, y: 0, z: LANE_Z[l] }));
  for (let d = 0; d <= span; d += span > 9 ? 2 : 1) addTag("tick", fmtShort(new Date(t0 + d * 864e5).toISOString()), { x: x0 + d * DAY_X, y: -6, z: LANE_Z.mainstream + 30 });
  nodes.filter((n) => n.onPath).forEach((n) => addTag(n.origin ? "hop origin" : "hop", n.origin ? "Origin" : "Hop " + n.hop, { x: n.fx, y: 0, z: n.fz }));
  let raf = 0;
  const place = () => {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    tags.forEach(({ d, pos }) => {
      const s = G.graph2ScreenCoords(pos.x, pos.y, pos.z);
      const vis = s.x > -40 && s.x < w + 40 && s.y > -20 && s.y < h + 20;
      d.style.transform = `translate(${s.x}px, ${s.y}px)`; d.style.visibility = vis ? "visible" : "hidden";
    });
    raf = requestAnimationFrame(place);
  };
  place();

  // the reading card
  const describe = (n) => {
    if (!n.onPath) return `<p class="c3-step">Not on the main chain</p><h4>${esc(n.source)}</h4><p class="c3-meta">${esc(LANE_NAME[n.source_type] || n.source_type)} &middot; ${esc(fmtDay(n.published))}${n.followers ? ` &middot; ${fmtFollowers(n.followers)} followers` : ""}</p><p class="c3-title">${esc(n.title)}</p>${n.text ? `<p class="c3-body">${esc(n.text)}</p>` : ""}<p class="c3-why">One of ${data.posts.length} posts repeating this narrative. It adds volume, which makes the claim look widely reported.</p>`;
    const r = data.path[n.hop], prev = data.path[n.hop - 1];
    const what = n.origin ? "The claim first appears here, citing nobody."
      : n.hop === data.path.length - 1 ? `The claim reaches ${esc(LANE_NAME[n.source_type].toLowerCase())}, citing ${esc(prev.source)}. Its audience can no longer see the anonymous start.`
      : `Rewrites the claim and cites ${esc(prev.source)}, so it looks sourced.`;
    const added = r.added?.length ? `<p class="c3-meta">Adds: ${r.added.map(esc).join(", ")}</p>` : "";
    return `<p class="c3-step">${n.origin ? "Origin" : `Hop ${n.hop} of ${data.path.length - 1}`}</p><h4>${esc(n.source)}</h4><p class="c3-meta">${esc(LANE_NAME[n.source_type] || n.source_type)} &middot; ${esc(fmtDay(n.published))}${n.followers ? ` &middot; ${fmtFollowers(n.followers)} followers` : ""}</p><p class="c3-title">${esc(n.title)}</p>${n.text ? `<p class="c3-body">${esc(n.text)}</p>` : ""}<p class="c3-why">${what}</p>${added}`;
  };
  let opened = null;
  const focus = (n) => {
    if (opened !== n) { lift(opened?.__threeObj, false); lift(n.__threeObj, true); opened = n; }
    const d = 70;
    G.cameraPosition({ x: n.fx + 10, y: n.fy + d, z: n.fz + d * 1.4 }, { x: n.fx, y: n.fy, z: n.fz }, reduceMotion() ? 0 : 1100);
    showCard(card, describe(n));
  };

  let step = -1, timer = 0;
  const pathNodes = pathIds.map((id) => byId.get(id)).filter(Boolean);
  const go = (i) => { step = Math.max(0, Math.min(pathNodes.length - 1, i)); focus(pathNodes[step]); };
  const stop = () => { clearInterval(timer); timer = 0; root.querySelector('[data-c3="play"]').textContent = "Play the chain"; };
  const play = () => {
    if (timer) return stop();
    root.querySelector('[data-c3="play"]').textContent = "Pause";
    go(step >= pathNodes.length - 1 ? 0 : step + 1);
    timer = setInterval(() => step >= pathNodes.length - 1 ? stop() : go(step + 1), 3400);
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
  G.onNodeClick((n) => { if (n.guide) return; stop(); if (n.onPath) step = n.hop; focus(n); });
  canvas.addEventListener("pointerdown", () => timer && stop());
  const onResize = () => G.width(canvas.clientWidth).height(canvas.clientHeight);
  addEventListener("resize", onResize);

  return () => { stop(); cancelAnimationFrame(raf); removeEventListener("resize", onResize); G._destructor?.(); canvas.innerHTML = ""; labels.innerHTML = ""; };
}
