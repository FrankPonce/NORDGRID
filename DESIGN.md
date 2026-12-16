---
name: NORDGRID
description: A Nordic maquette on a night table that shows what a home battery would have done on a real price day.
colors:
  night: "#08121D"
  navy: "#0D1B2A"
  plinth: "#13263A"
  roof: "#1F2D3D"
  forest: "#1E4A38"
  moss: "#4F7A5A"
  snow: "#EEF2F3"
  ivory: "#F2ECDC"
  ivory-muted: "#C9C2B0"
  ivory-faint: "#8F9AA8"
  hairline: "rgba(242, 236, 220, 0.16)"
  paper: "#F4EFE2"
  ink: "#12202F"
  ink-muted: "#4B5868"
  turquoise: "#22E1CF"
  turquoise-ink: "#0B7D73"
  teal: "#0E8F84"
  amber: "#F0A43A"
  lilac: "#B39DF5"
  sun: "#FFD27A"
  moon: "#C9D6E8"
  slate: "#55667A"
typography:
  display:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1.9rem"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "-0.02em"
    fontFeature: "tnum"
  headline:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1.6rem"
    fontWeight: 700
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1.05rem"
    fontWeight: 700
    letterSpacing: "-0.01em"
  wordmark:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1.05rem"
    fontWeight: 700
    letterSpacing: "0.32em"
  body:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.45
  figure:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "1.12rem"
    fontWeight: 700
    lineHeight: 1.1
    fontFeature: "tnum"
  label:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.68rem"
    fontWeight: 400
  fine:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.7rem"
    fontWeight: 400
rounded:
  paper: "3px"
  sheet: "4px"
  key: "5px"
  token: "6px"
  action: "8px"
  verdict: "10px"
  alert: "12px"
  panel: "14px"
  clock: "18px"
  round: "50%"
spacing:
  xs: "6px"
  sm: "10px"
  md: "16px"
  paper: "22px"
  edge: "24px"
  sheet: "26px 30px"
components:
  verdict-button:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    typography: "{typography.title}"
    rounded: "{rounded.verdict}"
    padding: "11px 14px"
  solve-button:
    backgroundColor: "{colors.turquoise}"
    textColor: "{colors.ink}"
    rounded: "{rounded.action}"
    padding: "9px"
  round-token:
    backgroundColor: "rgba(8, 18, 29, 0.35)"
    textColor: "{colors.ivory}"
    rounded: "{rounded.round}"
    size: "30px"
  round-token-primary:
    backgroundColor: "{colors.ivory}"
    textColor: "{colors.ink}"
    rounded: "{rounded.round}"
    size: "40px"
  part-token:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.token}"
    padding: "8px 6px 6px"
  receipt:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.paper}"
    padding: "22px 22px 30px"
    width: "300px"
  model-tag:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.paper}"
    padding: "4px 9px 4px 20px"
  clock:
    backgroundColor: "rgba(8, 18, 29, 0.62)"
    textColor: "{colors.ivory}"
    rounded: "{rounded.clock}"
    padding: "10px 16px 8px"
    width: "400px"
  number-field:
    backgroundColor: "#FFFFFF"
    textColor: "{colors.ink}"
    rounded: "{rounded.action}"
    padding: "5px 8px"
    width: "100px"
---

# Design System: NORDGRID

## Overview

**Creative North Star: "The Maquette on the Night Table"**

NORDGRID is an architect's model you turn through a day, not a dashboard you read. A round island (snow in winter, moss in summer) sits on a navy plinth in a dark room. Around its rim stand 96 price bars, one per quarter-hour, with engraved hour numerals, so the rim works as a clock dial. A small sun on that dial is the scene's light source: drag it round and the house relights and every energy flow moves. Tilt-shift blur and a vignette (in the post-processing chain) make the camera read as a close-up of a real tabletop model. The low-poly house, spruce, birch, log pile and fence are geometric and quiet. The house and rim are procedural; the scenery is Polyfork CC BY 4.0 meshes, credited on screen.

Everything the visitor handles is a paper object lying on that table. The receipt is pinned top-right with a turquoise pin and has a torn edge. Part tokens sit in a tray bottom-left. Model tags are attached to the model by thin leader lines. Paper is the only light surface in the system and it is ivory, never white. The UI floats over the scene with no sidebar and no card grid. Density is low: numbers are few, set large and tabular, and each one is labelled with what it is (simulated, published, synthetic).

Motion is restrained. Flows are particles along leader paths whose density follows kW. A scrub causes one relight. Nothing else moves on its own, and reduced motion removes all transitions.

**Key Characteristics:**
- Navy night room, ivory paper objects, turquoise as the one live accent.
- Colour carries energy meaning: turquoise and teal for battery, amber for import, lilac for export, sun yellow for solar.
- The price dial is the time control and the legend. The sun marker is the light.
- Tabular figures wherever a number can change.
- Tilt-shift and vignette give the miniature its depth of field.
- One face, Schibsted Grotesk, at three weights (400, 500, 700).

## Colors

A dark, cool table with warm paper on it, and a small set of saturated energy colours that each mean exactly one thing.

### Primary
- **Electric Turquoise** (`turquoise`): stored energy and the interface's live accent. Charging rim bars, the battery cabinet glow, the battery flow, the receipt pin, the active nav underline, focus rings, selection, caret, the Solve button. On paper it becomes **Deep Turquoise Ink** (`turquoise-ink`), because bright turquoise fails contrast on ivory. That is why the receipt's Saved figure and the "pays back" dot use the ink.
- **Discharge Teal** (`teal`): discharging rim bars and their legend swatch. Discharge bars also carry an ivory cap, so charge and discharge are told apart by shape as well as hue.

### Secondary
- **Import Amber** (`amber`): grid import flow, grid tag dot and the alert border. Nothing decorative uses it.
- **Export Lilac** (`lilac`): grid export flow and negative-price rim bars.
- **Sun Yellow** (`sun`): the daytime sun marker, its point light, the solar flow and the panel emissive. At night the marker becomes **Moonlight** (`moon`).

### Tertiary
- **Forest** (`forest`): spruce and pine foliage. **Moss** (`moss`): the summer island top. **Snow** (`snow`): the winter island top and roof snow. These belong to the model only and never appear in the HTML chrome.

### Neutral
- **Night** (`night`): the room. Page background, the scene's clear colour and fog.
- **Deep Navy** (`navy`): the 2D mode background and the hemisphere ground light.
- **Plinth** (`plinth`): the island's edge, and sticky table headers in 2D mode.
- **Roof Navy** (`roof`): house roof and door.
- **Ivory** (`ivory`): text on the night table, model walls, the active rim bar, the primary round token.
- **Muted Ivory** (`ivory-muted`) and **Faint Ivory** (`ivory-faint`): secondary text on dark (nav links, clock sub-line, colophon, dial key).
- **Hairline** (`hairline`): 16% ivory borders on dark glass (clock, 2D panels, 2D table rules).
- **Paper** (`paper`): every paper object: receipt, tokens, tags, alert, sheets.
- **Ink** (`ink`) and **Muted Ink** (`ink-muted`): text on paper, and the verdict button fill.
- **Slate** (`slate`): idle rim bars and idle flow paths.

### Named Rules
**The One Meaning Rule.** Amber, lilac, sun yellow, turquoise and teal each stand for one energy flow. Never use them for decoration, branding or generic status. Amber on the alert border is the single exception and still reads as "grid".

**The Ink-On-Paper Rule.** When an accent has to sit on paper, use its ink form (`turquoise-ink`). Bright turquoise stays on the dark table.

**The Pinned Palette Rule.** Navy, forest, ivory and turquoise are pinned by the product spec. Do not substitute near-neighbours.

## Typography

**Display Font:** Schibsted Grotesk (with system-ui, sans-serif)
**Body Font:** Schibsted Grotesk
**Label/Mono Font:** Schibsted Grotesk with tabular numerals (no mono face)

**Character:** One Nordic newspaper grotesk does everything. Hierarchy comes from weight and size alone. Large figures are tight and bold. The wordmark is the only tracked-out setting.

### Hierarchy
- **Display** (700, 1.9rem, line-height 1, -0.02em, tabular): the two big numbers, the clock time and the receipt's Saved total.
- **Headline** (700, 1.6rem, -0.02em): paper sheet titles (investment verdict, forecast lab).
- **Title** (700, 1.05rem, -0.01em): the receipt's date heading, 2D panel headings, and the verdict button label.
- **Wordmark** (700, 1.05rem, 0.32em tracking, uppercase): NORDGRID in the masthead. Used only for the name.
- **Body** (400, 15px root, line-height 1.45): receipt lines (0.9rem), sheet copy at a 62–70ch measure.
- **Figure** (700, 1.12rem, tabular): part-token values. Units sit after the value in small 500 type in muted ink.
- **Label** (400, 0.68rem): part-token names and the dial key.
- **Fine** (400, 0.7–0.76rem, muted): provenance lines ("Simulated. Synthetic household, real published prices…") and the colophon.
- **Rim numerals** (600, canvas-rendered at 78% ivory): hour marks engraved on the dial.

### Named Rules
**The Tabular Figures Rule.** Any number that changes with the scrub or the solve is set with `font-variant-numeric: tabular-nums`, so figures do not jitter.

**The Weight-Only Hierarchy Rule.** Use 400, 500 and 700 for hierarchy. No second face and no italics.

## Layout

The scene fills the viewport (`position: fixed; inset: 0`). The HTML chrome floats on top in the corners, 24px in from the edges, so the island keeps the middle:
- Top-left: wordmark, nav and data-mode line, baseline-aligned in a 28px-gap row.
- Top-right: view tools (reset camera, Table), with the receipt pinned under them at 300px wide.
- Bottom-left: the parts tray, a 4-column grid 372px wide with 10px gaps.
- Bottom-centre: the clock, 400px wide.
- Bottom-right: the colophon with model credits.

Responsive behaviour:
- **Under 1100px:** the tray becomes 2 columns (196px), the receipt narrows to 272px, the clock stretches between them, and the data-mode line is hidden.
- **Short viewports (≤760px tall):** the receipt drops its sub-line, "now" line and fine print.
- **Under 760px:** the layout turns into a scroll. The scene takes 50vh, then the receipt (unrotated), then a 3-column tray, then a sticky clock at 10px from the bottom, then the colophon. Nav links are hidden, and model tags collapse to tone dots until selected.

2D table mode puts the same data on a navy background, in a panel column between the tray and receipt zones.

## Elevation & Depth

Depth is physical. Light comes from the sun marker in the scene. Tilt-shift blur and a vignette supply the camera's depth of field. Each paper object casts a soft, dark, downward drop shadow, like a card lying on the table under a lamp. The dark glass controls (clock, 2D panels) have no shadow. They are translucent night with a hairline border.

### Shadow Vocabulary
- **Pinned sheet** (`filter: drop-shadow(0 16px 22px rgba(0,0,0,0.45))`): the receipt. It uses a filter, so the torn edge casts its shadow too.
- **Table object** (`box-shadow: 0 6px 10px rgba(0,0,0,0.45), 0 1px 0 rgba(255,255,255,0.6) inset`): part tokens. The inset top highlight shows the paper's thickness.
- **Raised action** (`box-shadow: 0 6px 12px rgba(0,0,0,0.4)`): the Solve button.
- **Tag** (`box-shadow: 0 4px 8px rgba(0,0,0,0.4)`): model tags.
- **Lifted document** (`box-shadow: 0 24px 48px rgba(0,0,0,0.5)`): modal paper sheets over a 60% night scrim.

### Named Rules
**The Lamp Above Rule.** Shadows always fall straight down, are soft, and are dark navy-black. No coloured glows on paper and no hard offset shadows.

**The Paper Lies Slightly Askew Rule.** Paper on the table is rotated a little: receipt +0.6deg, alternating tokens -0.8deg and +0.9deg. Controls and sheets stay square. Remove the rotation on the stacked mobile layout.

## Shapes

Paper has nearly square corners (3–6px). Controls you press are rounder (8–10px). Dark glass is the softest (14–18px). Round tokens are full circles. The receipt has a straight top and a torn sawtooth bottom (12px wide by 8px deep teeth, drawn in paper colour). Model tags carry a 7px tone dot at the left that shows which flow is live. Rim bars are thin boxes standing on the plinth, and the selected bar is wider and ivory.

## Components

### Buttons
- **Verdict button (primary on paper):** full-width ink slab on the receipt, paper text, 700, left-aligned with balanced wrap (`rounded.verdict`). Hover lightens it to a deeper navy. Disabled drops to 60% opacity. This is the main action, and it always lives on the receipt.
- **Solve button (primary on table):** turquoise fill with ink text and 700 weight, spanning the tray (`rounded.action`), with the raised-action shadow. Disabled it becomes dull blue-slate with muted ivory text.
- **Round token (icon control on dark):** a 30px circle with a 30% ivory border on 35% night glass. Hover fills it to 12% ivory and makes the border solid ivory. The **primary** variant (play/pause) is a 40px solid ivory disc with ink icon. The **wide** variant is a pill with a label (Table, reset). On paper sheets the round token turns into an ink outline.
- **Focus:** a 2px turquoise outline with 2px offset on every control.

### Part Tokens (signature)
Paper tiles in the tray. Each has a small label, a bold tabular value with a small unit, and a pair of 24×22 ink-outline step keys (`rounded.key`) with minus/plus or chevrons. Day and heating use chevrons. The day value also opens the native date picker. Tokens have the table-object shadow and the askew rotation.

### Receipt (signature)
Pinned paper (`receipt`): date title, muted provenance line, a two-column definition list (label left in muted ink, figure right), and a Saved total between dashed ink rules (1.5px, 35% ink) with the display figure in turquoise ink. Below that: a disclosure for alternative strategies (the chevron rotates 90deg), a "now" line, the verdict button and fine print. While the parts are being re-solved, the receipt fades to 55% so the old figures read as stale.

### Model Tags (signature)
Small paper labels in world space (`model-tag`), joined to their object by a 1px ivory leader line (70% opacity) that ends in a small sphere. A bold first line names the reading and a muted second line adds context. The tone dot takes the live flow's colour, or faint ivory when idle. Clickable tags turn white on hover. On narrow screens unselected tags shrink to an 18px dot.

### Clock
Dark glass bar (`clock`): primary round token, previous step, the clock face (display time and sub-line, scrubbable with ew-resize and arrow keys as an ARIA slider), next step, and a legend row whose swatches use the same shape as the rim bars (bar, charge, discharge with ivory cap).

### Price Dial and Sun Marker (signature, in scene)
96 bars around the island. Height shows the all-in buy price. Colour shows battery action (turquoise for charge, teal with ivory cap for discharge, lilac for a negative price, slate otherwise). The current quarter-hour is a wider ivory bar. The sun or moon orb above the current bar is the scene's point light and hangs from a dashed ivory plumb line. Dragging the rim scrubs the day.

### Navigation
A text row in muted ivory. The current page is full ivory with a 2px turquoise underline at a 6px offset. Unavailable pages sit at 45% opacity with a help cursor. The data-mode line (Live / Forecast / Simulation) is 0.8rem faint ivory, and the active mode is turquoise 500.

### Sheets and Fields
Modal paper documents up to 880px wide. Tables use 1px 14% ink rules, muted 0.78rem headers and tabular figures. Number inputs are white with a 30% ink border and `rounded.action`. Verdict rows start with a status mark: a filled turquoise-ink dot for "pays back" and an amber-brown ring for "does not". Shape differs as well as colour.

### Alert
Paper card with a 2px amber border (`rounded.alert`), centred near the top.

## Do's and Don'ts

### Do:
- **Do** put every control on a paper object or a dark-glass bar over the scene, anchored to a corner 24px from the edge.
- **Do** use the flow colours only for their flows: turquoise for charge, teal with ivory cap for discharge, amber for import, lilac for export, sun yellow for solar.
- **Do** switch to `turquoise-ink` when turquoise has to sit on paper.
- **Do** set changing numbers in tabular figures and label each one's provenance in fine print.
- **Do** pair every colour signal with a shape (discharge cap, verdict dot vs ring, tag dot plus text).
- **Do** keep the soft downward shadows on paper and leave dark glass unshadowed.
- **Do** keep the 2D table view and keyboard path equivalent to every scene interaction.

### Don't:
- **Don't** add a permanent sidebar, KPI card grid or chart strip over the canvas.
- **Don't** use pure white for paper. Paper is `paper`. White is only for input wells and the hover lift on tags.
- **Don't** add a second typeface, italics or tracked-out labels. Wide tracking belongs to the wordmark alone.
- **Don't** let anything animate by itself beyond the energy flow particles and the one relight per scrub.
- **Don't** put bright turquoise text on paper.
