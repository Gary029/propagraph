// Word-hashing embedder, identical to propagraph/embed.py (tests/test_parity.py checks this).
export const DIM = 256;
export const STOP_WORDS = new Set(("a an the and or of to in on for is are was were be been it its this that with as at by " +
  "from they them their we our you your he she his her not no but so if into about will " +
  "would can could has have had do does did just very than then there here what who why how").split(" "));
function fnv1a(text) {
  let h = 0x811c9dc5;
  for (const b of new TextEncoder().encode(text)) { h ^= b; h = Math.imul(h, 0x01000193) >>> 0; }
  return h >>> 0;
}
export function tokens(text) {
  const words = (text.toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => !STOP_WORDS.has(w) && w.length > 2);
  return words.map((w) => {
    for (const suf of ["ing", "ed", "es", "s"]) if (w.endsWith(suf) && w.length - suf.length >= 4) return w.slice(0, -suf.length);
    return w;
  });
}
export function embed(text) {
  const v = new Array(DIM).fill(0), t = tokens(text);
  const feats = t.concat(t.slice(1).map((b, i) => t[i] + "_" + b));
  for (const f of feats) { const h = fnv1a(f); v[h % DIM] += ((h >>> 31) & 1 ? -1 : 1) * (f.includes("_") ? 0.5 : 1); }
  const n = Math.sqrt(v.reduce((s, x) => s + x * x, 0)) || 1;
  return v.map((x) => Math.round((x / n) * 1e6) / 1e6);
}

