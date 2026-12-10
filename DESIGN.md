# Propagraph design system: The Propagraph (newspaper edition)

The web view is a broadsheet newspaper. Each query result is written up as a story with a
headline, deck, byline and columns, because Propagraph's users (fact-checkers, journalists,
teachers) already read evidence in that form. It follows general broadsheet conventions; it
does not copy any real newspaper's nameplate, slogan or typefaces.

## 1. Visual theme

Newsprint paper, black ink, a blackletter nameplate, heavy serif headlines, a Franklin-style
sans for labels, double rules under the masthead. Colour appears only where it carries meaning.

## 2. Colour roles

| Role | Token | Value | Use |
| --- | --- | --- | --- |
| Paper | `--paper` | `#f5f0e6` | Page and 3D plate background |
| Paper deep | `--paper-deep` | `#ece4d3` | Code, bar tracks, hover |
| Ink | `--ink` | `#161513` | Headlines, rules, buttons, "never reached" communities |
| Ink soft | `--ink-soft` | `#2b2925` | Body copy |
| Grey | `--grey` | `#5f5a52` | Captions, datelines, metadata |
| Faint rule | `--faint` | `#cfc5b2` | Column rules, dotted table rules |
| Origin red | `--origin` | `#a4161a` | The origin of a claim, the laundering path, kickers |
| Anonymous | `--anonymous` | `#4a4a4a` | Source-type tag |
| Fringe | `--fringe` | `#9a5b13` | Source-type tag |
| Influencer | `--influencer` | `#6b3fa0` | Source-type tag |
| Mainstream | `--mainstream` | `#1f4e8c` | Source-type tag |
| Fact-check | `--factcheck` | `#2f6b3a` | Fact-check reached a community |

## 3. Typography

| Style | Family | Size / line | Weight |
| --- | --- | --- | --- |
| Nameplate | UnifrakturMaguntia | 88 / 1 | 400 |
| Headline | Bodoni Moda (opsz fixed at 28 so hairlines survive on screen) | 54 / 1.02 | 900 |
| Deck | Bodoni Moda italic (opsz 18) | 21 / 1.42 | 400 |
| Body | Libre Caslon Text | 16 / 1.6 | 400 |
| Labels, bylines, section bar | Libre Franklin, uppercase, 1.2–1.6 tracking | 11–13 | 700–800 |
| Cypher (Archive Room) | Courier Prime, a typewriter face | 13 / 1.6 | 400 |

## 4. Components

- **Masthead**: two ear boxes, centred nameplate, dateline strip (volume, today's date, motto), double rule.
- **Section bar**: uppercase labels separated by hairlines; the active one is underlined.
- **Story**: headline written from the query result, italic deck, byline strip that carries the desk and section (no kicker labels above headlines).
- **Route map**: the trace as a printed line diagram, origin in red.
- **Dispatch**: one hop of the chain in a three-column flow; origin gets a red top rule.
- **Pull quote**: heavy top rule, italic serif, the first technique added along the chain.
- **Stamp**: rubber-stamp verdict on Claim Check ("Known narrative" in red, "No match on file" in green).
- **Ledger row**: community, bar (shared the narrative vs shared the fact-check), verdict.
- **Classifieds**: the amplifier accounts as small ads in four columns.
- **3D plate**: framed figure with a key underneath and a caption that updates on click.
- **Cypher drawer**: every story ends with the query that produced it.

## 5. Layout

A single sheet, max width 1120px, on a darker desk background. Three text columns on desktop,
two below 900px, one below 640px.

## 6. Elevation

The sheet has one soft shadow to lift it off the desk. Nothing inside the sheet has a shadow;
boxes use a double border instead.

## 6b. Motion

Motion tokens and snippets from transitions.dev: section panels rise in (panel reveal), the active-section
rule slides (tabs sliding), the front-page story and the live desk set in with a stagger (texts reveal),
the route map draws itself, Cypher drawers open as accordions. No bounce easing, no gradient text; every
effect has a `prefers-reduced-motion` alternative.

## 7. Do and don't

- Do write headlines from the data ("in Nine Days"), never generic titles.
- Do show the Cypher under every story.
- Don't use colour for decoration.
- Don't put a kicker or eyebrow label above a headline; work the information into the byline.
- Keep prose under about 70 characters a line (`max-width: 58ch` in Libre Caslon).
- Don't name a person as a propagandist; tag sources by type only.

## 8. Responsive

Ears hide below 900px; nameplate shrinks to 44px on phones; the 3D plate drops to 420px tall.

## 9. Agent prompt guide

"Broadsheet newspaper page: newsprint background, blackletter nameplate, Bodoni Moda headlines (opsz 28),
Libre Caslon body, Libre Franklin uppercase labels, double rules, multi-column stories. Red only for
the origin of a claim. Each result is a story with a data-driven headline and the Cypher underneath."
