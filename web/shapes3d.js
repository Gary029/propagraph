// Shapes for the 3D views, so each kind of thing reads differently at a glance:
//   a post is a printed sheet (paper tinted by the kind of source, the type printed on it, size = audience),
//   a community is a round crowd badge (green: the fact-check reached it; black: it never did),
//   a ring account is a small "@" badge.
// Textures are drawn once per kind on a canvas and shared.

let THREE = null;
export async function loadThree() {
  THREE ||= await import("./vendor/three/three.module.js");
  await document.fonts.ready;      // sheets are printed in the paper's own typefaces
  return THREE;
}

// paper stock per kind of source, as in the Blender plate; ink and accent from the page palette
const STOCK = { anonymous: "#cdc8be", fringe: "#e0cba5", influencer: "#d6cbe2", mainstream: "#c3d3e4", origin: "#e2a9a2" };
const LABEL = { anonymous: "ANONYMOUS", fringe: "FRINGE SITE", influencer: "INFLUENCER", mainstream: "MAINSTREAM", origin: "ORIGIN" };
const cache = new Map();

function canvas(w, h) { const c = document.createElement("canvas"); c.width = w; c.height = h; return [c, c.getContext("2d")]; }

function texture(c) {
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

/** A printed sheet: stock colour, type label in its accent colour, a headline bar and lines of text. */
export function sheetTexture(kind, accent, label = null, stock = null) {
  const key = ["sheet", kind, label, stock].join(":");
  if (cache.has(key)) return cache.get(key);
  const [c, g] = canvas(320, 220);
  g.fillStyle = stock || STOCK[kind] || "#e8e0cf"; g.fillRect(0, 0, 320, 220);
  g.strokeStyle = "#161513"; g.lineWidth = 4; g.strokeRect(2, 2, 316, 216);
  g.fillStyle = accent; g.font = "800 26px 'Libre Franklin', Arial, sans-serif"; g.textBaseline = "top";
  g.fillText(label || LABEL[kind] || kind.toUpperCase(), 18, 16);
  g.fillStyle = "#161513"; g.fillRect(18, 52, 284, 3);
  g.fillRect(18, 68, 250, 16); g.fillRect(18, 92, 190, 16);                // headline
  g.fillStyle = "rgba(22,21,19,.55)";
  for (let y = 124; y <= 196; y += 14) g.fillRect(18, y, y === 196 ? 160 : 284, 6);   // body text
  const t = texture(c);
  cache.set(key, t);
  return t;
}

/** A round badge with a glyph: communities (crowd of dots) and ring accounts (@). */
function badgeTexture(key, fill, draw) {
  if (cache.has(key)) return cache.get(key);
  const [c, g] = canvas(256, 256);
  g.beginPath(); g.arc(128, 128, 120, 0, Math.PI * 2); g.fillStyle = fill; g.fill();
  g.lineWidth = 8; g.strokeStyle = "#f5f0e6"; g.stroke();
  draw(g);
  const t = texture(c);
  cache.set(key, t);
  return t;
}

const crowd = (g) => {
  g.fillStyle = "#f5f0e6";
  [[128, 92], [84, 116], [172, 116], [104, 160], [152, 160], [128, 128]].forEach(([x, y]) => {
    g.beginPath(); g.arc(x, y - 10, 13, 0, Math.PI * 2); g.fill();          // head
    g.beginPath(); g.ellipse(x, y + 18, 20, 14, 0, Math.PI, 0); g.fill();   // shoulders
  });
};
const at = (g) => { g.fillStyle = "#161513"; g.font = "900 150px Georgia, serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("@", 128, 136); };

/** Word-wrap text onto a canvas; returns the y after the last line. Stops at maxLines with an ellipsis. */
function wrap(g, text, x, y, width, lineH, maxLines) {
  const words = String(text || "").split(/\s+/);
  let line = "", n = 0;
  for (let i = 0; i < words.length; i++) {
    const test = line ? line + " " + words[i] : words[i];
    if (g.measureText(test).width > width && line) {
      if (++n === maxLines) { g.fillText(line.replace(/[,.;:]?$/, "") + "…", x, y); return y + lineH; }
      g.fillText(line, x, y); y += lineH; line = words[i];
    } else line = test;
  }
  if (line) { g.fillText(line, x, y); y += lineH; }
  return y;
}

/** A sheet printed with one real post: the outlet as masthead, the kind of source, the date and the headline. */
export function postTexture(post, kind, accent, label = null, stock = null) {
  const key = "post:" + post.id + ":" + kind;
  if (cache.has(key)) return cache.get(key);
  const [c, g] = canvas(640, 440);
  g.fillStyle = stock || STOCK[kind] || "#e8e0cf"; g.fillRect(0, 0, 640, 440);
  g.strokeStyle = "#161513"; g.lineWidth = 6; g.strokeRect(3, 3, 634, 434);
  g.textBaseline = "top"; g.fillStyle = "#161513";
  g.font = "700 44px 'Bodoni Moda', Georgia, serif";
  wrap(g, post.outlet || post.source || "", 28, 22, 584, 48, 1);
  g.fillRect(28, 78, 584, 4);
  g.font = "800 22px 'Libre Franklin', Arial, sans-serif"; g.fillStyle = accent;
  g.fillText((label || LABEL[kind] || kind).toUpperCase(), 28, 94);
  g.fillStyle = "#4a463f"; g.textAlign = "right";
  g.fillText(post.date || "", 612, 94); g.textAlign = "left";
  g.fillStyle = "#161513"; g.fillRect(28, 126, 584, 2);
  g.font = "700 40px 'Libre Caslon Text', Georgia, serif";
  const y = wrap(g, post.title, 28, 142, 584, 46, 4);
  g.fillStyle = "rgba(22,21,19,.4)";
  for (let ly = y + 14; ly < 410; ly += 18) g.fillRect(28, ly, ly + 18 >= 410 ? 360 : 584, 7);   // body text
  const t = texture(c);
  cache.set(key, t);
  return t;
}

/** Flat sheet lying on the table. Pass post to print that post on it. The sheet sits inside a group, so
 *  lift() can raise and tilt it toward the viewer without fighting the graph's own positioning. */
export function flatSheet(kind, accent, w, label = null, stock = null, post = null) {
  const h = w * 0.69;
  const map = post ? postTexture(post, kind, accent, label, stock) : sheetTexture(kind, accent, label, stock);
  const top = new THREE.MeshLambertMaterial({ map });
  const edge = new THREE.MeshLambertMaterial({ color: stock || STOCK[kind] || "#e8e0cf" });
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, 0.8, h), [edge, edge, top, edge, edge, edge]);
  m.rotation.y = -0.06;
  const g = new THREE.Group();
  g.add(m);
  g.userData.sheet = m;
  g.userData.h = h;
  return g;
}

/** Move a sheet between its states: "rest" on the table, "hover" lifted a little, "open" lifted and tilted
 *  up toward the viewer like a newspaper picked up off the table. Eased over ~450 ms; instant with reduced motion. */
const POSE = { rest: { y: 0, rx: 0, s: 1 }, hover: { y: 0.18, rx: 0.12, s: 1.06 }, open: { y: 0.9, rx: 1.05, s: 1.35 } };
export function pose(group, state, dur = 450) {
  const m = group?.userData?.sheet;
  if (!m) return;
  const h = group.userData.h, p = POSE[state];
  const to = { y: p.y * h, rx: p.rx, s: p.s };
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { m.position.y = to.y; m.rotation.x = to.rx; m.scale.setScalar(to.s); return; }
  const from = { y: m.position.y, rx: m.rotation.x, s: m.scale.x }, t0 = performance.now();
  cancelAnimationFrame(m.userData.anim || 0);
  const step = (now) => {
    const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);   // ease-out cubic
    m.position.y = from.y + (to.y - from.y) * e;
    m.rotation.x = from.rx + (to.rx - from.rx) * e;
    m.scale.setScalar(from.s + (to.s - from.s) * e);
    if (k < 1) m.userData.anim = requestAnimationFrame(step);
  };
  m.userData.anim = requestAnimationFrame(step);
}
export const lift = (group, open) => pose(group, open ? "open" : "rest");

/** Sheets settle onto the table one after another, in the order given (date order): each drops from above
 *  with a slight turn and lands with an ease-out. The whole entrance stays under ~1.6 s however many sheets. */
export function dropIn(groups) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const gap = Math.min(40, 1100 / Math.max(1, groups.length)), dur = 520, t0 = performance.now();
  const items = groups.map((g, i) => ({ m: g?.userData?.sheet, delay: i * gap })).filter((x) => x.m);
  items.forEach(({ m }) => { m.position.y = 26; m.rotation.z = 0.35; m.scale.setScalar(0.85); m.visible = false; });
  const step = (now) => {
    let busy = false;
    items.forEach((it) => {
      const k = (now - t0 - it.delay) / dur;
      if (k < 0) { busy = true; return; }
      const c = Math.min(1, k), e = 1 - Math.pow(1 - c, 3);
      it.m.visible = true;
      it.m.position.y = 26 * (1 - e);
      it.m.rotation.z = 0.35 * (1 - e);
      it.m.scale.setScalar(0.85 + 0.15 * e);
      if (c < 1) busy = true;
    });
    if (busy) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/** Card that always faces the viewer (network view); printed with the post when one is given. */
export function cardSprite(kind, accent, w, post = null) {
  const map = post ? postTexture(post, kind, accent) : sheetTexture(kind, accent);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map }));
  s.scale.set(w, w * 0.69, 1);
  return s;
}

export function communitySprite(reached, size) {
  const t = badgeTexture(reached ? "crowd:yes" : "crowd:no", reached ? "#2f6b3a" : "#161513", crowd);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t }));
  s.scale.set(size, size, 1);
  return s;
}

export function accountSprite(size) {
  const t = badgeTexture("account", "#d9a6a6", at);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t }));
  s.scale.set(size, size, 1);
  return s;
}

/** The table under the front-page chain: paper with faint day columns and row rules. */
export function table(width, depth, cols) {
  const [c, g] = canvas(1024, Math.round(1024 * depth / width));
  g.fillStyle = "#e4dac4"; g.fillRect(0, 0, c.width, c.height);
  g.strokeStyle = "rgba(22,21,19,.14)"; g.lineWidth = 2;
  for (let i = 0; i <= cols; i++) { const x = (i / cols) * c.width; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, c.height); g.stroke(); }
  const m = new THREE.Mesh(new THREE.PlaneGeometry(width, depth), new THREE.MeshLambertMaterial({ map: texture(c) }));
  m.rotation.x = -Math.PI / 2;
  return m;
}
