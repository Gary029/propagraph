// How a claim becomes a GDELT search; the same rule as search_words() / gdelt_query() in propagraph/live.py.
// Names and places first (capitalised words, in the order written), then the longest remaining words, up to three;
// stop words and generic words such as "photos" are dropped, because news text about a claim rarely contains them.
import { STOP_WORDS } from "./embed.js";

export const GENERIC_WORDS = new Set([
  "photo", "photos", "picture", "pictures", "image", "images", "video", "videos", "footage", "clip", "clips",
  "viral", "says", "said", "say", "claim", "claims", "claimed", "shows", "show", "showing", "shown", "new", "news",
  "report", "reports", "reported", "post", "posts", "posted", "people", "today", "really", "allegedly",
  "foto", "gambar", "beredar", "klaim", "berita", "menunjukkan", "unggahan", "viralnya",
]);

export function searchWords(claim) {
  const text = String(claim).replace(/[A-Za-z0-9]+:\S+/g, " ");
  const seen = new Set(), names = [], rest = [];
  for (const raw of text.match(/[A-Za-z0-9]+/g) || []) {
    const w = raw.toLowerCase();
    if (seen.has(w) || STOP_WORDS.has(w) || GENERIC_WORDS.has(w) || w.length < 3) continue;
    seen.add(w);
    (/[A-Z]/.test(raw[0]) ? names : rest).push(w);
  }
  rest.sort((a, b) => b.length - a.length || (a < b ? -1 : a > b ? 1 : 0));
  return [...names, ...rest].slice(0, 3);
}

export function gdeltQuery(claim, lang) {
  const words = searchWords(claim);
  if (!lang) return words.join(" ") || claim;   // global: plain words match GDELT's translations
  return (words.length ? [`repeat2:"${words[0]}"`, ...words.slice(1)].join(" ") : claim) + ` sourcelang:${lang}`;
}
