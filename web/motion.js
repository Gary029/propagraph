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
