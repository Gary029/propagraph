# Propagraph design system

Propagraph borrows the *design language* of a print-style tech magazine (reference:
the WIRED analysis in [VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md/tree/main/design-md/wired)),
translated for an investigation tool. No brand assets, names, typefaces or logos are reused.

## 1. Visual theme

An evidence file, not a dashboard. Black ink on white paper, a tall serif for headlines,
a clean sans for data, hairline rules between items, square corners. Colour appears only
where it carries meaning: the type of source at each hop, and one red accent for the
origin of a narrative.

## 2. Colour roles

| Role | Token | Value | Use |
| --- | --- | --- | --- |
| Ink | `--ink` | `#0b0b0b` | Headlines, primary text, primary buttons |
| Ink soft | `--ink-soft` | `#2a2a2a` | Body copy |
| Muted | `--muted` | `#6b6b6b` | Metadata, captions, dates |
| Hairline | `--hairline` | `#e2e2e2` | Dividers, card borders |
| Paper | `--paper` | `#ffffff` | Page background |
| Paper soft | `--paper-soft` | `#f4f3ef` | Panels, code, hover |
| Origin red | `--origin` | `#c8102e` | The root source of a chain; nothing else |
| Anonymous | `--src-anonymous` | `#5b5b5b` | Source type badge |
| Fringe | `--src-fringe` | `#b45309` | Source type badge |
| Influencer | `--src-influencer` | `#7c3aed` | Source type badge |
| Mainstream | `--src-mainstream` | `#1d4ed8` | Source type badge |
| Fact-check | `--src-factcheck` | `#15803d` | Fact-check badge, "reached" state |

## 3. Typography

| Style | Family | Size / line | Weight |
| --- | --- | --- | --- |
| Display | "Instrument Serif", Georgia, serif | 56 / 56 | 400 |
| Heading | "Instrument Serif", Georgia, serif | 32 / 36 | 400 |
| Card title | "Inter", system-ui, sans-serif | 17 / 22 | 700 |
| Body | "Source Serif 4", Georgia, serif | 17 / 26 | 400 |
| Meta | "Inter", system-ui, sans-serif | 13 / 18, +0.4 tracking, uppercase for eyebrows | 600 |
| Mono | "JetBrains Mono", ui-monospace, monospace | 13 / 20 | 400 |

## 4. Components

- **Masthead**: wordmark in display serif, one-line tagline in meta, a 2px ink rule under it.
- **Tabs**: meta type, ink underline 2px on the active tab, no pills.
- **Buttons**: primary = ink fill, white text, 0 radius; outline = 1px ink border.
- **Hop card**: hairline top border, eyebrow (hop number + source-type badge), card title (source name),
  serif excerpt, technique chips. The origin card gets a 4px origin-red left rule.
- **Technique chip**: 1px hairline border, meta type; a newly added technique shows a leading "+" in ink.
- **Bar row** (debunk gaps): community name, a thin bar for exposed accounts, a green or red state label.
- **Query block**: paper-soft panel with the exact Cypher that produced the view, in mono.

## 5. Layout

Single column, max width 880px, 24px gutters. Spacing scale 4 / 8 / 12 / 16 / 24 / 32 / 48.
Sections are separated by hairlines, never by boxes with shadows.

## 6. Elevation

None. Depth comes from rules and whitespace. No shadows, no gradients.

## 7. Do and don't

- Do show the Cypher behind every view: the evidence is the query.
- Do keep colour for meaning only (source type, origin, reached or not).
- Don't round corners, add drop shadows or use more than one accent.
- Don't label a person or account as a propagandist; label sources by type only.

## 8. Responsive

Below 640px: display 40/42, cards full width, chips wrap, tabs scroll horizontally.

## 9. Agent prompt guide

"Editorial investigation page: white paper, black ink, tall serif headlines, sans metadata,
hairline dividers, square corners. Colour only for source type badges and one red origin marker.
Show the Cypher query under each result."
