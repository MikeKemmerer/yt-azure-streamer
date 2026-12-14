---
name: ui-design
description: >-
  Apply UI design best practices when designing, reviewing, or redesigning
  interfaces, including responsive layouts, visual hierarchy, design tokens,
  accessibility, and project-specific guidance.
---

# UI Design Best Practices — Agent Instruction File

> **For: Michael Kemmerer — paste this file into a Claude or OpenAI coding agent when redesigning a UI.**
> **Source:** synthesized 2026-11-26 from Refactoring UI, Nielsen Norman Group, Material Design 3, Apple HIG, WCAG 2.2, and practitioner sources (2023–2026), plus nine Instagram reels saved by Michael (Omar Farook / Fable dashboard elevation; Charles Liu's niche CSS hacks, 20 practical design tips, 10 animation hacks, and 10 typography hacks; Ania Kubow's pure-CSS scroll-driven collapsing header, SVG liquid glass, premium four-layer button shadows, and gliding pill navigation), plus a catalogue of Ania Kubow's styling videos researched 2026-11-27 (28 Instagram reels, 27 YouTube Shorts, 7 long-form videos), plus Charles Liu's `charles-unslop` skill (§1A, adapted from Damir Sokolovsky's unslop, CC BY 4.0).
> **Principles:** 105.
> **Confidence note:** principles corroborated by two or more sources are stated plainly. Single-practitioner heuristics are marked **[heuristic]** — treat them as calibrated starting points, not settled fact. Where a source disagrees with another, the disagreement is noted. Verify WCAG/Material/Apple values against the official specs at audit time; the research confirmed them only via secondary summaries that quote the criteria verbatim.

---

## How to use this file

1. **Tell the agent which project you are building** (see the project key below). The agent must apply **only the principles tagged for that project type**, and ignore the rest.
2. **After making changes, the agent must list which principles it applied** (by name) and which it deliberately skipped, with one line of reasoning per skip.
3. **Never invent values.** Spacing, type, radius, colour, duration, and target-size values come from the token scales in §1. If a value is not in a scale, the agent must pick the nearest scale step — never an ad-hoc number (no 13px padding, no random hex).
4. **Do not "improve" the design by adding decoration.** Hierarchy comes from size, weight, and colour (§2). If the agent wants to add a shadow, gradient, or animation, it must be able to name the principle that justifies it.
5. **Accessibility is not optional.** Every screen must pass the §10 checklist. A design that fails 4.5:1 text contrast or 24×24px minimum targets is not done.
6. **If a screen looks AI-generated, run the unslop workflow (§1A) before applying individual principles.** The workflow decides what the screen is; the rest of the file decides how to build it.

### Project key — tag every change with one of these

| Tag | Project | What it is |
|---|---|---|
| **Work A** | Detection-engineering service dashboard | Ops/monitoring dashboard: service health, detection status, alerts, tables, charts, real-time data. Desktop-first, expert users, high information density. |
| **Work B** | Conference registration / check-in / day-of logistics / raffle tool | End-to-end: public registration forms, on-site check-in (staff scanners + attendee self-check-in), day-of logistics screens, raffle draw. Mobile-first, first-time users, queues, bad connectivity, high stress. |
| **Kiosk** | church-calendar, videokiosk2 | Multi-calendar kiosk display with image slideshow (Raspberry Pi); VLC kiosk wrapper. Unattended, viewed at distance, minimal or no interaction. |
| **Monitor** | church-monitoring, MinerManager, cameras | Lightweight monitoring dashboards: church AV infrastructure, Braiins OS Bitcoin miners, PTZ camera control + multi-camera dashboard. Ops-style, but smaller scale and often on low-end hardware (Pi). |
| **Music** | fitness-instructor-music | Fitness-class music player: offline prep, cues, playlists. Touch-first, used mid-class, must work offline and at a glance while moving. |
| **Stream** | yt-azure-streamer, LiveStreamScheduler | Azure VM for streaming videos to YouTube; YouTube live-stream monitoring with Facebook crossposting. Ops/monitoring + scheduling, mostly desktop, status-heavy. |
| **Site** | mikekemmerer.github.io | Personal site. Public-facing, content-led, brand impression matters. |

---

## Quick decision matrix

Read a row, find your project's column. ● = core principle for this project · ◐ = apply where relevant · ○ = usually skip.

| Principle | Work A | Work B | Kiosk | Monitor | Music | Stream | Site |
|---|---|---|---|---|---|---|---|
| Token scales — spacing/type/radius (§1.1–1.3) | ● | ● | ● | ● | ● | ● | ● |
| OKLCH palettes + `color-mix()` (§1.4) | ● | ● | ◐ | ● | ◐ | ● | ● |
| Concentric radius (§1.5) | ● | ● | ○ | ● | ● | ● | ● |
| Alpha borders (§1.6) | ● | ● | ○ | ● | ◐ | ● | ● |
| Niche typography hacks (§1.9) | ● | ● | ◐ | ● | ◐ | ● | ● |
| Unslop workflow — audit, direction, subtract, passes (§1A) | ● | ● | ● | ● | ● | ● | ● |
| The moment — one rich place per screen (§1A.12) | ◐ | ● | ◐ | ◐ | ● | ◐ | ● |
| Hierarchy: size → weight → colour (§2.1) | ● | ● | ● | ● | ● | ● | ● |
| One job, one screen; 5–7 KPIs, ≤12 tiles (§2.2, §3.1) | ● | ○ | ● | ● | ○ | ● | ○ |
| Lead with the answer, then evidence (§3.2) | ● | ○ | ● | ● | ○ | ● | ○ |
| Preattentive charts — bars/lines, no pie/3D (§3.3) | ● | ○ | ○ | ● | ○ | ● | ○ |
| Status = colour + icon + text; calibrate thresholds (§3.4) | ● | ◐ | ○ | ● | ◐ | ● | ○ |
| Dense tables: 48px default, tabular numerals (§3.5) | ● | ◐ | ○ | ● | ○ | ● | ○ |
| Real-time: freshness stamp, 5 states, no layout shift (§3.6) | ● | ◐ | ● | ● | ○ | ● | ○ |
| Frosted glass (§3.6) | ◐ | ○ | ○ | ○ | ○ | ◐ | ● |
| Liquid glass via SVG filters (§3.6b) | ◐ | ● | ○ | ○ | ○ | ○ | ● |
| Premium buttons — four-layer shadows (§2.7b) | ◐ | ● | ○ | ◐ | ● | ○ | ● |
| Mobile-first forms: 1 column, 16px, 48px (§4) | ○ | ● | ○ | ○ | ◐ | ○ | ● |
| Inline errors, next to the field, with a fix (§4.5) | ● | ● | ○ | ● | ◐ | ● | ● |
| Check-in: scan-first, name lookup fallback (§5.1) | ○ | ● | ○ | ○ | ○ | ○ | ○ |
| QR: encode data, not a link; ≥3 cm; Q/H (§5.2) | ○ | ● | ○ | ○ | ○ | ○ | ○ |
| Day-of logistics counts + undo (§5.3) | ○ | ● | ○ | ○ | ○ | ○ | ○ |
| Raffle fairness must be visible (§6) | ○ | ● | ○ | ○ | ○ | ○ | ○ |
| Distance legibility: 1 in per 20 ft (§7.1) | ○ | ◐ | ● | ○ | ○ | ○ | ○ |
| One message per screen; attract/idle reset (§7.2–7.3) | ○ | ◐ | ● | ◐ | ○ | ○ | ○ |
| Unattended auto-recovery; last-updated stamp (§7.4) | ○ | ○ | ● | ● | ○ | ● | ○ |
| Dark mode: depth by lightness, not shadow (§8) | ● | ◐ | ○ | ● | ● | ● | ● |
| Motion tokens; springs for gestures only (§9) | ● | ● | ◐ | ● | ● | ● | ● |
| Masked edges (§9.7) | ◐ | ○ | ○ | ◐ | ● | ◐ | ● |
| `dvh`/`svh`, never `100vh` (§9.8) | ● | ● | ○ | ● | ● | ● | ● |
| Scroll-driven collapsing header, pure CSS (§9.13) | ● | ● | ○ | ○ | ● | ○ | ● |
| Layered `text-shadow` for display type (§1.10) | ○ | ◐ | ● | ○ | ○ | ○ | ● |
| `object-fit: cover` for images (§1.11) | ◐ | ● | ● | ◐ | ○ | ◐ | ● |
| `aspect-ratio` reserves space, zero CLS (§1.12) | ● | ● | ● | ● | ◐ | ● | ● |
| Squircle corners — `corner-shape` / `superellipse()` (§1.13) | ◐ | ● | ○ | ◐ | ● | ○ | ● |
| CSS background patterns (§1.14) | ○ | ◐ | ● | ○ | ○ | ○ | ● |
| `<bdi>` for mixed-direction names (§1.15) | ● | ● | ○ | ● | ○ | ○ | ○ |
| `white-space: collapse` (§1.16) | ◐ | ● | ○ | ◐ | ○ | ○ | ● |
| Responsive card grids — `repeat(auto-fit, …)` (§2.11) | ● | ● | ○ | ● | ◐ | ● | ● |
| Masonry layout — CSS columns (§2.12) | ○ | ◐ | ○ | ○ | ○ | ○ | ● |
| Rotating glow border — `@property` + conic-gradient (§2.7c) | ◐ | ● | ○ | ○ | ○ | ○ | ● |
| Squishy buttons — `flex-grow` press (§2.7d) | ○ | ● | ○ | ○ | ● | ○ | ◐ |
| Premium card shine — hover glare (§2.7e) | ○ | ● | ○ | ○ | ○ | ○ | ● |
| Pulsating live dot (§3.8) | ● | ◐ | ○ | ● | ○ | ● | ○ |
| Modern slider — Material 2025 (§4.7) | ○ | ◐ | ○ | ○ | ● | ○ | ○ |
| Loading dots — staggered opacity (§9.14) | ● | ● | ○ | ● | ◐ | ● | ◐ |
| Scroll snap + scroll padding (§9.15) | ◐ | ● | ● | ◐ | ● | ◐ | ● |
| `:has()` — style from descendants/siblings (§9.16) | ● | ● | ○ | ● | ● | ● | ● |
| Scrolling marquee (§9.17) | ○ | ◐ | ● | ○ | ○ | ○ | ◐ |
| Gliding pill navigation — Anchor Positioning (§9.18) | ● | ● | ○ | ◐ | ◐ | ○ | ● |
| WCAG 2.2 AA (§10) | ● | ● | ● | ● | ● | ● | ● |

---

## 1. Foundations — tokens

### 1.1 Spacing scale — never ad-hoc

- **What:** every margin, padding, and gap comes from one scale: `4, 8, 12, 16, 24, 32, 48, 64, 96, 128px`.
- **Why:** ad-hoc values (13px here, 19px there) make layouts look accidental; a scale makes spacing feel intentional and keeps components consistent without thinking.
- **Implementation:**
  ```css
  :root{
    --space-1:4px; --space-2:8px; --space-3:12px; --space-4:16px;
    --space-6:24px; --space-8:32px; --space-12:48px; --space-16:64px;
    --space-24:96px; --space-32:128px;
  }
  ```
- **Applies to:** all projects.

### 1.2 Type scale — size, weight, line length

- **What:** type sizes from `12, 14, 16, 18, 20, 24, 30, 36, 48, 60, 72px`. Only two weights in UI: `400/500` for body, `600/700` for emphasis. Never use a weight below 400 in UI text.
- **Why:** a fixed scale stops "slightly bigger" drift; two weights keep hierarchy readable (see §2.1).
- **Implementation:**
  ```css
  :root{
    --text-xs:12px; --text-sm:14px; --text-base:16px; --text-lg:18px; --text-xl:20px;
    --text-2xl:24px; --text-3xl:30px; --text-4xl:36px; --text-5xl:48px;
  }
  body{ font-size:var(--text-base); line-height:1.5; }
  h1,h2,h3{ line-height:1.15; } /* tight headline line-height — see §2.5 */
  p{ max-width:45ch; max-width:75ch; } /* body copy 45–75 characters per line */
  ```
  Form fields: minimum `16px` font — below that, iOS Safari auto-zooms on focus (§4.1).
- **Applies to:** all projects. Kiosk: scale up from the distance rule in §7.1 instead of this scale for headline text.

### 1.3 Radius scale

- **What:** `0, 4, 8, 12/16px`, `999px` (full) for pills and avatars. Material 3: cards `12px`, dialogs/bottom sheets `28px`.
- **Why:** consistent corner radii read as one product; random radii read as assembled from parts.
- **Implementation:**
  ```css
  :root{ --radius-sm:4px; --radius-md:8px; --radius-lg:12px; --radius-xl:16px;
         --radius-dialog:28px; --radius-full:999px; }
  ```
- **Applies to:** all projects.

### 1.4 OKLCH colour — perceptually even palettes

- **What:** define colours in OKLCH, not HSL/hex. In OKLCH, lightness `L` is perceptual: two colours with the same `L` look equally light regardless of hue. Mixing in OKLCH keeps hue; mixing in sRGB drifts toward grey. Derive hover/tint/transparent variants with `color-mix()` — never hand-write a second hex for a hover state.
- **Why:** HSL lightness varies by hue, so HSL ramps look uneven (a "50% light" blue looks darker than a "50% light" yellow). OKLCH ramps look even, and one base colour generates the whole scale.
- **Implementation:**
  ```css
  :root{
    --primary: oklch(55% 0.15 250);
    --primary-hover: color-mix(in oklch, var(--primary), black 15%);
    --primary-subtle: color-mix(in oklch, var(--primary) 12%, transparent);
    --grey-50: oklch(98% 0 none); /* greys/white/black use hue "none" — a hue of 0 is red and pulls mixes toward red */
  }
  /* Gradients: always declare the colour space, or midpoints go grey */
  background: linear-gradient(in oklch, var(--a), var(--b));
  ```
  Greys: 8–10 shades. Each accent: 5–10 shades named `100–900`. Baseline: widely available in 2023+ browsers.
- **Applies to:** Work A, Work B, Monitor, Stream, Site (core). Kiosk, Music (where relevant — kiosk palettes are usually 2–3 colours + white, §7).

### 1.5 Concentric border radius — inner = outer − gap

- **What:** nested rounded corners only look parallel when the radii differ by exactly the distance between them: **inner radius = outer radius − (border + padding)**. Giving both the same radius pinches the corners at the 45° diagonal.
- **Why:** the most common "something looks slightly wrong" in card-in-card layouts; the fix is one formula.
- **Implementation:**
  ```css
  .card{ --radius:16px; --border:1px; --pad:12px;
         border:var(--border) solid var(--border-color);
         padding:var(--pad); border-radius:var(--radius); }
  .card > .inner{ border-radius:max(0px, calc(var(--radius) - var(--border) - var(--pad))); }
  /* 16px outer, 8px padding → 8px inner. Clamp with max(0px, …): unitless 0 is invalid in max(). */
  ```
  Uneven padding produces elliptical corners (`border-radius: <h> / <v>`). At small radii, concentric can read a touch tight — +1–2px by eye is acceptable.
- **Applies to:** Work A, Work B, Monitor, Music, Stream, Site. Kiosk: rarely nested cards, usually skip.

### 1.6 Alpha borders — borders that blend on any background

- **What:** use a *transparent* border instead of a solid hex, so one token works on light, dark, image, and tinted surfaces.
- **Why:** a solid `#dee2e6` border breaks on dark mode; an alpha border follows the surface.
- **Implementation:**
  ```css
  .card{ border:1px solid color-mix(in oklch, currentColor 12%, transparent); }
  /* Use low alpha (8–12%) for hairlines. */
  ```
  Caveat: where the border *is* the affordance (e.g. an input outline), WCAG 1.4.11 requires 3:1 against adjacent colours — check the result; decorative hairlines are exempt from the ratio, functional ones are not.
- **Applies to:** Work A, Work B, Monitor, Stream, Site (core). Music: where relevant.

### 1.7 Fluid type and space — `clamp()`, with a ceiling

- **What:** scale type/spacing fluidly with `clamp(min, rem + vw, max)`. Keep `max ≤ 2.5× min`, or text resized to 500% fails WCAG 1.4.4. Keep bounds in `rem`.
- **Why:** fluid type adapts to viewport without breakpoints; the ceiling keeps zoom/resize accessible.
- **Implementation:** `font-size: clamp(1rem, 0.9rem + 0.5vw, 1.25rem);`
- **Applies to:** Site, Work B, Work A. Kiosk: use the distance rule (§7.1) instead.

### 1.8 Text wrapping and logical properties

- **What:** `text-wrap: pretty` on body copy, `text-wrap: balance` on headings (Chrome 117+, Safari 26; ignored by Firefox — safe to include). Use logical properties (`padding-inline`, `margin-block-end`, `inset-inline-end`) so one stylesheet renders mirrored in RTL.
- **Why:** balanced headings avoid a single orphaned word on the last line; logical properties are free internationalisation.
- **Implementation:**
  ```css
  body{ text-wrap:pretty; }
  h1,h2,h3,h4{ text-wrap:balance; }
  .field{ margin-block-end:24px; padding-inline:16px; }
  ```
- **Applies to:** all projects.

### 1.9 Niche typography hacks (reel 8 — Charles Liu, "10 Niche Typography Hacks")

Ten small type fixes that are individually tiny and collectively the difference between text that looks set and text that looks typed. Most are one property; the value is knowing they exist.

**1. Reserve bold width — stop hover from shifting the layout**
- **What:** a nav item or tab that goes bold on hover gets wider and shoves its siblings sideways. Reserve the bold width in advance with a hidden bold copy, so hover changes weight only, not layout.
- **Why:** layout shift on hover reads as broken, and it makes the hit target move under the pointer.
- **Implementation:**
  ```css
  /* data-text holds the same label; the hidden bold copy reserves the width */
  .nav a{ display:inline-block; }
  .nav a::after{
    content: attr(data-text);
    display:block; height:0; overflow:hidden;
    font-weight:700; visibility:hidden;
  }
  .nav a:hover{ font-weight:700; }
  ```
  Simpler alternative: fake the bold with `text-shadow: 0 0 0.5px currentColor` — no width change at all, but it is not true bold, so use it only for small labels.
- **Applies to:** all projects (nav, tabs, table headers with hover-bold).

**2. `text-box-trim` — stop text sitting off-centre in buttons and chips**
- **What:** a label inside a button or chip can look 1–2px low because the line box includes descender space below the baseline even when the text has no descenders. `text-box-trim` trims the line box to the text itself.
- **Why:** vertically centred labels that are visibly low are the kind of thing nobody can name but everybody feels.
- **Implementation:**
  ```css
  .btn, .chip{
    text-box-trim: trim-start;
    text-box-edge: cap alphabetic; /* trim to cap height at the top, baseline at the bottom */
  }
  ```
  Support: Chrome 133+, Safari 18.4+; Firefox not yet (late 2026) — treat as progressive enhancement. Where unsupported, the existing padding applies and nothing breaks, so it is safe to include now.
- **Applies to:** all projects (buttons, chips, badges). Kiosk: skip — display type is set from the distance rule (§7.1), not from pixel-level trim.

**3. `underline-offset` — stop underlines being chopped by descenders**
- **What:** an underline drawn at the default distance cuts through descenders (g, y, p). Push it below them with `text-underline-offset`.
- **Why:** links are everywhere; a chopped underline reads as a rendering bug.
- **Implementation:**
  ```css
  a{ text-underline-offset: 0.18em; text-decoration-thickness: 1px; text-decoration-skip-ink: auto; }
  /* 0.15–0.2em scales with the font size; skip-ink (the default) already lifts the line around descenders — the offset finishes the job */
  ```
- **Applies to:** all projects.

**4. `line-height: 0` on superscripts — stop `<sup>` stretching the line**
- **What:** superscripts (footnotes, ®, exponents, ordinals like 1st) inflate the line box, so lines containing one sit further apart than their neighbours.
- **Why:** uneven line spacing in dense text looks like a bug, and in data-dense UIs it breaks row alignment.
- **Implementation:**
  ```css
  sup, sub{ line-height:0; font-size:0.75em; }
  sup{ vertical-align:super; }
  sub{ vertical-align:sub; }
  ```
- **Applies to:** Work A, Monitor, Stream (units, exponents, footnotes in data-dense UIs), Site, Work B (ordinals in dates, e.g. "December 1st").

**5. Fluid type with `clamp()` — no more jumping font sizes at breakpoints**
- **What:** replace stepped font sizes that jump at breakpoints with one fluid declaration. This is the reel's framing of the rule already stated in §1.7 — see that section for the full rule and the ceiling (`max ≤ 2.5× min`, bounds in `rem`).
- **Why:** same as §1.7 — fluid type adapts to the viewport without breakpoints, and the ceiling keeps zoom/resize accessible.
- **Implementation:** `font-size: clamp(1rem, 0.9rem + 0.5vw, 1.25rem);`
- **Applies to:** all projects (see §1.7). Kiosk: use the distance rule (§7.1) instead.

**6. Small caps acronyms — acronyms that don't shout**
- **What:** acronyms set in full capitals (NASA, MITRE, SIEM, EDR) are taller than the surrounding lowercase and draw the eye. Set them in small caps so they sit at the same height as the text around them.
- **Why:** acronym-dense domains — detection engineering most of all — look calmer and more professional when the acronyms stop shouting.
- **Implementation:**
  ```css
  .acronym{ font-variant-caps: all-small-caps; letter-spacing: 0.02em; }
  /* all-small-caps converts already-uppercase markup; font-variant: small-caps works when the markup is lowercase */
  ```
  Needs a font with real small caps or the browser synthesises them (a slightly lighter stroke is acceptable).
- **Applies to:** Work A (core — MITRE, SIEM, EDR, IOC), Monitor, Stream, Site. Work B: where relevant (organisation names).

**7. Curly quotes — straight quotes are a typewriter leftover**
- **What:** use typographic quotes (“ ” ‘ ’) instead of straight ASCII quotes (" ') in body copy, headings, and testimonials.
- **Why:** straight quotes in body copy are the fastest tell of unpolished text — they don't match the typeface.
- **Implementation:** type the characters directly (“ ” ‘ ’, or `&ldquo; &rdquo; &lsquo; &rsquo;` in HTML). Or let the browser do it with the `<q>` element, which renders curly quotes per the CSS `quotes` property:
  ```css
  q{ quotes: "“" "”" "‘" "’"; }
  ```
  Never use straight quotes in user-visible copy; keep them only in code and data.
- **Applies to:** Site, Work B (testimonials, quoted text), Work A (quoted detection names or log excerpts where relevant).

**8. Middle truncation — keep the file extension visible**
- **What:** end-truncation hides the most informative part of a file name (`quarterly-report-final…` — is it .pdf or .xlsx?). Truncate the middle instead, so the start and the extension both survive.
- **Why:** the extension is what tells the user what they are about to open.
- **Implementation:** CSS has no native middle truncation, so split the name into two spans in a flex row — the stem truncates, the extension never shrinks:
  ```html
  <span class="filename"><span class="stem">quarterly-report-final-v2</span><span class="ext">.pdf</span></span>
  ```
  ```css
  .filename{ display:flex; min-width:0; }
  .filename .stem{ overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
  .filename .ext{ flex-shrink:0; }
  ```
- **Applies to:** Work A, Monitor, Stream (log/file/artifact names), Work B (uploaded files, attendee lists), Site.

**9. Auto hyphenation — no more huge gaps in narrow columns**
- **What:** narrow columns (mobile forms, cards, kiosk panels) leave ragged gaps when long words can't break. `hyphens: auto` lets the browser split words at syllable boundaries.
- **Why:** justified or centred narrow text without hyphenation has rivers of whitespace; hyphenation keeps the edge even.
- **Implementation:**
  ```css
  p, .card{ hyphens:auto; overflow-wrap:break-word; }
  /* Requires a lang attribute to pick the right dictionary: <html lang="en"> — without it, browsers will not hyphenate */
  ```
- **Applies to:** Site, Work B (narrow mobile columns), Kiosk (long words at large sizes). Work A/Monitor: where relevant in prose — in dense tables prefer `overflow-wrap` alone, since hyphenated identifiers are harder to copy.

**10. `line-clamp` titles — cards the same height**
- **What:** cards in a grid with different title lengths end up different heights. Clamp titles to a fixed number of lines so every card aligns.
- **Why:** uniform card height is what makes a grid look intentional; ragged card bottoms read as unfinished.
- **Implementation:**
  ```css
  .card-title{
    display:-webkit-box;
    -webkit-line-clamp:2;
    -webkit-box-orient:vertical;
    overflow:hidden;
    line-clamp:2; /* standard property, Chrome 133+ */
  }
  ```
  Always set an explicit line count (2 for titles, 3 for descriptions). Never clamp body copy the user must read in full without a "read more".
- **Applies to:** Work A, Monitor, Stream (card grids), Work B (event/session cards), Site, Kiosk (calendar event titles).

### 1.10 Layered `text-shadow` for display type (Ania Kubow reel, "Make text STUNNING with text-shadow" — https://www.instagram.com/reel/DMNnv0wz6RF/)

- **What:** stack several `text-shadow`s on display type — a tight light shadow for the top edge, a soft dark shadow for depth — instead of one flat shadow or none. Pure CSS, no image work.
- **Why:** plain headings on busy or photographic backgrounds look flat; layered shadows give type a lit, dimensional feel and lift it off the background without a solid backing box.
- **Implementation:** pattern — `text-shadow: 0 1px 0 rgba(255,255,255,.45), 0 2px 0 rgba(0,0,0,.12), 0 8px 24px rgba(0,0,0,.35);` — keep the blur small on the near shadows (they define the edge) and large only on the far one (it gives depth). Adjust colours to the surface. A shadow that looks premium at 48px looks dirty at 20px, so use it on display type only, never body copy.
- **Applies to:** Kiosk (core — big headings over slides), Site, Work B (landing/hero headings). Work A/Monitor: skip — data-dense UIs don't need display-type effects.

### 1.11 Images that fill their frame — `object-fit: cover` (Ania Kubow reel, "`object-fit: cover`" — https://www.instagram.com/reel/DM79yLqzF5I/)

- **What:** `object-fit: cover` makes an image fill its frame while keeping its aspect ratio, cropping the overflow instead of stretching it; `object-position` picks which part stays visible.
- **Why:** stretched faces and squashed logos are the most visible image bug in a UI, and they appear exactly where images are user-supplied (speaker photos, sponsor logos, slideshow images) in unpredictable aspect ratios.
- **Implementation:**
  ```css
  img{ width:100%; height:100%; object-fit:cover; object-position:center; }
  /* Headshots: object-position:top. Logos: object-fit:contain instead — cropping a logo is worse than letterboxing it. */
  ```
  Always pair with a fixed frame (width + height, or `aspect-ratio`, §1.12) — without a box to fill, `object-fit` has nothing to do.
- **Applies to:** Kiosk (core — slideshow images), Work B (speaker/sponsor photos), Site, Monitor (camera thumbnails). Work A: where relevant (avatars, thumbnails).

### 1.12 Reserve the box — `aspect-ratio` kills layout shift (Ania Kubow reel, "1 line of CSS you never knew you needed" — https://www.instagram.com/reel/DZxfWbVM8a8/)

- **What:** put `aspect-ratio: 16 / 9;` (or the media's real ratio) on image/video containers so the browser reserves the box before the media loads.
- **Why:** without reserved dimensions the page jumps when images arrive — content shifts under the pointer and users tap the wrong thing. In the reel's split-screen demo, reserving the ratio gave zero cumulative layout shift (CLS).
- **Implementation:** `.media{ aspect-ratio:16 / 9; width:100%; }` — use the asset's true ratio (4/3, 1/1, 21/9), never a made-up one; combine with `object-fit: cover` (§1.11) so the media fills the reserved box. `width`/`height` attributes on `<img>` do the same job without CSS.
- **Applies to:** all projects. Kiosk/Work B (core — images arriving over slow networks shift the most).

### 1.13 Squircle corners — `corner-shape` / `superellipse()` **[title-inferred]** (Ania Kubow Shorts, "How Squircle Works in CSS" and "How To Use `superellipse()` in CSS" — https://www.youtube.com/@aniakubow/search?query=CSS)

- **What:** squircle corners — between a round corner and a bevel — via `corner-shape: squircle` on a `border-radius`, or the underlying `superellipse()` function: `superellipse(2)` = squircle, `1` = round, `0` = bevel, `-1` = scoop.
- **Why:** squircles read as softer and more premium than plain rounded corners (Apple's app icons are squircles); they are the difference between a card that looks system-default and one that looks designed.
- **Implementation:**
  ```css
  .card{ border-radius:24px; corner-shape:squircle; }
  ```
  **[title-inferred]:** the Shorts' exact code was not verified — treat `corner-shape`/`superellipse()` as emerging CSS. Check support at build time; where unsupported the element falls back to the plain `border-radius`, so include it as progressive enhancement, never as the only corner treatment.
- **Applies to:** Work B, Music, Site (core — cards, buttons, avatars). Work A/Monitor: where relevant on hero surfaces; keep data tables square.

### 1.14 CSS background patterns **[title-inferred]** (Ania Kubow Short, "Create background patterns using CSS" — https://www.youtube.com/@aniakubow/search?query=CSS)

- **What:** repeating geometric backgrounds built from CSS alone — repeating-linear-gradient stripes, radial-gradient dot grids — no image assets.
- **Why:** a subtle pattern gives an empty surface (kiosk slide, landing hero, empty state) texture without an image download; on Pi/kiosk hardware it costs nothing to render and never fails to load.
- **Implementation:**
  ```css
  /* [title-inferred] pattern — mechanism only; tune the values to the surface */
  .dots{ background-image:radial-gradient(circle, oklch(0 0 0 / 0.08) 1px, transparent 1px); background-size:24px 24px; }
  ```
  Keep contrast low (alpha ≤0.08) so the pattern never competes with text; scale the pattern with the surface (24px grid on desktop, larger on kiosk).
- **Applies to:** Kiosk (core — slide backgrounds), Site, Work B (hero/empty states). Work A/Monitor: skip — patterned backgrounds behind data hurt readability.

### 1.15 Mixed-language names — `<bdi>` (Ania Kubow reel, "Fix mixed-language text with ONE HTML tag" — https://www.instagram.com/reel/DF5buvPTZVW/)

- **What:** wrap embedded opposite-direction text (e.g. an Arabic name inside an English sentence) in the `<bdi>` (Bidirectional Isolation) element so it doesn't inherit the surrounding directionality.
- **Why:** without isolation, an Arabic name inside English text pulls punctuation and alignment the wrong way; the bug shows up exactly in dynamically generated content (attendee lists, user names) where you can't hand-fix each string.
- **Implementation:** `<p>Welcome, <bdi>ليلى حسن</bdi> — your check-in is confirmed.</p>` — use `<bdi>` around any user-supplied name or string that may be in another script; it is an HTML element, not CSS, so it works in every browser.
- **Applies to:** Work B (core — attendee names at check-in), Work A (user/operator names), Site. Kiosk/Monitor: where names are displayed.

### 1.16 `white-space: collapse` — spacing control without `<pre>` (Ania Kubow reel, "`white-space: collapse`" — https://www.instagram.com/reel/DNqarP6s6SU/)

- **What:** `white-space: collapse preserve-spaces` gives full control of spacing and eliminates awkward word breaks, replacing the old `<pre>` tag for preserving intentional spacing.
- **Why:** `<pre>` brings its own monospace font and line breaking; `collapse` lets you keep spacing control inside normal styled text.
- **Implementation:** `.text{ white-space:collapse preserve-spaces; }` — new CSS; verify support at build time. Where unsupported, normal whitespace collapsing applies and nothing breaks, so it is safe to include.
- **Applies to:** Work B (addresses, formatted text in confirmations), Site. Work A/Monitor: where preformatted text appears (log excerpts, addresses).

---

## 1A. The unslop workflow — de-AI-ing a screen (Charles Liu's `charles-unslop` skill)

> **Source:** Charles Liu's `charles-unslop` skill — https://github.com/LemonFace0309/charles-skills/tree/main/skills/design/charles-unslop — adapted from Damir Sokolovsky's unslop (CC BY 4.0). Install with `npx skills add LemonFace0309/charles-skills --skill charles-unslop` (add `-g` for every project, or copy the folder into `~/.claude/skills/` for Claude Code or `~/.agents/skills/` for Codex). **Pairs with `charles-polish`**, a separate skill for finishing a screen that already looks designed — unslop first, polish second.

Run this workflow whenever a screen looks AI-generated, before applying individual principles from the rest of this file. The workflow decides what the screen *is*; the rest of the file decides how to build it.

### 1A.1 The core idea — fifty median choices are the watermark

- **What:** a model picks the most common option for every decision at once, and fifty median choices compound into a watermark — the screen reads as generated even when no single element is wrong.
- **Why fixing one element does nothing:** the tells are distributed. A glow removed here leaves a pill badge there; the screen still reads as a template. Walk the whole screen, in order, or don't start.
- **Removing the tells is half the job:** a clean screen that could belong to any product is the *next* template. The other half is giving it a character only this product could have (§1A.3, §1A.12).
- **Slop spreads richness over the chrome; craft keeps the chrome quiet and spends it on one moment.** Gradients, glows, and decoration on every surface is the tell; one rich place is the design.
- **Applies to:** all projects.

### 1A.2 The workflow — render, audit, direct, subtract, pass, re-audit

1. **Render it.** Screenshot the screen at its real size and judge *that*, not the code. If the screen will be seen small (a card, a phone, a kiosk at distance), judge it at that size too.
2. **Audit.** List every AI tell — glows, emoji icons, pill badges, generic headlines, gradient text, three equal cards, anything else from §1A.5–§1A.13 — one line each, with where it lives on the screen.
3. **Choose scope from the audit.** The audit decides how much of the screen gets reworked; don't scope by gut feel.
4. **Write the direction (§1A.3) and show audit + direction, then wait for an answer** — unless told to just do it.
5. **Subtract first (§1A.4).** Before adding or restyling anything.
6. **Run the passes in order (§1A.5–§1A.13), finishing each pass across the whole screen** before starting the next. A pass done on one card and not the others is a new tell.
7. **Final audit (§1A.14).** Anything that fails goes back to its pass.
- **Keep the product:** features, real content, and section order stay. Never invent capabilities or claims. Placeholder content in a demo may be replaced with specifics — specifics are the point.
- **Applies to:** all projects.

### 1A.3 Direction — five lines, then one concept sentence

Derive the direction from what the product *does*, never from what's trending.

- **Product** — one sentence: what it does and for whom.
- **Character** — 2–3 concrete words. Clean, modern, sleek, minimal, and premium are banned: they describe every template.
- **World** — the place or material the product belongs to. This sets the neutral tint and the accent (§1A.6).
- **Moment** — the one or two places the screen gets its richness (§1A.12).
- **Signature** — one small detail only this product would have, used consistently. The one signature is exempt from subtraction (§1A.4).
- **Concept** — one sentence every later choice can be checked against, e.g. "Every invoice reads like a letter from one person to another."
- **Two checks on the concept:** (1) does it survive the next state — empty, in use, done? (2) Did you write it to justify something you already wanted? It must rule out at least one thing you'd otherwise do, or it's decoration.
- **If the screen names no product, ask.** If you can't ask, assume one specific plausible product and mark it `Product (assumed):`.
- **Keep a real brand mark or color.** A violet-to-blue gradient, sparkle tile, or glossy orb doesn't count as brand unless the user says so.
- **Applies to:** all projects — write the direction before touching the screen.

### 1A.4 Subtract first — "what breaks if this is gone?"

- **What:** walk every icon, line, badge, caption, container, and word and ask "what breaks if this is gone?" "Nothing" means delete. "It adds interest" or "it fills space" don't count.
- **Walk twice.** The second pass catches what the first pass protected out of habit. The one signature from the direction (§1A.3) is exempt.
- **Cuts generated screens need most:**
  - **Dividers** — delete every divider spacing can replace (§1A.5).
  - **Subtitles under titles** — delete unless they say something the title can't.
  - **Nesting** — a container inside a container inside a card is a tell; run maps, images, and charts to the edges of their parent.
  - **Two mechanisms for one job** — keep the better one, delete the other.
  - **Bolted-on controls** — a button floating beside a field belongs inside the field.
  - **Chrome the moment doesn't need** — if the richness lives elsewhere, the chrome stays quiet (§1A.12).
- **Applies to:** all projects. Subtraction is the highest-value pass on any generated screen.

### 1A.5 Pass 1 — Spacing

- **Rules:** 4px grid (§1.1). Same thing, same size — every card, row, and icon in a group shares its dimensions. Gaps inside a group are smaller than gaps between groups. Icons in one column align; numbers right-align (§3.4).
- **Applies to:** all projects.

### 1A.6 Pass 2 — Color

- **Rules:** one neutral ramp tinted toward the world (§1A.3), three text roles; one accent covering a few percent of the screen. An unchosen purple is the loudest tell. Working screens keep neutral surfaces and color lives in the content. Delete gradient text, colored glows/shadows, neon borders, and blobs. Status colors are hues from this palette, never a framework's stock green/red (§3.3, §8.4). Text keeps 4.5:1 (§10).
- **Applies to:** all projects. See also §1.4 (OKLCH palettes).

### 1A.7 Pass 3 — Icons

- **Rules:** emoji become line icons from one set, one size and one stroke. Third-party logos keep their real colors. An icon's end state must read on its own at 20–24px — if it needs its label to be understood, redraw it.
- **Applies to:** all projects.

### 1A.8 Pass 4 — Copy

- **Rules:** could a competitor paste this headline unchanged? If yes, rewrite with the product's nouns. No exclamation marks, greeting headlines ("Welcome to…"), hype words, or trailing periods on labels and buttons. A change says what it compares to — "+12% vs last month", never "+12%" alone. Cut anything that repeats a number or word nearby. Mock content is specific, never Maya / Sarah / Alex / Acme / John Doe. Fake proof gets deleted.
- **Applies to:** all projects.

### 1A.9 Pass 5 — Type

- **Rules:** choose type for the character (§1A.3), not from a "best fonts" list. One interface family plus at most one partner. Weights 400–500, 600 for rare emphasis. Hierarchy from size and color, never 800–900 except one display line. Sentence case (§2.5). Tabular-nums and one number format everywhere (§1.2).
- **Applies to:** all projects.

### 1A.10 Pass 6 — Layout

- **Rules:** stacked-and-centered, three equal cards, bento grids, and a picture panel beside a form column are all defaults — if the screen matches one, it was the model's first choice. Size by content and let content break symmetry. Check the largest viewport for dead bands. One primary action and at most one secondary. The smallest viewing size is a layout — design it, don't let it be the desktop layout squeezed.
- **Applies to:** all projects.

### 1A.11 Pass 7 — Details

- **Rules:** inner radius = outer radius − padding, never below 4 (§1.5). Control shape comes from the character (§1A.3). One depth cue per surface. No dotted lines unless the object is really perforated. Stat cards are numbers — no sparklines or icons to fill them. One main chart, one accent per chart (§3.2).
- **Applies to:** all projects.

### 1A.12 Pass 8 — The moment

- **Rules:** don't take the first option that renders. Sketch one idea from each of behaviour, real content, proportion, type, and surface/object — then keep the one that passes both tests: "is it an idea?" and "is the rest of the frame good on its own?" Build its next state too (empty, in use, done — §1A.3). Materials must earn themselves: frosted glass needs something meaningful behind it (§3.6, §3.6b); gradients need a reason, a palette, and a quiet UI. Texture: at most one layer, to fix a named problem. Honor the object — if you borrow a real thing, it must behave like one.
- **Applies to:** Work B (registration and raffle moments), Site, Music — core. Work A / Monitor / Stream: the moment is usually one chart or one status treatment, kept quiet. Kiosk: the moment is the content itself, not chrome.

### 1A.13 Pass 9 — Motion

- **Rules:** delete motion by default — looping pulses on things that aren't live, shimmer on headings, breathing glows, parallax, `transition-all`, `hover:scale` on cards, every section fading in on scroll. Keep motion that explains something: a state change, a direction, a cause and effect (§9.1, §9.2).
- **Applies to:** all projects.

### 1A.14 Final audit — five checks before calling it done

- **(a) Swap in another product's name.** If the screen still fits, push copy, visual, and signature harder.
- **(b) What here would make a designer suspect a model built this?** Fix it and ask once more.
- **(c) Name the one choice a competitor couldn't paste.** If you can't name one, the screen isn't done.
- **(d) Delete one more thing.** If something breaks, put it back and stop.
- **(e) Compare with the audit list and report:** the direction, what changed per pass, and any prompt written.
- **Applies to:** all projects — run it on every screen the workflow touches.

---

## 2. Layout & hierarchy

### 2.1 Hierarchy = size + weight + colour, in that order — colour last

- **What:** establish visual hierarchy with font size first, then weight, then colour. Colour is the weakest hierarchy signal and must come last.
- **Why:** size and weight are perceived preattentively and survive grayscale, low contrast, and colour-vision deficiency. Colour alone does not convey order or magnitude.
- **Implementation:** design the layout in grayscale first and check it still reads — if the hierarchy collapses without colour, the hierarchy is wrong. **[Heuristic / contested]:** one Refactoring UI summary dissents ("don't design in grayscale") — treat grayscale-first as a *check*, not dogma.
- **Applies to:** all projects.

### 2.2 One job, one audience, one screen — and the 5–7 / 12-tile caps

- **What:** a dashboard is a single-page, at-a-glance view on which users act quickly — not an exploration tool. Write the job in one sentence before designing ("Is the fleet healthy? Is anything demanding attention now?"). Give different audiences different screens, refresh rates, and detail levels. **Cap: 5–7 primary metrics** on an overview; everything else behind a tab or drill-down (progressive disclosure). **≤12 glanceable tiles total.**
- **Why:** operational dashboards serve time-sensitive decisions; more than 12 discrete elements forces a sweep instead of a glance.
- **Implementation:** KPI cards top-left, large → trend charts below → detail tables last or on a separate screen. Group related items (Gestalt proximity/similarity).
- **Confidence:** the 5–7 cap is corroborated (Hatypo + NN/g); the 12-tile / 6-second figure is **[heuristic]** from a single practitioner source (Armalo, 2026) — "six seconds permits roughly twelve discrete visual elements". Reconcile as: 5–7 KPIs at the top, ≤12 glanceable tiles total.
- **Applies to:** Work A, Monitor, Stream, Kiosk (core). Work B: the day-of logistics screen (§5.3) follows the same cap for its counts; registration forms do not.

### 2.3 Group related items; separate unrelated ones

- **What:** use proximity and similarity (Gestalt) to group: related controls/metrics sit close together with shared styling; unrelated groups get clear whitespace separation. Do not use borders or background boxes as the primary grouping device — whitespace is cheaper and cleaner.
- **Why:** grouping is perceived instantly; boxes and dividers add visual noise.
- **Implementation:** group gap `8–16px` within a group, `24–48px` between groups.
- **Applies to:** all projects. Especially: Work A left-nav grouping (reel 1), Work B form field grouping (§4).

### 2.4 Elevate an AI-generated or generic UI — the Fable pass (reel 1)

- **What:** when a UI starts as generic/AI-generated output, run a deliberate elevation pass: (1) critique hierarchy — is the most important thing the biggest and first? (2) regroup elements that belong together; (3) add meaningful hover states; (4) apply frosted glass (§3.7) where a surface floats over live content; (5) clean up navigation by grouping related menu items; (6) move search into a Command-K palette.
- **Why:** generic output is usually structurally sound but flat — hierarchy, grouping, and one or two considered interactions are what make it feel like a product. (Audience reaction to the reel noted the final design still looked generic and credited human direction over the tool — the *direction* is the value, not the tool.)
- **Implementation:** a Command-K palette is a modal opened with `Ctrl/Cmd+K`, with fuzzy search over actions/pages, keyboard navigation, and `Esc` to close. Hover states must change something meaningful — e.g. a "Send invoices" button that on hover becomes "Collect $6,420" with a looping plane icon (reel 1 example) — not just a colour shift.
- **Applies to:** Work A (core — dashboards are the reel's subject), Monitor, Stream, Site. Work B: Command-K for staff logistics screens; not for attendee-facing flows.

### 2.5 Practical typography polish (reel 3 — 20 tips, typography subset)

- **What:** left-align long text (never centre it); keep body text at regular weight so bold actually stands out; tight headline line-height (`1.1–1.2`); use sentence case for labels, not Title Case; align text on the baseline, not the vertical centre; when stacking text, set the gap equal to the small text's height; give more space above a heading than below it.
- **Why:** each is a small legibility win; together they are the difference between "fine" and "polished". Centred long text forces the eye to re-find the line start on every line.
- **Implementation:**
  ```css
  h1,h2,h3{ line-height:1.15; margin-block-start:32px; margin-block-end:8px; } /* more space above than below */
  .label{ text-transform:none; } /* sentence case — do not Title Case labels */
  .stack{ display:grid; gap:var(--text-sm); } /* gap = small text height */
  ```
- **Applies to:** all projects.

### 2.6 Practical colour polish (reel 3 — colour subset)

- **What:** tint greys slightly blue (pure neutral grey looks dead next to colour); keep one hue per colour across all its shades (don't let a "blue" drift purple in its dark shades); tint text on coloured backgrounds instead of using pure black (black on colour looks harsh); mute colours in dark mode (saturated colours vibrate on dark backgrounds).
- **Why:** these are the cheapest ways to make a palette feel designed rather than default.
- **Implementation:** define greys as `oklch(L 0.01 <blue-hue>)` rather than `oklch(L 0 none)`; derive every shade of an accent from one OKLCH hue via `color-mix()` (§1.4); in dark mode reduce chroma ~30–50% versus light mode.
- **Applies to:** Work A, Work B, Monitor, Stream, Site (core). Kiosk: palette is 2–3 colours + white, so the "one hue" rule matters most.

### 2.7 Buttons that say what they do (reel 3)

- **What:** button text states the action and its consequence: "Pay $48.00" not "Submit"; "Check in 3 guests" not "Continue". Button text should fill about half the button's width — a button much wider than its text looks empty; a button cramped around its text looks cheap.
- **Why:** at the moment of the tap, the user should not have to remember what the button does. Descriptive labels also reduce support questions and mistaken taps.
- **Implementation:** primary action full-width on mobile (§4.1); on desktop, size buttons to content with `padding: 12px 24px` and check the text occupies roughly 40–60% of the width.
- **Applies to:** Work B (core — registration and check-in), Music, Site. Work A/Monitor: apply to destructive/irreversible actions ("Restart miner", "Silence alerts for 2h").

### 2.7b Premium buttons — four-layer inset shadows (reel 7 — Ania Kubow, for Work B)

- **What:** a single `box-shadow` makes buttons look flat and cheap. A premium, funded-startup button uses four layered shadows: (1) a light highlight on the top edge where light hits, (2) a darker inset shade on the bottom edge facing away from light, (3) a tight dark contact shadow where the button meets the page, and (4) a soft outer glow in the button's own colour, simulating light bouncing off it. Add a gentle top-to-bottom gradient, and flip the shadows on press so the button reads as physically pressed in.
- **Why:** buttons are the most-tapped element in Work B (register, check in, draw a raffle winner). Cheap-looking buttons make the whole tool feel untrustworthy at the exact moment a stranger is handing over their details.
- **Implementation:**
  ```css
  .btn-primary{
    background: linear-gradient(to bottom, #3b82f6, #2563eb);
    box-shadow:
      inset 0 1px 0 rgba(255,255,255,.35),   /* 1 top-edge light */
      inset 0 -2px 0 rgba(0,0,0,.18),        /* 2 bottom-edge shade */
      0 1px 2px rgba(0,0,0,.30),             /* 3 contact shadow */
      0 4px 16px rgba(59,130,246,.35);       /* 4 glow in the button's colour */
  }
  .btn-primary:active{
    box-shadow:
      inset 0 2px 4px rgba(0,0,0,.25),       /* shadows flip on press */
      inset 0 -1px 0 rgba(255,255,255,.15),
      0 1px 2px rgba(0,0,0,.20);
    transform: translateY(1px);
  }
  ```
  Keep the glow subtle (`0.25–0.35` alpha) and in the button's own hue — a white or grey glow reads as dirt. On dark mode, drop the outer glow's alpha to `0.2` (§8). Combine with the press scale from §9.4 (`scale(0.97)`) only if the flip alone feels dead — one press cue, not two.
- **Applies to:** Work B (core — primary CTAs on registration, check-in, raffle screens), Site, Music. Work A/Monitor: apply to the one primary action per screen only, not every button.

### 2.7c Rotating glow border — `@property` + `conic-gradient` (Ania Kubow reel, "Premium rotating glow border" — https://www.instagram.com/reel/DbdmuhjMeK6/)

- **What:** an animated gradient border that rotates around a card. Browsers can't animate a gradient directly, so register a custom angle property and animate that: `@property --a { syntax: "<angle>"; initial-value: 0deg; }`, animate `--a` 0deg → 360deg in `@keyframes spin`, and use it as the angle in a `conic-gradient` behind the card.
- **Why:** a slowly rotating glow makes a hero card or primary CTA feel alive without motion that distracts from content; it is the premium-card signature for featured content.
- **Implementation:**
  ```css
  @property --a{ syntax:"<angle>"; initial-value:0deg; inherits:false; }
  .glow-card{ background:conic-gradient(from var(--a), #22d3ee, #8b5cf6, #d946ef, #22d3ee); animation:spin 6s linear infinite; }
  @keyframes spin{ to{ --a:360deg; } }
  /* Put the card's real content on an inner element with the surface colour, inset by the border width */
  ```
  Variants from the reel: Aurora (cyan-violet-purple), Comet (single chasing beam), Luxe (gold, counter-spin). Keep the rotation slow (≥4s per revolution) and respect reduced motion (§9.1) — freeze the angle at 0deg under `prefers-reduced-motion`. Expensive on low-end hardware: use it on one hero surface per screen, never on every card.
- **Applies to:** Work B (core — featured event/raffle cards), Site (hero). Work A/Monitor/Kiosk: skip.

### 2.7d Squishy buttons — `flex-grow` press (Ania Kubow reel, "Google's 'squishy buttons' in one line of CSS" — https://www.instagram.com/reel/Dey3HmARHja/)

- **What:** buttons in a `display: flex` container with `flex: 1` each; on `:active`, the pressed button's `flex-grow: 1.5` so it stretches wider while its siblings shrink automatically, and `border-radius` drops from 28px to 12px; a `transition` on `flex-grow` makes it squish in real time.
- **Why:** the press state is the moment a user knows their tap registered; a button that visibly squishes gives instant, tactile feedback with no JavaScript.
- **Implementation:**
  ```css
  .btn-row{ display:flex; gap:8px; }
  .btn-row .btn{ flex:1; border-radius:28px; transition:flex-grow 200ms ease, border-radius 200ms ease; }
  .btn-row .btn:active{ flex-grow:1.5; border-radius:12px; }
  ```
  Keep the transition short (≤200ms) so the squish reads as feedback, not lag. Don't use it on destructive actions — the stretch reads as playful where the action is serious.
- **Applies to:** Work B (core — check-in action rows), Music (player controls). Site: where relevant. Work A/Monitor: skip — playful press states don't suit ops tools.

### 2.7e Premium card shine — hover glare (Ania Kubow reel, "Premium card shine" — https://www.instagram.com/reel/DeR2Q1PMI1D/)

- **What:** the glare on metal cards is a reflection, not a glow: one `linear-gradient` stripe (transparent 40%, semi-transparent white 50%, transparent 60%, angled 115deg) on a `::after` pseudo-element, starting at -100% translate and animating to +100% on `:hover`, with `overflow: hidden` on the card.
- **Why:** a moving glare makes a card feel like a physical object and draws the eye to the hovered card without changing its layout.
- **Implementation:**
  ```css
  .card{ overflow:hidden; position:relative; }
  .card::after{
    content:""; position:absolute; inset:0;
    background:linear-gradient(115deg, transparent 40%, rgba(255,255,255,.35) 50%, transparent 60%);
    transform:translateX(-100%); transition:transform 600ms ease;
  }
  .card:hover::after{ transform:translateX(100%); }
  ```
  Narrow + fast = glossy, wide + slow = satin. Keep the white alpha ≤0.35 so it never washes out the card's content; disable under reduced motion (§9.1).
- **Applies to:** Work B (event/session cards), Site (feature cards). Work A/Monitor/Kiosk: skip.

### 2.8 Keep destructive actions far from primary actions (reel 3)

- **What:** place Delete/Destructive controls physically distant from Save/Confirm — different corner, different group, never adjacent. Same for "Cancel" vs "Confirm" on irreversible flows.
- **Why:** under pressure (a queue at the door, an incident at 2am), adjacent destructive/confirm buttons get mis-tapped.
- **Implementation:** destructive action in a separate group at least `24px` away, styled as a text button or outlined button (not filled red next to a filled primary).
- **Applies to:** Work B (core — check-in undo vs confirm), Work A, Monitor, Music.

### 2.9 Empty states need a call to action (reel 3)

- **What:** an empty list/table/screen must say what it *will* show, why it is empty, and what to do next — with a button. Never a bare empty grid.
- **Why:** an empty grid with no explanation reads as a bug.
- **Implementation:** empty state = icon + one-line explanation + one primary CTA (e.g. "No detections yet — detections appear here when the service runs. [Run a scan]").
- **Applies to:** Work A, Monitor, Stream (core — empty/error states are §3.6), Work B, Site.

### 2.10 Landing-page CTAs bigger than feels normal (reel 3)

- **What:** on a landing/marketing page, make the primary CTA noticeably larger than your instinct says — larger type, more padding, more surrounding whitespace.
- **Why:** the CTA is the whole point of the page; undersizing it is the most common landing-page mistake.
- **Implementation:** landing CTA: `font-size:18–20px`, `min-height:56–64px`, `padding:16px 32px`, surrounded by ≥48px of whitespace.
- **Applies to:** Site (core), Work B (registration landing page).

### 2.11 Responsive card grids — `repeat(auto-fit, minmax())` (Ania Kubow reels, "2 lines of CSS to master CSS Grid" — https://www.instagram.com/reel/DEzwdC4zLfo/ — and "Two-line CSS grid for responsive cards" — https://www.instagram.com/reel/DMsM64jzL2f/ — same lesson, posted twice)

- **What:** two lines make a responsive card grid: `display: grid;` + `grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));`, with `gap: 20px;` and `justify-content: center;` — columns auto-repeat to fit the parent width, no media queries.
- **Why:** it replaces ~15 lines of Flexbox wrapping code and adapts to any viewport for free; the grid is the default layout for card collections in every project here.
- **Implementation:**
  ```css
  .grid{ display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:20px; justify-content:center; }
  ```
  Set the minimum to the card's true minimum width (300px in the reel's 300×400px dashboard cards); `minmax()` lets cards stretch to fill the last row instead of leaving a gap. For dense dashboards drop the minimum to 240px and the gap to 16px.
- **Applies to:** Work A, Monitor, Stream (core — dashboard card grids), Work B (session/event cards), Site.

### 2.12 Masonry / Pinterest layout — CSS columns **[title-inferred]** (Ania Kubow Short, "How to get a Pinterest Layout in 1 line of CSS" — https://www.youtube.com/@aniakubow/search?query=CSS)

- **What:** a Pinterest-style masonry layout — items of different heights packed into columns — in one line with CSS columns; `grid-template-rows: masonry` is the newer, still-experimental alternative.
- **Why:** photo walls, galleries and mixed-height card feeds look broken in a strict grid (equal rows force whitespace); masonry lets each item keep its natural height.
- **Implementation:**
  ```css
  /* [title-inferred] — the Short's exact code was not verified */
  .masonry{ columns:3 280px; column-gap:20px; }
  .masonry > *{ break-inside:avoid; margin-bottom:20px; }
  ```
  Column count adapts via the `280px` minimum width; `break-inside: avoid` stops an item splitting across columns. Column order runs top-to-bottom within a column, not left-to-right across rows — don't use it where reading order matters (forms, ranked lists).
- **Applies to:** Site (core — photo/gallery pages), Work B (photo wall). Work A/Monitor/Kiosk: skip — reading order matters in data UIs.

---

## 3. Dashboards & data display

### 3.1 KPI card pattern — lead with the answer, then the evidence

- **What:** put the conclusion where the eye lands first: "Churn is 4.2%, above your 3% target" in large type, trend chart underneath. Every number needs at least one comparison — previous period, target, or benchmark. A number with no context is not actionable.
- **Why:** operators decide from the answer, then verify with the evidence; the reverse order wastes the glance.
- **Implementation:**
  ```
  KPI card: label (12px, uppercase, muted) / value (30–36px, 700, tabular numerals)
            / comparison (14px: ▲ vs last period + target) / sparkline
  ```
  Round to **1–2 decimal places** (6 decimals = noise). Use `font-variant-numeric: tabular-nums` so updating numbers don't jitter layout.
- **Applies to:** Work A, Monitor, Stream (core). Kiosk: the "now/next" agenda block follows the same pattern (§7.2).

### 3.2 Charts — encode with length and position, never angle or area

- **What:** people perceive length and 2D position preattentively, quickly and *accurately*; area and angle are perceived as "different" but not "how much bigger". Colour pops out but conveys no order or magnitude.
- **Why:** choosing the wrong encoding makes the chart lie about the data.
- **Implementation:**

  | Question | Use | Avoid |
  |---|---|---|
  | Change over time | Line chart (position) | 3D area |
  | Rank / compare categories | Sorted horizontal bar (length) | Pie / donut (angle+area) |
  | Value vs target | Number + bullet bar / delta | Radial gauge (space-hungry, angle) |
  | Two measures related | Scatter plot | Dual-axis line |
  | Exact values | Table | Chart with unreadable labels |
  | Distribution | Histogram | Treemap for actionable dashboards |

  No 3D (distorts shapes/alignment, skews area). No donut (the hole shrinks slice area further). Max **6–8 categorical series colours** per chart (Tableau guidance: max 7); vary lightness as well as hue so series still separate in grayscale.
- **Applies to:** Work A, Monitor, Stream (core).

### 3.3 Status and alerts — ration colour, calibrate thresholds, alert on crossings

- **What:** if everything is emphasized, nothing is. Normal state = grey / single neutral; one accent = "needs attention, only when true". Status = **colour + icon + text label** (e.g. `● OK`, `▲ Degraded`, `✕ Down`) — never a bare red/green dot. Alert on **crossings, not standing conditions** (fire once when a metric crosses, stay quiet while it sits low, fire again only on recovery + re-cross). Add **cooldowns** (e.g. don't re-alert for the same issue within 2 h). Retune any threshold whose honest reaction is "that's fine, actually".
- **Why:** colour alone fails WCAG 1.4.1 and fails ~8% of men with colour-vision deficiency; red/green-only pairs are the most common confusion. Uncalibrated thresholds cause alert fatigue — operators stop looking within weeks (Armalo case study: incident-awareness median fell from 4 h to 15 min after cutting to 12 tiles).
- **Implementation:**
  - Consider blue/teal = good, orange/magenta = alert as a colour-blind-safer status palette (Tableau guidance).
  - Threshold calibration **[heuristic]** (Armalo, single practitioner source): set yellow to appear **~2×/week** and red **~1×/month**, calibrated to the actual rate of conditions needing intervention; alert only on red, and on yellow persisting **>4 hours** (2 hours for backlog-type tiles) — transient yellow is jitter.
  - Avoid threshold discontinuity: 89% green vs 91% red lies about a continuous signal — show the value + trend + distance-to-threshold alongside the band.
  - Severity must mean something: warning vs critical vs out-of-stock, with per-type toggles.
- **Applies to:** Work A, Monitor, Stream (core). Work B: raffle/check-in "already checked in" states (§5.1) use the same colour+icon+text pattern; Music: cue/alert states.

### 3.4 Dense tables — structure makes density readable

- **What:** high density is readable when *structure* organises it: fewer columns by default, user adds more. Real `<table>` with `<caption>`, `<thead>`, `<th scope>`. Sortable headers, filters/search, row checkbox + bulk actions above/below the table; never hide actions under hover-only menus. NN/g's four table tasks: **Find, Compare, View/Edit one row, Take action**.
- **Why:** tables are where operators do real work; hover-only actions and centre-aligned numbers slow them down and cause errors.
- **Implementation:**
  ```css
  /* Alignment: numbers right-aligned, same decimals down a column; text left-aligned; never centre-align data */
  td.num{ text-align:right; font-variant-numeric:tabular-nums; }
  /* Density tiers (IBM Carbon scale): XS/compact 24px, small 32px, medium 40px, large/default 48px, XL 64px (two-line rows) */
  .table{ --row-height:48px; } .table.compact{ --row-height:32px; }
  ```
  Ship comfortable `48px` default + compact `32px` opt-in; persist the choice. Never compact-only. Sticky headers + pinned first (identifier) column once the table exceeds the viewport; on mobile, sticky header + sticky left column with a clear horizontal-scroll signal. Row tracking: pick *one* aid — subtle zebra striping *or* row borders *or* hover highlight — don't stack all three. Hover + keyboard-focus highlight always. **Pagination over infinite scroll** for find/compare/return tasks. Remove chartjunk: 3D, heavy gridlines, drop shadows, redundant legends, axis labels repeated on every tick.
- **Applies to:** Work A, Stream (core). Monitor: same pattern at smaller scale. Work B: attendee lists on the day-of screen.

### 3.5 Real-time updates — preserve truth, never shift layout

- **What:** a refresh must not return users to the top, clear filters/selections/scroll, or swap content under the pointer. Stale is not an error and not loading — it is a third state. Show freshness in the widget header, not only a global bar: "Updated 14:32, 6 Oct · Refreshing" / "Updated 2 min ago".
- **Why:** layout shift during an incident destroys trust and causes mis-clicks; presenting stale data as current is worse than showing it as stale.
- **Implementation:**
  - Keep the last successful state visible, marked as updating; disable/qualify freshness-dependent actions rather than blanking the screen. On refresh failure, keep stale data *with a warning + timestamp* — never present it as current.
  - Design all **5 states per widget**: loading, empty, partial, stale, error — with real copy (what it will show, why blank, what to do next).
  - Skeletons must match final layout exactly (same sizes/positions/count) to avoid cumulative layout shift; reserve realistic space; don't draw 12 placeholder rows for a result that may be empty. Shimmer restrained; respect reduced motion (§9.1).
  - Interaction latency (Nielsen's limits): `0.1s` feels instant, `1s` keeps flow of thought, `10s` is the edge of attention; Google INP good ≤`200ms` (75th percentile). Sorting/filtering belongs in the ≤200ms band; slower → skeleton. Animate value changes with a brief colour flash, not a re-layout.
  - Refresh cadence: match the decision, not the data — sub-minute for ops, daily for analytical. Expose pause/resume + manual refresh; auto-refresh must be pausable (WCAG 2.2.2) and must not steal focus or reset a row being inspected. Debounce/throttle: don't re-render unchanged data.
- **Applies to:** Work A, Monitor, Stream (core). Kiosk: freshness stamp is mandatory (§7.4); Work B: day-of counts update live but must not reset the list.

### 3.6 Frosted glass — `backdrop-filter`

- **What:** `backdrop-filter: blur() saturate()` creates true frosted glass over live content (video kiosk overlays, sticky dashboard headers, dialogs). No pseudo-element blurred-background hack.
- **Why:** glass surfaces let live content show through while keeping the foreground readable — the signature move of the Fable elevation pass (reel 1).
- **Implementation:**
  ```css
  .glass{
    background:oklch(0.15 0.02 280 / 0.6); /* dark glass; light: oklch(1 0 0 / 0.6) */
    backdrop-filter:blur(20px) saturate(1.5);
    -webkit-backdrop-filter:blur(20px) saturate(1.5);
    border:1px solid oklch(1 0 0 / 0.1);
  }
  /* Lighter, cheaper variant for headers: blur(12px) saturate(1.5) with rgba(255,255,255,0.1) */
  @supports not (backdrop-filter: blur(1px)){ .glass{ background:var(--surface-solid); } }
  ```
  Keep blur `12–20px` (more is expensive, especially on Pi/low-end hardware — prefer a solid surface there); always pair with a semi-opaque background + border, or text over busy video will fail contrast — test the *worst-case* backdrop, not a clean one. Note: iOS 26 "Liquid Glass" makes translucent controls a platform idiom, but NN/g (2026) warns legibility suffers when contrast drops; don't let glass eat your 4.5:1.
- **Applies to:** Site, Work A (sticky headers/dialogs), Stream. Monitor/Kiosk on Pi: prefer solid surfaces (performance). Music: glass over album art is fine on modern phones.

### 3.6b Liquid glass — real refraction with SVG filters (reel 6 — Ania Kubow, for Work B)

- **What:** plain `backdrop-filter: blur()` averages the pixels behind a surface, so it reads as a flat grey rectangle — real glass *bends* light. Build the refraction with an SVG filter: `<feTurbulence>` for noise texture plus `<feDisplacementMap>` to shift backdrop pixels sideways, applied via `backdrop-filter: url(#lg)`, with a 1px white inset highlight for edge lighting. This is the iOS 26 "Liquid Glass" look.
- **Why:** on the conference tool, glass surfaces (sticky day-of headers, check-in overlays, raffle cards) sit over live, colourful content — blur-only glass looks muddy and cheap next to it; refracted glass reads as a real material and keeps the interface feeling premium.
- **Implementation:**
  ```html
  <svg width="0" height="0" aria-hidden="true">
    <filter id="lg">
      <feTurbulence type="fractalNoise" baseFrequency="0.01" numOctaves="2" result="noise"/>
      <feDisplacementMap in="SourceGraphic" in2="noise" scale="12"/>
    </filter>
  </svg>
  ```
  ```css
  .liquid-glass{
    background:oklch(1 0 0 / 0.18);
    backdrop-filter:url(#lg);
    -webkit-backdrop-filter:url(#lg);
    box-shadow:inset 0 0 0 1px oklch(1 0 0 / 0.55); /* 1px white inset highlight */
  }
  /* Fallback where SVG-filter backdrop is unsupported: plain blur glass (§3.6) */
  @supports not (backdrop-filter: url(#lg)){ .liquid-glass{ backdrop-filter:blur(20px) saturate(1.5); } }
  ```
  Keep the displacement scale modest (8–16) — higher values distort text behind the surface. Always test contrast of text *on* the glass against the worst-case backdrop (§10), and respect reduced motion (§9.1) — the effect is static, so it is safe, but don't animate the turbulence. Expensive on low-end hardware: use it on hero surfaces and key overlays, not on every card; never on Pi/kiosk screens.
- **Applies to:** Work B (core — conference tool overlays, day-of headers, raffle cards), Site, Work A (dialogs/sticky headers). Monitor/Kiosk: skip (performance).

### 3.7 Shadows — five elevations, and dark mode doesn't use them

- **What:** five shadow elevations (Refactoring UI), smallest to largest: `0 1px 3px hsla(0,0%,0%,.2)` (sm) up through large. In dark mode prefer tonal elevation (§8) — shadows alone won't read on dark backgrounds.
- **Why:** shadows are depth cues in light mode; on dark surfaces they are invisible, so a dark UI that relies on shadows reads as a flat void.
- **Implementation:** define shadow tokens; never write a one-off `box-shadow` on a component.
- **Applies to:** Work A, Work B, Monitor, Stream, Site (light mode). Dark mode: use §8 instead.

### 3.8 Pulsating live dot — status you can see at a glance (Ania Kubow reel, "Pulsating dot (AI-app style) in minimal code" — https://www.instagram.com/reel/DcjRd1jtRBh/)

- **What:** a live-status dot in one `<span class="dot">` — no wrapper + ring + dot spans. `@keyframes pulse` animates `box-shadow` from 0 to 14px while fading to transparent, infinite with a `cubic-bezier` timing function; the shadow inherits `border-radius`, so it forms a perfect ring.
- **Why:** a pulsing dot is the universal "live right now" signal; the one-span version is less markup and less layout, and the ring always matches the dot's shape.
- **Implementation:**
  ```css
  .dot{ width:10px; height:10px; border-radius:50%; background:#22c55e; animation:pulse 2s cubic-bezier(.4,0,.6,1) infinite; }
  @keyframes pulse{
    0%{ box-shadow:0 0 0 0 rgba(34,197,94,.5); }
    100%{ box-shadow:0 0 0 14px rgba(34,197,94,0); }
  }
  ```
  Variants: Live (green), Rec (red), Busy (yellow). Always pair the dot with a text label (§3.3 — never colour alone). Disable the pulse under reduced motion (§9.1) and leave the static dot.
- **Applies to:** Work A, Monitor, Stream (core — live service/stream status), Work B (check-in open indicator). Kiosk: static dot only (no animation on unattended screens).

---

## 4. Forms & registration

### 4.1 Mobile-first form layout — one column, labels above, 16px / 48px

- **What:** one column, stacked, in logical order. Labels are real `<label for=id>` above the field, always visible. Inputs: `min-height:48px`, full width, `font-size:16px`, `padding:12px 16px`, `border-radius:8px`. Primary submit: `min-height:48px`, full width on mobile, `16px`, `600` weight. `24px` between fields.
- **Why:** multi-column forms force zig-zag scanning and skipped fields (Baymard eye-tracking + NN/g). Below 16px, iOS Safari auto-zooms on focus. 48px targets are the Material/Google minimum; Apple minimum is 44×44pt.
- **Implementation:**
  ```css
  .field{ display:grid; gap:6px; margin-block-end:24px; }
  label{ font-size:14px; font-weight:600; }
  input,select,textarea{
    min-height:48px; width:100%; font-size:16px;
    padding:12px 16px; border:1px solid var(--border); border-radius:8px;
  }
  button[type=submit]{ min-height:48px; width:100%; font-size:16px; font-weight:600; }
  ```
  Exceptions to single-column only for tightly-related micro-fields (expiry MM/YY, city/postcode on desktop). No horizontal scroll at `320px`; no fixed-width containers inside the form.
- **Applies to:** Work B (core), Site, Music (settings/prep forms).

### 4.2 Labels, placeholders, and input types

- **What:** placeholder is *never* the label — it disappears, hurts memory and keyboard users, and looks like autofill. Placeholder only for format examples (`name@example.com`). Mark *optional* fields, not required ones (or mark required with `*` + `required` + `aria-required`). Use the right input type and autocomplete: `type=email` (+ `inputmode=email`), `tel`, `url`, `date`, `number`; `autocomplete="name|email|tel|postal-code"` so browsers fill in one tap.
- **Why:** correct keyboard per field + autofill turns a 2-minute form into a 20-second form on mobile.
- **Implementation:** `<label for="email">Email address</label><input id="email" type="email" inputmode="email" autocomplete="email" placeholder="name@example.com">`
- **Applies to:** Work B (core), Site, Music.

### 4.3 Cut fields to the minimum

- **What:** name + email/phone + one question converts far better than 8 required fields. Group related fields together. Every field must justify itself: if the answer is not used on the day, delete the field.
- **Why:** each additional field is a reason to abandon the form — and on a phone, in a queue, the cost is higher still.
- **Implementation:** audit the field list against actual day-of needs; move "nice to know" questions to a post-registration survey.
- **Applies to:** Work B (core), Site (contact/newsletter forms).

### 4.4 Touch targets and the thumb zone

- **What:** targets `≥48×48px`, `≥8px` gap between adjacent targets; primary action full-width on mobile, in the thumb zone (lower third); never put Confirm/Cancel adjacent without separation (§2.8). Disable the submit button after the first tap + show a spinner — without immediate press feedback users double-tap and double-submit.
- **Why:** 48px is the Material/Google minimum; smaller targets on a phone in a queue produce mis-taps and duplicate submissions.
- **Implementation:** press feedback within **50ms** (colour shift / scale / ripple — see §9.5).
- **Applies to:** Work B (core), Music (mid-class use), Kiosk touch controls, Monitor (mobile views).

### 4.5 Error handling — inline, next to the field, with a fix (NN/g, 10 guidelines)

- **What:** (1) Inline validation as soon as the user finishes a field (on blur), not on submit only. (2) Indicate success for complex fields (live password meter, green check + "Username available") — but don't add success indicators where they add no context (a merely-filled required field needs none). (3) Error message **next to / below the field** — explicit, human-readable, polite, precise, constructive: "Enter an email such as name@example.com" beats "Invalid input". (4) Colour: red = error, orange/yellow = warning, green/blue = success; add a semitransparent same-colour background to the error field on long pages. (5) Icon + subtle animation (pulse/bounce on the *icon*, never the text) so colour-blind users can scan; don't animate multiple icons at once. (6) Modals/confirmation dialogs sparingly. (7) Don't validate before input is complete — flagging a half-typed email is interrupting mid-sentence. (8) A validation summary at the top is a useful overview but **never the only indication** (the message leaves the viewport when the user scrolls to the field). (9) Don't use tooltips for errors (hidden behind hover/click). (10) A repeated error (≥3× on one field) = a design bug, not a user bug — review analytics, test, redesign the requirement/message.
- **Why:** inline, specific, fix-oriented errors minimise working-memory load; "when users make errors, it's not their fault."
- **Implementation (WCAG overlay):** 3.3.1 (A) error identified in text; 3.3.3 (AA) suggest a fix where known; set `aria-invalid="true"` + `aria-errormessage`/`aria-describedby` on fields in error (don't set `aria-invalid` on an empty required field until submit is attempted); use `role="alert"` / `aria-live="polite"` for the summary so screen readers announce it.
- **Applies to:** Work B (core), Site, Work A, Monitor, Stream, Music.

### 4.6 Confirmation states — make success unmissable, then get out of the way

- **What:** registration confirmation shows (a) name + event/date/venue, (b) QR code + backup code, (c) "Add to calendar" link, (d) what happens next — in the confirmation email *and* on screen. Send a reminder ~24 h before with the same QR.
- **Why:** the confirmation is the attendee's ticket; if any of the four pieces is missing, support gets the call.
- **Implementation:** confirmation screen + email must contain identical information; the QR on screen must be the same code as in the email.
- **Applies to:** Work B (core).

### 4.7 Modern slider — Material 2025 (Ania Kubow reel, "Updating UI slider design for 2025 — Material Design slider" — https://www.instagram.com/reel/Dfhr3ySRqzw/)

- **What:** replace the 2013 iOS-7 slider (thin grey track, round handle, shadow) with Google's Material slider: chunky 16px track, tall thin 4×44px handle that never touches the track, 6px gap each side.
- **Why:** the old slider's thin track and small handle are hard to grab on touch screens and look dated; the Material version is built for thumbs.
- **Implementation:** pure CSS with one custom property `--v` controlling position (`calc(var(--v) - 6px)`, `border-radius`); the native `<input type="range">` sits invisibly on top for accessibility, and a few lines of JS copy its value to `--v`. Keep the native input — never rebuild a slider from divs, or keyboard/screen-reader users lose it (§10).
- **Applies to:** Music (core — volume/progress sliders), Work B (where relevant — e.g. quantity or donation sliders). Work A/Monitor/Stream: where settings sliders appear.

---

## 5. Check-in, QR & day-of logistics

### 5.1 Check-in flow — search-first, scan-first, one task per screen

- **What:** at the door, the job is "find this person and mark them arrived in seconds", not "fill in a form". Design for a queue behind the user.
- **Why:** every extra tap multiplies across hundreds of attendees; a 10-second flow becomes a 30-minute queue.
- **Implementation:**
  - **Staff scan flow (fastest):** big camera viewfinder → scan → full-screen result (name + photo/initials + ticket type, huge) → auto-advance after ~1s, no extra tap. Duplicate scan → show **"Already checked in at 09:42"** in amber, not an error; never double-count.
  - **Attendee self-check-in:** one task per screen, visible progress (`Step 1 of 3`), one obvious CTA per screen, clear Back, no timeouts that cut a person off mid-form.
  - **Name lookup fallback is mandatory:** some guests lose tickets, phones die, screens crack. Search by name (fuzzy, large typeahead), plus a readable reference/backup code printed beside every QR.
  - **Separate flows** for attendee / speaker / staff / VIP where the next step differs; don't force one flow to explain everything.
- **Applies to:** Work B (core).

### 5.2 QR / barcode scanning UX

- **What:** one code, one job. A code that opens a mixed long page confuses people; link straight to the thing they want. Add a short call-to-action beside it ("Scan to check in", "Find your table") and a short written URL fallback.
- **Why:** the door is where the network is worst (2,000 phones on 1–2 cell sites) — a link-based QR fails exactly when it matters.
- **Implementation:**
  - **Placement:** eye level, flat surface, room to stand back, where people can stop *without blocking the entrance*; repeat the code *before* the front of the queue so guests prepare. Avoid curved/glossy surfaces and backlight. Test the *printed* item on multiple phones, not just the design file.
  - **Size/robustness:** printed ticket QR **≥3 cm**; error correction **Q or H** (tickets get folded/wet/crumpled); test scanning from a *screen* (glossy, low brightness, auto-dimming, cracked screens behave differently from paper).
  - **Connectivity:** **encode ticket data itself in the QR, never just a link**, for entry; Wi-Fi credentials and calendar entries likewise encoded offline. Dynamic/link-based codes are fine for agenda/feedback (consumed while seated). **Switch on offline mode before doors open**; have a staffed/printed fallback and >1 scanner at busy times so one dead device doesn't stop the line.
  - **Security:** a public QR does not prove ownership — the ticketing system must validate a signed ticket / attendee record server-side (or offline signature); never use a public form as proof of paid admission.
  - **Scanner UI:** continuous scan (no tap-to-scan per ticket), haptic + sound + large colour+icon result, torch toggle, "scan failed — try again / type code" inline. Keep the screen awake (disable sleep during check-in); bring chargers/power banks.
- **Applies to:** Work B (core).

### 5.3 Day-of logistics screen (staff)

- **What:** counts at the top (Checked in `312 / 450`, No-shows, Walk-ins), live list sorted by most-recent, filters by status, big "Undo check-in" (mistakes happen under pressure — make reversal one tap, with confirmation, not a buried admin action).
- **Why:** the logistics screen is an ops dashboard during the event (§2.2 caps apply: counts first, then the list), and undo is the most-used action on the day.
- **Implementation:** counts follow the KPI card pattern (§3.1); list updates live without resetting scroll or filters (§3.5); offline/sync-failed states get a distinct, honest message ("Saved on this device — will sync when connection returns", with a count of unsynced check-ins) — never silently pretend success. Duplicate, already-checked-in, wrong-event, and expired-ticket are *expected* states: design each as a calm, specific screen with the next action, not a generic red error.
- **Applies to:** Work B (core).

### 5.4 Check-in success — readable at arm's length

- **What:** full-screen green check + name in **≥24px bold** + ticket type, auto-dismiss/advance; success must be readable at arm's length and by the *next* person in the queue, not just the operator.
- **Why:** the operator, the attendee, and the queue all need to read the result without leaning in.
- **Implementation:** result screen uses the status pattern (colour + icon + text, §3.3); auto-advance ~1s after a successful scan.
- **Applies to:** Work B (core).

---

## 6. Raffle

### 6.1 Fairness must be *visible*

- **What:** close the entry list before the draw, show the final participant count, and state the rules in one breath before starting: how people entered, how many entries, how many prizes. Order prizes smallest → main prize last; announce the total prize count up front.
- **Why:** a raffle tool that just prints a name into a text box asks for blind trust. Visible process is the product.
- **Implementation:** draw live on a screen everyone can see (wheel / slot / name-shuffle / countdown — wheel is instantly understood by large crowds, slot is fastest); drawn winners leave the pool automatically (no double win); have **backup winners** ready; if a winner is absent, wait a few seconds, call clearly, then move to the backup and say so.
- **Applies to:** Work B (core).

### 6.2 Record the draw — seed, fingerprint, public results

- **What:** save each draw with its random seed + a fingerprint of the entry list, and publish winners + ticket numbers + time on a public results page. Share the entry-list URL *before* the draw so anyone can verify no names were added/weighted after.
- **Why:** verifiability after the fact is what separates a fair draw from an accusation.
- **Implementation:** use `crypto.getRandomValues()`, not `Math.random()`. Remove duplicates unless multiple entries are explicitly allowed; state weighting rules publicly *before* the draw.
- **Applies to:** Work B (core).

### 6.3 Raffle presentation

- **What:** short build-up, then let the animation run — don't talk over the reveal. Keep the winner on screen for several seconds in the largest type on the screen; then a persistent winner list. Test screen + connection + spare device logged in before going on stage.
- **Why:** the reveal is a moment; talking over it or flashing the name for one second wastes it.
- **Implementation:** winner name in the largest type on the screen (§7.1 sizing for the room), held ≥5s, then a persistent results list. Motion follows §9 (springs for the wheel, not for the reveal text).
- **Applies to:** Work B (core).
- **Note:** raffle legality (gambling/lottery rules) varies by jurisdiction and was out of scope of the research — check local rules before running a public draw.

---

## 7. Kiosk & glanceable displays

### 7.1 Legibility from distance — size type from the farthest reader

- **What:** capital-letter height = **1 inch per 20 ft of viewing distance** for fast reading (30 ft/in if unhurried). Metric: cap height in mm ≈ distance in metres × 4.2. Line spacing **1.7× cap height**.
- **Why:** text sized for a phone held 30 cm away is unreadable from the lobby door; text sized from the farthest reader is readable everywhere closer.
- **Implementation:**

  | Farthest reader | Cap height | Example |
  |---|---|---|
  | 8 ft (lobby doors) | 0.4 in (~28px on 1080×1920 portrait) | 32-in portrait panel is enough |
  | 15 ft | 0.75 in | Medium lobby / waiting room |
  | 20 ft+ | 1 in | 50-in board only pays off here |

  Digital-signage variant: headline capitals at **20–30 ft per inch**, one message per slide, 1920×1080 canvas (1 canvas px = 1 screen px), **60px (~3%) margin** clear on every side so bezels hide nothing, 2–3 colours + white, one typeface family at two weights (bold headline, regular supporting line). Increase text ~20% for every 10 ft of extra distance.
  Minimums for touch kiosks: important text **≥4 mm high on screen** (~20–24px on a 1080p 21-in display); body never below the platform minimum (Apple 11pt). High contrast at all times; glare is the enemy — test in the real lighting.
  Don't oversize the panel: a 50-in board in an 8-ft lobby wastes most of its glass on pixels nobody uses from the door. Design in two zones: *distant headline* + *near touch controls* (touch happens at 2–3 ft, arm's length).
- **Confidence:** the 20 ft-per-inch rule is **[heuristic]** — FHWA legibility research via a single practitioner source (IMD Signage, 2026). Treat as a sizing starting point and verify in the real room.
- **Applies to:** Kiosk (core). Work B: raffle reveal screen and check-in signage; Music: class-room display if used at distance.

### 7.2 One message, one screen — glanceability

- **What:** a passer-by gives the screen seconds, not a reading session. One slide = one message; a lunch offer is its own slide, not a line under the coffee list. Calendar kiosk: today's agenda first (now + next, large), then today/tomorrow; hide past events; show clock + date huge; weather/countdowns as secondary. Read-only by design — editing happens on the phone, not the wall.
- **Why:** glanceability is the kiosk's entire job; a second message on the same slide is a message nobody reads.
- **Implementation:** hierarchy on a wall: clock/date → current event → next event → the rest, in descending size. Use size + contrast, not decoration, to separate messages.
- **Applies to:** Kiosk (core), Stream (status walls), Monitor (wall displays).

### 7.3 No-interaction design — affordance, attract, recover

- **What:** people don't automatically know a large screen is touch-enabled. Signal it: a pulsing "Touch to start" button, an attract loop, a hand icon, a visible home/attract state. Screens up to **72 in / ~380× a phone's area** change field of vision, arm motion, and privacy — design for reach (controls below eye level, in the 15–48 in touch zone), not for a desktop mouse.
- **Why:** a kiosk with no affordance is a poster; a kiosk with no reset leaks the previous user's data.
- **Implementation:**
  - Idle behaviour: attract loop after **30–60s** idle; reset to home after inactivity (with a visible countdown/warning, e.g. "Returning to start in 10s — tap to continue"); clear any personal data on reset. Hide the cursor (`unclutter -idle 5`); disable browser chrome, context menus, and navigation away from the app (kiosk/Guided Access/Single App Mode).
  - No dead ends: every screen has a visible Home / Start over; no state that requires a keyboard to escape.
  - Shared mobile rules that transfer: natural gestures, minimise tap/typing/moving between screens, simple animation feedback, obvious tappability, easy targets, legible text. Rules that *don't* transfer: thumb-zone, one-handed use, privacy (a kiosk is public — no personal data on screen, no shoulder-surfing-sensitive content).
  - Kiosk mounting (ADA-informed, practitioner guidance — not legal advice): touch zone **42–48 in** from floor, clear floor space **30×48 in**, adjustable tilt; controls reachable seated and standing.
  - Timeouts (WCAG 2.2.1): time limits must be adjustable/extendable; warn before a session expires; never cut a person off mid-form without warning + a way to extend. Inactivity warning + visible "Need help?" / assistance button; sessions must clear personal data after inactivity.
  - Language & clarity: plain language, universally recognised icons, language choice on the *first* screen; kiosk screens must not expose the previous guest's data (clear on completion/timeout).
- **Applies to:** Kiosk (core). Work B: self-check-in kiosks (same rules).

### 7.4 Auto-refresh, auto-recovery, unattended operation (Raspberry Pi)

- **What:** the kiosk must boot into the app with no intervention, recover from failures by itself, and always show whether what is on screen is current.
- **Why:** nobody is standing next to a wall display to restart it; a frozen screen that looks live is worse than a blank one.
- **Implementation:**
  ```bash
  chromium-browser --kiosk --noerrdialogs --disable-infobars --no-first-run https://your-dashboard-url
  # autostart: ~/.config/autostart/kiosk.desktop (or ~/.config/labwc/autostart on Wayland/Bookworm)
  # disable screen blanking: raspi-config → Display Options → Screen Blanking → No
  # hide cursor: sudo apt install -y unclutter
  ```
  - Refresh: prefer in-page refresh (fetch + DOM update, or `setInterval` / SWR) over full-page reload — full reloads flash, lose scroll, and re-show loading states. If a hard reload is needed, poll the server for up to **60s** before launching the browser (Chromium otherwise starts before the local server is ready), and reload on a sane cadence: **every 5 min** for a calendar (calendars re-fetched hourly), **90s** only for fast-changing signage.
  - Power: Pi runs 24/7 (<5 W); put the *monitor* on a timer (e.g. cron off 22:00, on 07:00). Enable SSH for remote management; keep the OS/Chromium updated.
  - Failure modes to design for: no network on boot (show cached last-known agenda + "Offline — last updated …", not a browser error page); API down (stale banner + timestamp); clock drift (NTP); SD-card wear (read-only root / tmpfs where possible). Every unattended screen needs a *visible* "last updated" timestamp so a frozen screen is detectable.
  - Video kiosk: autoplay muted + loop where appropriate, captions on, no reliance on sound; respect `prefers-reduced-motion` and WCAG 2.2.2 (pause/stop/hide for auto-playing content >5s); keep videos short and captioned, with a static fallback frame if playback fails.
- **Applies to:** Kiosk (core), Monitor (Pi-based), Stream (status walls).

---

## 8. Dark mode

### 8.1 Depth by lightness, not shadow

- **What:** shadows are invisible on dark backgrounds. Create depth by making higher surfaces *lighter*. Dark-mode status text usually needs a lighter tint than the light-mode hex.
- **Why:** a full-dark UI without surface differentiation reads as a flat void.
- **Implementation — tokens (AdminLTE / Material):**

  | Role | Light | Dark |
  |---|---|---|
  | Page bg | `#f4f6f9` / `#f8f9fa` | `#121212` |
  | Card surface | `#ffffff` | `#1e1e1e` |
  | Elevated (menu/modal) | — | `#2d2d2d` |
  | Primary text | `#212529` | `#e1e1e1` |
  | Secondary text | `#6c757d` | `#8b949e` |
  | Borders | `#dee2e6` | `#30363d` |

  Material 3 tonal elevation (better): surface tint = primary colour at **5% (L1), 8% (L2), 11% (L3), 12% (L4), 14% (L5)** over the dark surface, shadow secondary. Light primary = tone 40, dark primary = tone 80; surface light tone 99, dark tone 6.
  Dark sidebar + light content is a proven pattern (`#343a40` sidebar + `#f4f6f9` content + `#0d6efd` accent).
- **Applies to:** Work A, Monitor, Stream, Music, Site (core). Work B: staff screens (attendee-facing flows are usually light).

### 8.2 One token set, switched by `color-scheme`

- **What:** define one token set and switch it with `color-scheme: light dark` + `light-dark()` — never redefine tokens per theme.
- **Why:** two token sets drift apart; one set with `light-dark()` stays consistent by construction.
- **Implementation:**
  ```css
  :root{ color-scheme:light dark; }
  :root{ --bg: light-dark(oklch(1 0 none), oklch(0.145 0 none)); }
  /* Add <meta name="color-scheme" content="light dark"> */
  ```
  Support: Chrome 123, Firefox 120, Safari 17.5. Never pure `#000` text on pure `#fff` or pure-white text on black for long reading — use off-whites/greys.
- **Applies to:** Work A, Monitor, Stream, Music, Site.

### 8.3 Dark-mode depth (reel 2 — Charles Liu hack 8)

- **What:** in dark mode, create depth with lighter surfaces instead of shadows — same principle as §8.1, stated as a CSS habit: raise a surface by lightening it, don't add a shadow.
- **Why:** shadows don't render on dark backgrounds; lightness steps are the only depth cue that survives.
- **Implementation:** `background: color-mix(in oklch, var(--surface), white 4%);` per elevation step.
- **Applies to:** Work A, Monitor, Stream, Music, Site.

### 8.4 Semantic colours in both modes

- **What:** success `#198754`, danger `#dc3545`, warning `#ffc107`, info `#0dcaf0` (Bootstrap 5 values). Test each in *both* modes at 4.5:1 (text) / 3:1 (non-text). Mute colours in dark mode (reel 3): saturated colours vibrate on dark backgrounds — reduce chroma ~30–50%.
- **Why:** a warning yellow that passes in light mode often fails in dark mode; testing both modes is the only way to know.
- **Implementation:** define semantic colours as OKLCH tokens with separate light/dark lightness values; verify with a contrast checker in both themes, including hover/focus states.
- **Applies to:** Work A, Monitor, Stream, Music, Site.

---

## 9. Motion & animation

### 9.1 Motion tokens — durations and easing (Material 3)

- **What:** micro-interactions `100–200ms`, component transitions `200–300ms`, page transitions `300–500ms`, never `>700ms` for UI. Ease-out to enter, ease-in to exit. Larger area / farther travel = longer duration; **exits ~0.8× the enter duration** (e.g. dialog enter 400ms, exit 200ms).
- **Why:** slow UI feels broken; fast UI feels instant. Exits shorter than enters feels snappy rather than sluggish.
- **Implementation:**
  ```css
  :root{
    --dur-fast:100ms; --dur-base:200ms; --dur-slow:300ms;
    --ease-out:cubic-bezier(0,0,0.2,1); --ease-in:cubic-bezier(0.4,0,1,1);
    --ease-standard:cubic-bezier(0.2,0,0,1);
  }
  ```
  Material 3 tokens: short 50/100/150/200ms (state layers, icons, switches); medium 250/300/350/400ms (entering/exiting elements, expanding cards); long 450/500/550/600ms (large surfaces, full-screen transitions). Standard `cubic-bezier(0.2,0,0,1)`; decelerate `(0,0,0,1)` entering; accelerate `(0.3,0,1,1)` exiting; emphasized-decelerate `(0.05,0.7,0.1,1)`; emphasized-accelerate `(0.3,0,0.8,0.15)`.
  Animate only `opacity` + `transform` (compositor-friendly); never animate `width/height/top/left` on live dashboards.
- **Applies to:** all projects.

### 9.2 Reduced motion — mandatory

- **What:** honour `prefers-reduced-motion`. WCAG 2.3.3 / 2.2.2: motion triggered by interaction must be disableable; auto-playing/carousel content >5s must be pausable/stoppable.
- **Why:** vestibular disorders make motion genuinely harmful, not merely annoying.
- **Implementation:**
  ```css
  @media (prefers-reduced-motion: reduce){
    *,*::before,*::after{ animation-duration:0.01ms !important; animation-iteration-count:1 !important; transition-duration:0.01ms !important; scroll-behavior:auto !important; }
  }
  ```
  Gate non-essential parallax/autoplay behind `prefers-reduced-motion: no-preference` in JS too.
- **Applies to:** all projects.

### 9.3 Velocity springs — springs for gestures, ease for buttons (reel 4)

- **What:** a spring carries *velocity*, so an interrupted animation bends instead of restarting; a flick's velocity flows into the settle. Use springs for anything dragged/interrupted; use fixed easing for button presses (a press carries no force — bounce reads as wobble) and for modals/dialogs (ease-out instead).
- **Why:** fixed-duration easing restarts from zero when interrupted; springs feel physical because they preserve momentum.
- **Implementation:**
  ```js
  // Motion / Framer Motion — drag release keeps velocity, button does not
  function onRelease(velocity){ animate(y, target, { type:"spring", duration:0.5, bounce:0.2, velocity }); }
  function onButtonPress(){ animate(y, target, { duration:0.3, ease:[0.32,0.72,0,1] }); }
  // Follow-the-pointer: useSpring(value, { stiffness:100, damping:10 }) // bounce ≈0.5
  // Keep bounce 0.1–0.3 for gestures; functional data should update directly, not spring.
  ```
  Pure-CSS spring approximation: `linear()` takes unlimited stops and can trace a damped spring/bounce that `cubic-bezier()` (2 control points) cannot. Generate the stops with a tool; don't hand-write them. `linear()` is Baseline Widely Available since Dec 2023. Quick cubic approximations: `--spring-bounce:cubic-bezier(0.34,1.56,0.64,1)`, `--spring-smooth:cubic-bezier(0.22,1,0.36,1)`, `--spring-snappy:cubic-bezier(0.16,1,0.3,1)`.
- **Applies to:** Music (playlists/carousels), Work B (raffle wheel, check-in transitions), Site, Work A (draggable panels). Kiosk: minimal motion — skip springs.

### 9.4 Entry and press feedback (reel 4 — animation hacks 1–2)

- **What:** scale elements in from **0.97** on entry; add press feedback by scaling buttons to **0.97** when pressed (~150ms ease-out, then spring back).
- **Why:** 0.97 is enough to feel alive without looking like a bounce; press feedback within 50ms tells the user the tap registered (without it, users double-tap and double-submit).
- **Implementation:**
  ```css
  .card-enter{ animation:enter .25s var(--ease-out); }
  @keyframes enter{ from{ opacity:0; transform:scale(0.97); } }
  button:active{ transform:scale(0.97); transition:transform 150ms ease-out; }
  ```
  Drive press feedback with a CSS transition so an early release retargets smoothly.
- **Applies to:** Work B, Music, Site, Work A, Monitor, Stream.

### 9.5 Error shake and directional slides (reel 4 — animation hacks 3–4)

- **What:** shake input fields on error instead of just turning red; use directional slide transitions instead of fades between steps (slide left for "next", right for "back").
- **Why:** a shake is a spatial signal that survives colour-blindness; directional slides teach the user where they are in a flow, while fades teach nothing.
- **Implementation:** shake = `translateX` keyframes, `±4px`, `300ms`, applied to the *field* (not the error text); pair with the icon pulse from §4.5. Slides: `transform: translateX(±24px)` + opacity, `250ms`, direction matching navigation.
- **Applies to:** Work B (core — multi-step registration/check-in), Music, Site. Work A: error shake on filter/search inputs.

### 9.6 `interpolate-size` — animate height to `auto` (reel 4 — hack 5)

- **What:** the 20-year-old problem (accordion/dropdown height `0 → auto` couldn't transition) is solved by opting in at `:root`.
- **Why:** accordions and expandable rows are everywhere in dashboards and forms; JS height measurement is fragile and janky.
- **Implementation:**
  ```css
  :root{ interpolate-size:allow-keywords; }
  .accordion{ height:0; overflow:hidden; transition:height .3s ease; }
  .accordion.open{ height:auto; }
  /* also enables calc-size(): height:calc-size(auto, size + 2rem) */
  ```
  **Support caveat:** Chrome 129+ only per good-css (2026); not fully supported in Firefox/Safari yet — provide the grid `0fr → 1fr` trick as fallback (`grid-template-rows:0fr` → `1fr` with `overflow:hidden` on the child), which works everywhere.
- **Applies to:** Work A, Work B, Monitor, Stream, Site.

### 9.7 Masked edges — fade scrollable content instead of hard-clipping (reel 2 — hack 6)

- **What:** fade carousel / horizontal-scroll edges with a gradient mask so content appears to drift in/out and signals "there is more".
- **Why:** a hard clip looks like a bug; a fade is an affordance that says "scroll".
- **Implementation:**
  ```css
  .scroller__content{
    mask-image:linear-gradient(to right, transparent, black 10%, black 90%, transparent);
    -webkit-mask-image:linear-gradient(to right, transparent, black 10%, black 90%, transparent);
  }
  /* vertical: to bottom, transparent, black 12%, black 88%, transparent */
  ```
  Apply the mask to an *inner wrapper*, not the scrolling element itself, or the scrollbar region gets masked too. Also useful for fading long text previews (`to bottom, black 75%, transparent 100%`).
- **Applies to:** Music (playlists/carousels — core), Site, Monitor, Stream. Work B: agenda/session carousels.

### 9.8 Viewport units — `dvh` / `svh`, not `100vh` (reel 2 — hack 9)

- **What:** `100svh` = viewport with mobile browser toolbars *showing* — the page never sits behind them. `100dvh` changes as the toolbar moves and re-lays out the page each time. Use **`svh` for documents/heroes, `100dvh` for app shells with UI pinned to the bottom** (so it tracks the toolbar). `100vh` on mobile Safari is the bug both replace.
- **Why:** `100vh` on mobile Safari sizes to the viewport *without* toolbars, so content hides behind the browser chrome.
- **Implementation:**
  ```css
  body{ min-height:100svh; }
  .app-shell{ height:100dvh; } /* bottom nav / check-in kiosk shell */
  ```
  Also in the reset: `input{ font-size:max(16px, 1rem); }` (stops iOS zoom), `touch-action:manipulation` on buttons/links (removes double-tap-zoom delay), `scrollbar-gutter:stable` (no sideways shift when a modal locks scrolling). Never fix zoom with `user-scalable=no` / `maximum-scale=1`.
- **Applies to:** Work B (core — mobile check-in), Music, Site, Work A, Monitor, Stream.

### 9.9 Animate transform, not layout — and disable transitions during theme switches (reel 4 — hacks 6–7)

- **What:** animate `transform` instead of `left/top` for performance (transform is compositor-friendly; layout properties trigger reflow). Disable transitions during instant theme switching to avoid glitchy effects.
- **Why:** animating layout properties on a live dashboard drops frames exactly when the user is watching data move.
- **Implementation:**
  ```css
  /* Theme switch: add a class to <html> during the switch */
  html.theme-switching *, html.theme-switching *::before, html.theme-switching *::after{ transition:none !important; }
  ```
- **Applies to:** Work A, Monitor, Stream, Site, Music.

### 9.10 Tooltip skip delay and blurred icon swaps (reel 4 — hack 8; reel 2 — hack 7)

- **What:** skip tooltip delay after the first hover so the UI feels faster (first hover: normal delay; subsequent hovers: show immediately). For icon swaps (copy→check): scale `0.25→1` + opacity `0→1` + blur `4px→0`, ~0.3s, no bounce — a brief blur during an icon crossfade reads as more tasteful than a hard swap.
- **Why:** tooltips that always wait feel laggy once the user knows the UI; blurred swaps feel deliberate.
- **Implementation:** track "tooltip shown once" state per session; on swap, animate the icon container, not the button.
- **Applies to:** Work A, Monitor, Stream (tooltips on dense data), Site, Music.

### 9.11 Carousel rubber-banding (reel 4 — hack 10)

- **What:** add resistance when dragging past carousel ends (rubber-banding) instead of a hard stop or free overscroll.
- **Why:** rubber-banding communicates "you've reached the end" physically, without an error state.
- **Implementation:** on drag past the end, apply the drag delta multiplied by a decaying factor (e.g. `delta * 0.3` past the boundary), then spring back with a velocity spring (§9.3).
- **Applies to:** Music (playlists), Site, Work B (agenda carousels).

### 9.12 Multiply blending — remove white backgrounds (reel 2 — hack 10)

- **What:** `mix-blend-mode: multiply` removes white backgrounds from product images on non-white surfaces.
- **Why:** product/asset images with white backgrounds look broken on tinted cards; multiply makes the white transparent against the surface.
- **Implementation:** `img.product{ mix-blend-mode:multiply; }` — only where the image is on a light surface; test dark surfaces separately (multiply darkens).
- **Applies to:** Site, Work B (sponsor logos on coloured backgrounds), Kiosk (slideshow images on tinted slides).

### 9.13 Scroll-driven collapsing header — pure CSS, no JavaScript (reel 5 — Ania Kubow)

- **What:** a header that shrinks as the user scrolls, driven entirely by CSS scroll-driven animations — no JavaScript scroll listener. Set the header to `position: sticky`, define a `@keyframes collapse` rule (height `152px` → `64px`, font-size → `22px`), and apply `animation-timeline: scroll()` with `animation-range: 0 100px` instead of a duration, so scroll position itself is the animation clock: scrolling 50px collapses it halfway, scrolling back expands it.
- **Why:** collapsing headers give scrolling content more room while keeping navigation reachable, and doing it in CSS removes a whole class of bugs (scroll listeners that fire late, jank on low-end devices, state that desyncs when content loads above the fold).
- **Implementation:**
  ```css
  .page-header{
    position:sticky; top:0; height:152px;
    animation:collapse linear both;
    animation-timeline:scroll();
    animation-range:0 100px;
  }
  @keyframes collapse{
    to{ height:64px; font-size:22px; }
  }
  ```
  Collapse only height and font-size — never layout-affecting properties that shift content below (§9.9: animate transform where possible; here height is the point, so keep the range short, 100px, so the shift is brief). Keep the header's interactive controls usable at the collapsed size (targets ≥24px, §10). Provide a solid-background fallback for browsers without scroll-driven animations (Chrome/Edge support it; Safari/Firefox support is partial — check `animation-timeline` support and fall back to the full-height header, never to a JS listener unless the project already has one).
- **Applies to:** Work A (dashboard header over long tables), Work B (registration and day-of screens on mobile), Site, Music (player header over playlists). Kiosk/Monitor: skip (no scrolling).

### 9.14 Loading dots — staggered opacity (Ania Kubow reel, "Loading Dots in 4 lines of CSS" — https://www.instagram.com/reel/DFK2fD6z2OJ/)

- **What:** three `<span>` dots animated by `@keyframes loading` toggling opacity at 0% / 40% / 80% / 100%, duration 1.4s, infinite, `ease-in-out`, with negative delays to stagger the dots.
- **Why:** a loading state needs to say "working" without a spinner that implies a long wait; three dots are the lightest possible loading indicator and read instantly as "in progress".
- **Implementation:**
  ```css
  .dots span{ animation:loading 1.4s ease-in-out infinite; }
  .dots span:nth-child(2){ animation-delay:-0.2s; }
  .dots span:nth-child(3){ animation-delay:-0.4s; }
  @keyframes loading{ 0%,80%,100%{ opacity:.2; } 40%{ opacity:1; } }
  ```
  Use it for short waits (<3s) inside a widget or button; for longer waits use a skeleton (§3.5) that shows what is coming. Always include an `aria-live` status ("Loading…") for screen readers (§10).
- **Applies to:** Work A, Monitor, Stream (core — widget loading), Work B (search/check-in loading), Music. Kiosk: skip (unattended screens show last-updated state, §7.4).

### 9.15 Scroll snap + scroll padding — every stop lands clean (Ania Kubow reels, "Add padding to scrolls — `scroll-padding-left`" — https://www.instagram.com/reel/DEUvBaozBqy/ — "Scroll-snap — satisfying scrolling" — https://www.instagram.com/reel/DDpPaCIzOAO/ — "YouTube Shorts scrolling in 2 lines of CSS" — https://www.instagram.com/reel/Deh5ecKxEvI/)

- **What:** make scrollable regions land cleanly: `scroll-snap-type` on the container + `scroll-snap-align` on each child, and `scroll-padding` to offset the snap region from the container edge.
- **Why:** free-scrolling carousels and vertical feeds stop halfway between items and look broken; snap makes every stop a clean, intentional position.
- **Implementation:**
  ```css
  .scroller{ scroll-snap-type:y mandatory; overflow-y:auto; }
  .scroller > *{ scroll-snap-align:start; scroll-snap-stop:always; }
  /* Horizontal carousels: scroll-snap-type:x mandatory with scroll-snap-align:center */
  .scroller{ scroll-padding-left:10px; } /* offsets the optimal viewing region so the first item isn't flush to the edge; px, em or % allowed */
  ```
  `scroll-snap-stop: always` matters: without it, a hard flick skips multiple items (the Shorts feed uses it for exactly this reason). `scroll-snap-type` values: `x`, `y`, `block`, `inline`, `both`.
- **Applies to:** Work B (core — vertical feeds, horizontal session carousels), Kiosk (slideshow stepping), Music (playlist carousels), Site. Work A/Monitor: where horizontal scroll regions exist.

### 9.16 `:has()` — style from descendants and previous siblings (Ania Kubow reel, "Android 'nudging notifications' in pure CSS — `:has()`" — https://www.instagram.com/reel/DfHPbtSxa2q/ — plus Shorts "What is `:has()` in CSS?" and "`:has()` is taking over CSS" — https://www.youtube.com/@aniakubow/search?query=CSS)

- **What:** `:has()` is a relational pseudo-class — style an element based on what it contains or what comes after it. CSS can only select forward siblings, so `:has()` is how you target the previous one: in the reel's Android notification nudge, swiping the middle card moves it 40px while neighbours move 10px — `.n:has(+ .n:active)` targets the previous sibling, `.n:active + .n` the next.
- **Why:** it removes a whole class of JavaScript (parent/previous-sibling state tracking) — conditional styling that used to need a class toggle now lives in one selector.
- **Implementation:**
  ```css
  .card:has(.badge){ border-color:var(--accent); } /* style a card because it contains a badge */
  .n:has(+ .n:active){ transform:translateX(-10px); } /* previous sibling of the active card */
  ```
  Keep `:has()` selectors cheap: never put `:has()` on `body` or on a selector matching hundreds of elements, or every DOM change re-evaluates it. Support is universal in modern browsers (2023+); no fallback needed for current targets.
- **Applies to:** all projects (conditional styling, form validation states, card variations).

### 9.17 Scrolling marquee — announcement ticker **[title-inferred]** (Ania Kubow Short, "Create a Scrolling Marquee in CSS" — https://www.youtube.com/@aniakubow/search?query=CSS)

- **What:** a continuously scrolling ticker — text or logos translating in a loop — built with a translating `@keyframes` animation on duplicated content.
- **Why:** a marquee is the cheapest way to show a rotating announcement stream (event names, sponsor logos, next-up items) on a screen nobody interacts with.
- **Implementation:**
  ```css
  /* [title-inferred] — mechanism inferred from the title; the Short's exact code was not verified */
  .marquee{ overflow:hidden; white-space:nowrap; }
  .marquee-track{ display:inline-flex; animation:scroll 25s linear infinite; }
  @keyframes scroll{ to{ transform:translateX(-50%); } } /* content duplicated twice so -50% loops seamlessly */
  ```
  Pause on hover/focus and always respect reduced motion (§9.1) — under `prefers-reduced-motion`, show the items statically instead of scrolling. Never use a marquee for information the user must read in full (§10 — moving text is hard to read; keep it to announcements, never to instructions).
- **Applies to:** Kiosk (core — announcement ticker), Work B (day-of ticker), Site (sponsor strip). Work A/Monitor: skip — moving text in an ops UI is a distraction.

### 9.18 Gliding pill navigation — CSS Anchor Positioning (Ania Kubow reel, "Gliding pill navigation" — https://www.instagram.com/reel/DdrMjrwK7IR/)

- **What:** the "gliding pill" nav effect from AI startup sites — a soft pill background that slides between links on hover — built with the CSS Anchor Positioning API instead of JavaScript: set `anchor-name: --pill` on the hovered link, `position-anchor: --pill` on the `nav::before` pseudo-element, define its edges with `inset: anchor(top) anchor(right) anchor(bottom) anchor(left)`, and transition `inset` so the jump becomes a glide.
- **Why:** the old method needed `getBoundingClientRect` measurements plus event listeners for every link; the CSS version is less code, no measurement lag, and the pill always tracks the real link position.
- **Implementation:**
  ```css
  nav a{ anchor-name:--pill; }
  nav::before{
    content:""; position:absolute; position-anchor:--pill;
    inset:anchor(top) anchor(right) anchor(bottom) anchor(left);
    transition:inset 250ms ease;
  }
  ```
  The API has been available in every major browser since January (per the reel); provide a plain hover background as fallback for older browsers. Keep the transition ≤250ms so the glide feels responsive, not laggy.
- **Applies to:** Site (core — primary nav), Work A, Work B (top nav). Kiosk/Monitor/Music: where nav bars exist.

---

## 10. Accessibility — WCAG 2.2 AA (the floor, not the goal)

| Requirement | Value | WCAG 2.2 criterion |
|---|---|---|
| Normal text contrast | **≥4.5:1** (no rounding — 4.49 fails) | 1.4.3 AA |
| Large text contrast (≥24px, or ≥~18.7px bold) | **≥3:1** | 1.4.3 AA |
| Enhanced (AAA, target for long reading) | 7:1 / 4.5:1 | 1.4.6 AAA |
| UI components, input borders, focus rings, chart lines/icons | **≥3:1** vs adjacent colours | 1.4.11 AA |
| Target size (minimum) | **≥24×24 CSS px** (or adequately spaced) | 2.5.8 AA (new in 2.2) |
| Practical target size | **44×44pt Apple / 48×48dp Material / 48×48px web** | HIG / M3 |
| Keyboard | Everything operable, no traps, logical focus order | 2.1.1 A, 2.1.2 A, 2.4.3 A |
| Focus visible & not obscured | Always visible; never fully hidden behind sticky headers/banners | 2.4.7 AA, 2.4.11 AA (new) |
| Resize text / reflow | Text to 200% without loss; no 2D scroll at **320 CSS px** (400% zoom) | 1.4.4, 1.4.10 AA |
| Colour | Never the sole means of conveying information | 1.4.1 A |
| Errors | Identified in text; suggestion where known | 3.3.1 A, 3.3.3 AA |
| Timing | Time limits adjustable/extendable/warned | 2.2.1 A |
| Motion | Auto-play >5s pausable; interaction motion disableable | 2.2.2 A, 2.3.3 AAA |
| Dragging | Single-pointer (tap/click) alternative for any drag | 2.5.7 AA (new) |
| Forms | Visible labels, `for/id`, `aria-invalid` + `aria-describedby` on error, `aria-live` for status | 1.3.1, 3.3.x, 4.1.3 |

**Test routine (10 min/page):** Tab through everything with the mouse unplugged → check focus is always visible → check contrast on all text/background pairs *including states* (hover, focus, disabled, error) → click each label (focus must land on its field) → zoom text to 200% → pause moving content.

**Project-specific notes:**
- **Work B / Kiosk:** QR scanning must have a non-camera alternative (type the code / name search) — camera-only check-in excludes users who can't hold a phone steady. Kiosk screens must not expose the previous guest's data (§7.3).
- **Music:** mid-class use means large targets and glanceable text matter more than usual; offline use must not depend on network for core playback.
- **Work A / Monitor / Stream:** status must never be colour-only (§3.3); tables must be keyboard-navigable with visible focus on rows.

---

## 11. Common mistakes to avoid

- Ad-hoc values (13px padding, random hex) instead of a scale (§1).
- Colour-only status; red/green-only pairs; grey text below 4.5:1 (especially axis labels, placeholders, secondary text).
- Pie/donut/gauge/3D charts for precise comparison; 6-decimal numbers; numbers without target/previous-period.
- Alert on standing conditions / uncalibrated thresholds → alert fatigue → operators ignore real alerts (§3.3).
- Full-page spinner on refresh; no stale/empty/error states; no "last updated" (§3.5, §7.4).
- Placeholder-as-label; multi-column mobile forms; inputs <16px (iOS zoom); submit not disabled after tap (double-submit) (§4).
- QR = just a link at the door (fails offline); no name-lookup fallback; no backup code; single scanner (§5.2).
- Kiosk text sized for a phone; no idle reset; screen blanking on; no offline/frozen-state indication (§7).
- Animations >500ms, linear easing for UI, no `prefers-reduced-motion` guard; animating layout properties (§9).
- Same border-radius on nested elements (non-concentric corners); solid hex borders that break in dark mode; `100vh` on mobile Safari; animating height to `auto` with JS measurement instead of `interpolate-size` / grid trick (§1.5, §1.6, §9.6, §9.8).
- Frosted glass over busy content without a semi-opaque background — contrast collapses (§3.6).
- Springs on buttons/modals (bounce reads as wobble); fixed easing on dragged elements (restarts instead of bending) (§9.3).
- Raffle entries added after the draw starts; no record (unverifiable after the fact); a tool that just prints a result to a text box (§6).
- Centring long text; Title Case labels; pure black text on coloured backgrounds (§2.5, §2.6).
- Images/video without `aspect-ratio` or dimensions → layout shift on load (§1.12); images without `object-fit` → stretched faces and squashed logos (§1.11).

---

## Sources

- NN/g Dashboards (preattentive): https://www.nngroup.com/articles/dashboards-preattentive/
- NN/g Form errors: https://www.nngroup.com/articles/errors-forms-design-guidelines/
- NN/g Mobile tables: https://www.nngroup.com/articles/mobile-tables/
- NN/g Very large touchscreens: https://www.nngroup.com/articles/very-large-touchscreen-ux-design/
- Hatypo, SaaS Dashboard 12 Principles (Nov 2026): https://www.hatypo.studio/insights/saas-dashboard-design-12-principles-for-data-heavy-products
- Spaceberry, Dashboard design: https://spaceberry.foundation/en/guides/dashboard-design
- Armalo, The Operator's Dashboard: https://trust.armalo.ai/blog/the-operators-dashboard-information-density-without-alert-fatigue
- Refactoring UI (via skill summaries): https://www.awesomeskills.dev/en/skill/s0xdk-refactoring-ui-skill
- good-css (llms-full): https://good-css.com/llms-full.txt
- WCAG contrast: https://convarso.com/blog/web-accessibility-guide-wcag/ ; https://refracttools.com/blog/ui-design/wcag-contrast-ratio/
- Material Design 3 guide: https://www.floow.design/blog/material-design-3-guide
- M3 motion tokens: https://github.com/danieldevfull/material-design-3-skill/blob/HEAD/material-design-3/references/motion.md
- Velocity springs (Emil Kowalski): https://vetd.dev/lab/emil/springs
- Data tables / density: https://ramoslabs-ds.edwardramosp.workers.dev/patterns/data-tables/ ; https://uxpickle.com/designing-a-data-heavy-ui/
- Dark-mode palettes: https://adminlte.io/blog/best-admin-dashboard-color-schemes/ ; https://tableau.github.io/tableau-ai-utilities/tableau-studio-skills/tableau-agent/build-and-design/viz-planner/resources/color_accessibility
- Alert fatigue: https://simpleinventorymanagement.com/blog/inventory-alert-fatigue
- Loading states: https://www.masters.design/thoughts/loading-states-are-part-of-the-trust-model
- Forms: https://www.brandedwebdesign.com/form-design-best-practices-9-rules-that-increase-submissions/ ; https://formbeam.io/blog/mobile-first-form-design-for-static-sites
- iPad kiosk: https://www.tablethire.co.uk/make-ipad-kiosk-accessible-for-all-guests/ ; https://catsoftwareservices.com/protouch-website-touch-screen/
- QR / check-in: https://www.eventdex.com/guides/qr-codes-for-events/ ; https://www.qrmaster.net/blog/qr-code-events ; https://www.justoneevent.com/en/blog/event-check-in-qr-code/
- Signage legibility: https://imdsignage.com/articles/lobby-wayfinding-kiosk-setup-what-size-screen-you-need/ ; https://imdsignage.com/articles/digital-signage-design-tips-for-screens-people-glance-at/
- Raspberry Pi kiosk: https://calendar.norfeldt.com/guides/raspberry-pi-calendar-display/ ; https://dinkydash.co/raspberry-pi-family-calendar/
- Raffle: https://winologic.com/en/guides/how-to-present-a-prize-draw-on-stage ; https://wheelofnames.io/guides/wheel-of-names-raffle-guide ; https://www.pickertoolbox.com/for-giveaways
- Concentric radius: https://dev.to/sgbp/the-concentric-border-radius-rule-why-nested-rounded-corners-look-slightly-wrong-3hog ; https://shedsgns.me/radius
- Masked edges: https://www.itechfaqs.com/css-mask-image-syntax-gradients-svg-masks-troubleshooting-and-clip-path/
- Frosted glass / interpolate-size: https://thewebcandothat.champlinenterprises.com/ ; https://modern-css.com/ai/css-rules/ ; https://developer.chrome.com/blog/chrome-129-beta
- Instagram reels: https://www.instagram.com/reel/DfqWmHCmU9p/ (Omar Farook, Fable dashboard elevation) · https://www.instagram.com/reel/DfxOhZmyLXz/ (Charles Liu, 10 niche UI/CSS hacks) · https://www.instagram.com/reel/DgIYTG0xNrM/ (Charles Liu, 20 practical design tips) · https://www.instagram.com/reel/Df2jIVJxcTM/ (Charles Liu, 10 niche animation hacks) · https://www.instagram.com/reel/Dfzq7tSSEER/ (Charles Liu, 10 niche typography hacks)
- Ania Kubow styling-video catalogue (researched 2026-11-27): Instagram reels https://www.instagram.com/reel/DfzpzwlREZ_/ (collapsing header) · https://www.instagram.com/reel/DcwFH02NF3i/ (liquid glass) · https://www.instagram.com/reel/DeeuCXtNkjL/ (premium buttons) · https://www.instagram.com/reel/DdrMjrwK7IR/ (gliding pill nav) · https://www.instagram.com/reel/DFacTuHTKzY/ (CSS animations in 30 sec) · https://www.instagram.com/reel/DFK2fD6z2OJ/ (loading dots) · https://www.instagram.com/reel/DEkfrggzzX9/ (text-wrap pretty/balance) · https://www.instagram.com/reel/DEUvBaozBqy/ (scroll-padding) · https://www.instagram.com/reel/DDpPaCIzOAO/ (scroll-snap) · https://www.instagram.com/reel/DF5buvPTZVW/ (<bdi>) · https://www.instagram.com/reel/DEzwdC4zLfo/ and https://www.instagram.com/reel/DMsM64jzL2f/ (CSS Grid repeat(auto-fit)) · https://www.instagram.com/reel/DMNnv0wz6RF/ (layered text-shadow) · https://www.instagram.com/reel/DM79yLqzF5I/ (object-fit: cover) · https://www.instagram.com/reel/DNqarP6s6SU/ (white-space: collapse) · https://www.instagram.com/reel/DcjRd1jtRBh/ (pulsating dot) · https://www.instagram.com/reel/DbdmuhjMeK6/ (rotating glow border) · https://www.instagram.com/reel/DeR2Q1PMI1D/ (card shine) · https://www.instagram.com/reel/DfHPbtSxa2q/ (:has() nudging notifications) · https://www.instagram.com/reel/DZxfWbVM8a8/ (aspect-ratio / CLS) · https://www.instagram.com/reel/Dfhr3ySRqzw/ (Material slider) · https://www.instagram.com/reel/Dey3HmARHja/ (squishy buttons) · https://www.instagram.com/reel/Deh5ecKxEvI/ (Shorts scroll-snap) ; YouTube Shorts via channel search https://www.youtube.com/@aniakubow/search?query=CSS (squircle / superellipse(), masonry layout, background patterns, marquee, :has() — titles only, marked [title-inferred] in the guide)

- Charles Liu, `charles-unslop` skill (adapted from Damir Sokolovsky's unslop, CC BY 4.0): https://github.com/LemonFace0309/charles-skills/tree/main/skills/design/charles-unslop — install: `npx skills add LemonFace0309/charles-skills --skill charles-unslop`
