// Output safety for the web view (tests/test_security.py checks these in Node).
// Links from outside feeds (GDELT, ClaimReview) may only be http(s): blocks javascript:/data: URLs.
export const safeUrl = (u) => { try { const x = new URL(String(u)); return x.protocol === "http:" || x.protocol === "https:" ? x.href : "#"; } catch { return "#"; } };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
