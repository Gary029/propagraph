// Small motion helpers for the page, built on the transitions.dev snippets in styles.css:
// text states swap (04), number subtle change (36) and a panel reveal for the 3D reading card.
const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const ms = (name, fallback) => parseFloat(getComputedStyle(document.documentElement).getPropertyValue(name)) || fallback;

/** Text states swap: the old content exits up with a blur, the new one rises in. */
export function swapHTML(el, html) {
  if (!el || el.innerHTML === html) return;
  if (reduce() || !el.innerHTML) { el.innerHTML = html; return; }
  el.classList.add("t-text-swap");
  clearTimeout(el._swap);
  el.classList.add("is-exit");
  el._swap = setTimeout(() => {
    el.innerHTML = html;
    el.classList.remove("is-exit");
    el.classList.add("is-enter-start");
    void el.offsetHeight;   // force reflow so the entry transitions
    el.classList.remove("is-enter-start");
  }, ms("--text-swap-dur", 150));
}

/** Number subtle change: only the digits that changed cross-fade, rising or falling with the value. */
export function subtleNumber(el, next) {
  const prevVal = Number(el.dataset.value ?? NaN), str = String(next);
  el.classList.add("t-subtle-number");
  el.setAttribute("aria-label", str);
  if (Number.isNaN(prevVal) || reduce()) { el.textContent = str; el.dataset.value = next; return; }
  const prev = String(prevVal), same = prev.length === str.length;
  el.style.setProperty("--subtle-dir", next >= prevVal ? "1" : "-1");
  el.classList.remove("is-animating");
  el.replaceChildren();
  [...str].forEach((ch, i) => {
    if (same && prev[i] === ch) { el.append(ch); return; }
    const slot = document.createElement("span"); slot.className = "t-subtle-slot";
    if (same) { const o = document.createElement("span"); o.className = "t-subtle-old"; o.setAttribute("aria-hidden", "true"); o.textContent = prev[i]; slot.append(o); }
    const n = document.createElement("span"); n.className = "t-subtle-new"; n.textContent = ch; slot.append(n);
    el.append(slot);
  });
  el.dataset.value = next;
  void el.offsetHeight;
  el.classList.add("is-animating");
  // once the digits have settled, leave plain text behind (the old digit must not stay in the text)
  clearTimeout(el._settle);
  el._settle = setTimeout(() => { el.classList.remove("is-animating"); el.textContent = str; }, ms("--subtle-dur", 455) + 40);
}

/** The 3D reading card: rises in the first time, then swaps its content in place as you move between sheets. */
export function showCard(card, html) {
  if (card.dataset.open === "true") { swapHTML(card, html); return; }
  card.innerHTML = html;
  card.hidden = false;
  card.dataset.open = "false";
  void card.offsetHeight;
  card.dataset.open = "true";
}
export function hideCard(card) {
  if (card.dataset.open !== "true") { card.hidden = true; return; }
  card.dataset.open = "false";
  clearTimeout(card._hide);
  card._hide = setTimeout(() => { if (card.dataset.open === "false") card.hidden = true; }, reduce() ? 0 : ms("--panel-close-dur", 350));
}

/** Turn the page like a newspaper, in 3D. A static copy of the current page lies on top. Its top-right corner lifts
 *  toward the viewer in perspective (still printed with the old page), rotates over the fold line, shows the shaded
 *  back of the newsprint, and the fold sweeps to the bottom-left, uncovering the next section. go() switches sections.
 *
 *  Geometry: the fold line is x - y = k (45 degrees), moving from the top-right corner outwards. The lifted corner is
 *  the page region with x - y > k. Its front face is rotated about the fold line by theta (0 -> 180 degrees); its back
 *  face is the same region seen after a half turn, so it is drawn at its folded-over position rotated by theta - 180. */
export function pageTurn(go, dur = 1100) {
  const sheet = document.querySelector(".sheet");
  if (reduce() || !sheet) { go(); return; }
  const r = sheet.getBoundingClientRect();
  const left = Math.max(0, r.left), W = Math.min(innerWidth, r.right) - left, H = innerHeight;
  // a WebGL canvas clones blank, so each one is copied as a picture of its last frame
  const pictures = [...sheet.querySelectorAll("canvas")].map((c) => { try { return c.width ? c.toDataURL() : null; } catch { return null; } });
  const snapshot = () => {
    const copy = sheet.cloneNode(true);
    copy.querySelectorAll("canvas").forEach((c, i) => {
      if (!pictures[i]) return;
      const img = new Image();
      img.src = pictures[i];
      img.style.cssText = c.style.cssText + `;width:${c.clientWidth || c.width}px;height:${c.clientHeight || c.height}px;display:block`;
      c.replaceWith(img);
    });
    copy.querySelectorAll("[id]").forEach((e) => e.removeAttribute("id"));
    copy.querySelectorAll("script").forEach((e) => e.remove());
    // a static snapshot: without these hooks, the tab switch and other page code leave the copy alone
    copy.querySelectorAll(".panel, [role], [data-go], [data-tab]").forEach((e) => {
      e.classList.remove("panel"); e.removeAttribute("role"); e.removeAttribute("data-go"); e.removeAttribute("data-tab");
    });
    Object.assign(copy.style, { position: "absolute", margin: 0, left: (r.left - left) + "px", top: r.top + "px", width: r.width + "px" });
    return copy;
  };
  const layer = (cls, child) => { const d = document.createElement("div"); d.className = cls; if (child) d.append(child); return d; };
  const turn = layer("page-turn");
  turn.setAttribute("aria-hidden", "true");
  Object.assign(turn.style, { left: left + "px", width: W + "px", height: H + "px" });
  const flat = layer("pt-flat", snapshot());            // the part of the old page still lying flat
  const shadow = layer("pt-shadow-wrap", layer("pt-shadow"));
  const front = layer("pt-front", snapshot());          // the lifted corner, printed side
  front.append(layer("pt-light"));
  const back = layer("pt-back");                        // the lifted corner, back of the newsprint
  const stage = layer("pt-stage");
  stage.append(flat, shadow, front, back);
  turn.append(stage);
  document.body.append(turn);

  const rect = [[0, 0], [W, 0], [W, H], [0, H]];
  const clip = (pts, side) => {                         // keep the part of a polygon where side(p) >= 0
    const out = [];
    pts.forEach((p, i) => {
      const q = pts[(i + 1) % pts.length], sp = side(p), sq = side(q);
      if (sp >= 0) out.push(p);
      if ((sp >= 0) !== (sq >= 0)) { const t = sp / (sp - sq); out.push([p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])]); }
    });
    return out;
  };
  const poly = (pts) => pts.length >= 3 ? `polygon(${pts.map(([x, y]) => `${x.toFixed(1)}px ${y.toFixed(1)}px`).join(",")})` : "polygon(0 0,0 0,0 0)";
  const easeInOut = (x) => x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  const easeOut = (x) => 1 - Math.pow(1 - x, 3);
  // time advances at most one frame (34 ms) per frame: if the browser stalls while the next section builds,
  // the turn pauses and carries on instead of jumping
  let last = null, run = 0;
  const pose = (t) => {
    const k = W - easeInOut(t) * (W + H + 60);         // the fold line sweeps from the corner to beyond the far corner
    // the corner rotates with the sweep, standing up near 90 degrees mid-turn so its depth reads, then lays over
    const theta = 180 * Math.pow(easeInOut(t), 0.75);
    const kept = clip(rect, ([x, y]) => k - (x - y));
    const lifted = clip(rect, ([x, y]) => (x - y) - k);
    const folded = lifted.map(([x, y]) => [y + k, x - k]);
    const origin = `${k.toFixed(1)}px 0px`;            // a point on the fold line; the axis runs along it, (1, 1, 0)
    flat.style.clipPath = poly(kept);
    front.style.clipPath = poly(lifted);
    front.style.transformOrigin = origin;
    front.style.transform = `rotate3d(1, 1, 0, ${(-theta).toFixed(2)}deg)`;
    back.style.clipPath = poly(folded);
    back.style.transformOrigin = origin;
    back.style.transform = `rotate3d(1, 1, 0, ${(180 - theta).toFixed(2)}deg)`;
    // the back darkens toward the fold; the cast shadow is strongest while the corner stands up
    const lift = Math.sin(theta * Math.PI / 180);
    back.style.setProperty("--shade", (0.08 + 0.3 * lift).toFixed(3));   // darkest while it stands, light once it lies
    front.style.setProperty("--light", (0.45 * lift).toFixed(3));     // light rakes across the rising printed face
    // the cast shadow: the lifted corner projected flat, narrow while it stands up, full width as it lays over
    const spread = 0.12 + 0.88 * (1 - Math.cos(theta * Math.PI / 180)) / 2;
    const cast = lifted.map(([x, y]) => {
      const px = (x + y + k) / 2, py = (x + y - k) / 2;          // foot of the point on the fold line
      return [px + spread * (y + k - px), py + spread * (x - k - py)];
    });
    shadow.style.opacity = (0.12 + 0.4 * lift).toFixed(3);
    shadow.firstChild.style.clipPath = poly(clip(cast, ([x, y]) => k - (x - y)));
  };
  const frame = (now) => {
    run += last === null ? 0 : Math.min(34, now - last);
    last = now;
    const t = Math.min(1, run / dur);
    pose(t);
    if (t < 1) requestAnimationFrame(frame); else turn.remove();
  };
  pose(0);                                              // flat and whole: nothing else shows before the first frame
  go();                                                 // the next section is now in place underneath
  // begin once the next section has had a moment to build, so the first frames are smooth
  setTimeout(() => requestAnimationFrame(() => requestAnimationFrame(frame)), 60);
}
