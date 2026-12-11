// Shapes for the 3D views, so each kind of thing reads differently at a glance:
//   a post is a printed sheet (paper tinted by the kind of source, the type printed on it, size = audience),
//   a community is a round crowd badge (green: the fact-check reached it; black: it never did),
//   a ring account is a small "@" badge.
// Textures are drawn once per kind on a canvas and shared.

let THREE = null;
export async function loadThree() {
  THREE ||= await import("./vendor/three/three.module.js");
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

/** Flat sheet lying on the table (front-page chain). w is the width in world units. */
export function flatSheet(kind, accent, w, label = null, stock = null) {
  const h = w * 0.69;
  const top = new THREE.MeshLambertMaterial({ map: sheetTexture(kind, accent, label, stock) });
  const edge = new THREE.MeshLambertMaterial({ color: stock || STOCK[kind] || "#e8e0cf" });
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, 0.8, h), [edge, edge, top, edge, edge, edge]);
  m.rotation.y = -0.06;
  return m;
}

/** Card that always faces the viewer (network view). */
export function cardSprite(kind, accent, w) {
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: sheetTexture(kind, accent) }));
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
