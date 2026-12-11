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

/** Turn the page like a newspaper: a copy of the current page lies on top, its top-right corner folds over and the
 *  page peels away diagonally to the bottom-left, uncovering the next section underneath. go() switches sections.
 *  The fold line runs at 45 degrees (x - y = k); the folded flap is the peeled corner reflected across that line. */
export function pageTurn(go, dur = 820) {
  const sheet = document.querySelector(".sheet");
  if (reduce() || !sheet) { go(); return; }
  const r = sheet.getBoundingClientRect();
  const left = Math.max(0, r.left), W = Math.min(innerWidth, r.right) - left, H = innerHeight;
  const turn = document.createElement("div");
  turn.className = "page-turn";
  turn.setAttribute("aria-hidden", "true");
  Object.assign(turn.style, { left: left + "px", width: W + "px", height: H + "px" });
  const page = document.createElement("div"), shade = document.createElement("div"), flap = document.createElement("div");
  page.className = "page-turn-page"; shade.className = "page-turn-shade"; flap.className = "page-turn-flap";
  shade.append(flap);                        // the shadow sits on the wrapper, so the flap's clipping cannot cut it off
  const copy = sheet.cloneNode(true);
  copy.querySelectorAll("[id]").forEach((e) => e.removeAttribute("id"));
  copy.querySelectorAll("script").forEach((e) => e.remove());
  // a static snapshot: without these hooks, the tab switch and other page code leave the copy alone
  copy.querySelectorAll(".panel, [role], [data-go], [data-tab]").forEach((e) => {
    e.classList.remove("panel"); e.removeAttribute("role"); e.removeAttribute("data-go"); e.removeAttribute("data-tab");
  });
  Object.assign(copy.style, { position: "absolute", margin: 0, left: (r.left - left) + "px", top: r.top + "px", width: r.width + "px" });
  page.append(copy);
  turn.append(page, shade);
  document.body.append(turn);
  go();                                     // the next section is now in place underneath

  const rect = [[0, 0], [W, 0], [W, H], [0, H]];
  // keep the part of a polygon on one side of the fold line: side(p) >= 0
  const clip = (pts, side) => {
    const out = [];
    pts.forEach((p, i) => {
      const q = pts[(i + 1) % pts.length], sp = side(p), sq = side(q);
      if (sp >= 0) out.push(p);
      if ((sp >= 0) !== (sq >= 0)) { const t = sp / (sp - sq); out.push([p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])]); }
    });
    return out;
  };
  const poly = (pts) => pts.length ? `polygon(${pts.map(([x, y]) => `${x.toFixed(1)}px ${y.toFixed(1)}px`).join(",")})` : "polygon(0 0,0 0,0 0)";
  // start the clock on the first frame after the new section has been built (a 3D view can take a moment),
  // so the whole turn is seen instead of jumping to its end
  // time only advances by at most one frame (34 ms) per frame: if the browser stalls while the next section
  // builds, the turn pauses and carries on instead of jumping to its end
  let last = null, run = 0;
  const frame = (now) => {
    run += last === null ? 0 : Math.min(34, now - last);
    last = now;
    const t = Math.min(1, run / dur);
    const e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;       // ease-in-out: lift, sweep, settle
    const k = W - e * (W + H + 40);                                            // fold line x - y = k, from the corner outwards
    const kept = clip(rect, ([x, y]) => k - (x - y));                          // the page still lying flat
    const peeled = clip(rect, ([x, y]) => (x - y) - k);                        // the corner that has lifted
    const folded = peeled.map(([x, y]) => [y + k, x - k]);                     // reflected over the fold: the back of the page
    page.style.clipPath = poly(kept);
    flap.style.clipPath = poly(folded);
    if (t < 1) requestAnimationFrame(frame); else turn.remove();
  };
  requestAnimationFrame(() => requestAnimationFrame(frame));
}
