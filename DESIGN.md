---
name: NORDGRID
description: A control-room twin of the Nordic power system; each screen asks one question, leads with the finding and shows it on a lit 3D model.
colors:
  ground: "#070b10"
  ground-raised: "#0b1118"
  panel-solid: "#0e151d"
  panel-glass: "rgba(11, 17, 24, 0.82)"
  hairline: "rgba(150, 190, 220, 0.14)"
  hairline-strong: "rgba(150, 190, 220, 0.28)"
  text: "#e8eef3"
  text-secondary: "#a3b4c3"
  text-tertiary: "#93a5b5"
  charge-turquoise: "#22e1cf"
  charge-turquoise-hover: "#5cebdd"
  charge-ink: "#04211e"
  discharge-lime: "#a4e04a"
  import-amber: "#f0a43a"
  export-lilac: "#b39df5"
  solar-yellow: "#ffd27a"
  price-steel: "#8fb7d9"
  price-cheap: "#2a4056"
  price-dear: "#f0f8ff"
  price-negative: "#e25d8a"
  price-missing: "#1a2530"
  good: "#5fd6a2"
  bad: "#ff8a6b"
  window-warm: "#ffb866"
  idle-emit: "#33424f"
typography:
  display:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "clamp(1.8rem, 3.2vw, 2.9rem)"
    fontWeight: 500
    lineHeight: 1.08
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "clamp(1.35rem, 2.1vw, 1.95rem)"
    fontWeight: 500
    lineHeight: 1.18
    letterSpacing: "-0.015em"
  question:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.92rem"
    fontWeight: 400
    lineHeight: 1.45
  title:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.86rem"
    fontWeight: 500
    lineHeight: 1.45
  body:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.8rem"
    fontWeight: 400
    lineHeight: 1.45
  wordmark:
    fontFamily: "Schibsted Grotesk, system-ui, sans-serif"
    fontSize: "0.95rem"
    fontWeight: 700
    letterSpacing: "0.26em"
  figure-large:
    fontFamily: "JetBrains Mono, ui-monospace, monospace"
    fontSize: "1.7rem"
    fontWeight: 500
    lineHeight: 1
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  figure:
    fontFamily: "JetBrains Mono, ui-monospace, monospace"
    fontSize: "0.82rem"
    fontWeight: 400
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  analyst-line:
    fontFamily: "JetBrains Mono, ui-monospace, monospace"
    fontSize: "0.8rem"
    fontWeight: 400
    lineHeight: 1.55
rounded:
  tick: "2px"
  key: "3px"
  control: "4px"
  panel: "6px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  gutter: "20px"
  masthead: "46px"
components:
  button-primary:
    backgroundColor: "{colors.charge-turquoise}"
    textColor: "{colors.charge-ink}"
    rounded: "{rounded.panel}"
    padding: "10px 14px"
  button-primary-hover:
    backgroundColor: "{colors.charge-turquoise-hover}"
  button-primary-disabled:
    backgroundColor: "transparent"
    textColor: "{colors.text-tertiary}"
  tool-button:
    backgroundColor: "{colors.panel-glass}"
    textColor: "{colors.text-secondary}"
    rounded: "{rounded.panel}"
    size: "32px"
  tool-button-play:
    backgroundColor: "{colors.charge-turquoise}"
    textColor: "{colors.ground}"
    rounded: "{rounded.panel}"
    size: "40px"
  stepper-key:
    backgroundColor: "transparent"
    textColor: "{colors.text-secondary}"
    rounded: "{rounded.key}"
    size: "24px"
  instrument-panel:
    backgroundColor: "{colors.panel-glass}"
    textColor: "{colors.text}"
    rounded: "{rounded.panel}"
    padding: "16px 16px 14px"
    width: "300px"
  control-rail:
    backgroundColor: "{colors.panel-glass}"
    rounded: "{rounded.panel}"
    padding: "6px 10px"
    width: "272px"
  nav-link:
    textColor: "{colors.text-secondary}"
    rounded: "{rounded.control}"
    padding: "6px 10px"
  status-chip:
    backgroundColor: "{colors.text-secondary}"
    textColor: "{colors.ground}"
    typography: "{typography.label}"
    rounded: "{rounded.key}"
    padding: "3px 8px"
  preset-button:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "4px 9px"
  preset-button-pressed:
    textColor: "{colors.charge-turquoise}"
  overview-row:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    padding: "8px 8px 8px 0"
  input-number:
    backgroundColor: "{colors.ground-raised}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "5px 8px"
    width: "100px"
  scene-note:
    backgroundColor: "{colors.panel-glass}"
    textColor: "{colors.text}"
    rounded: "{rounded.panel}"
    padding: "4px 9px 4px 19px"
---

# Design System: NORDGRID

## Overview

**Creative North Star: "The Control-Room Twin"**

Every surface is an instrument console over a precise model. A blue-black ground (#070b10) carries real Nordic terrain and matte graphite models authored in Blender; data is not painted on but emitted as light from named parts and as particles along the conductors, each in a colour that means one thing. Smoked-glass panels with hairline borders float over the scene at the edges, and every figure is set in a mono with tabular numerals so it reads like a meter, not a marketing number.

Explore is the way in: three questions as guided experiments, each with its finding and a tag saying what kind of number it is. Every other main screen keeps its question on a quiet line and puts the finding under it as the headline (the insight strip), with the analyst detail in mono beneath. The 3D model fills the centre as the evidence; the exact figures sit in a slim instrument panel on the right, the controls in one rail bottom-left, the time scrubber bottom-centre. Density is that of a cockpit, not a dashboard: few panels, all small, the scene owns the viewport.

The system explicitly refuses the toy diorama (paper, tilt-shift, pastel low-poly) and the KPI-card dashboard. Motion belongs to data: particles along flows, rotors turning with wind output, one eased camera move per selection. Between the scales of Simulate the picture makes one continuous zoom (map, village, house). Nothing else moves on its own.

**Key Characteristics:**
- Blue-black ground with matte graphite models; light is the only saturated material.
- One meaning per flow colour, shared by the 3D scene, flat charts, legends and the flat views.
- One panel material: smoked glass, hairline border, 6px corners, 14px backdrop blur.
- Sans for words, mono tabular for figures, never the other way round.
- Question, finding, evidence: the insight strip first, the model second, exact figures and tables on demand.
- The kind of number is always named: Replay, Simulation, Forecast, and "Demo data" when it is synthetic.

## Colors

A near-black cool ground and a steel-blue text family, against which five emitted data colours and a steel-blue price ramp do all the talking.

### Primary
- **Charge Turquoise** (charge-turquoise): energy going into the battery in the scene, the battery LED while charging, the charge window on the scrubber track. In the chrome it is also the action accent: the primary button, the play button, the focus ring, the selected zone label, the pressed toggle, the emphasised figures in a finding, and the scenario line and outline that show what your change does. Hover lifts to charge-turquoise-hover; text on it is the deep charge-ink.

### Secondary (the flow colours)
- **Discharge Lime** (discharge-lime): the battery feeding the home; the "use it" window on the scrubber track and the battery LED while discharging.
- **Import Amber** (import-amber): power bought from the grid, and power flowing into Finland on the market map.
- **Export Lilac** (export-lilac): power sold to the grid, power flowing out of Finland, and hours where the buy price is negative on the price ring.
- **Solar Yellow** (solar-yellow): PV generation, the sun orb and the PV panel glow.

### Tertiary (price as light)
- **Price Steel ramp**: price is luminance on one steel-blue ramp, never a hue. On the 3D map it tints the ground, the 100 m contours and the zone outline together. Stops: 0 €/MWh at price-cheap, 60 at rgb(92,138,178), 120 at rgb(168,204,232), 200 and above at price-dear; dim is cheap, bright is dear. Negative prices are price-negative pink; a missing price is price-missing. One function (`priceFill`) feeds the 3D zones, the flat map and the legend. price-steel is the legend swatch and the price bars on the dial key.

### Neutral
- **Instrument Ground** (ground): page, canvas background and scene fog.
- **Raised Ground** (ground-raised): the house scene's floor and inputs.
- **Solid Panel** (panel-solid): the flat table views and sticky table heads, where blur would hurt legibility.
- **Smoked Glass** (panel-glass): every floating panel.
- **Hairline** / **Hairline Strong**: panel borders and dividers / control borders, axes and hover borders.
- **Text** / **Text Secondary** / **Text Tertiary**: values and headlines / labels and running text / units, captions, fine print.
- **Good** / **Bad**: savings and losses, verdict flags, badges, bad news inside a finding ("doesn't earn its keep", "runs short of power").
- **Window Warm** (window-warm): lit house windows, strength tracking household load.
- **Idle Emit** (idle-emit): an `Emit_*` part with nothing flowing.

### Named Rules
**The One Meaning Rule.** In the scene, the charts and their legends, turquoise is charge, lime is discharge or use, amber is import, lilac is export, yellow is solar. A flow colour never decorates and never stands for a second quantity.

**The Price Is Light Rule.** Price is drawn only as brightness on the steel-blue ramp, with pink for negative. It never borrows a flow hue. The one exception is a scenario price, drawn in turquoise beside the unchanged one because it marks your change.

**The Dark Ground Rule.** Saturation lives in emitted light only. Surfaces, models and panels stay in the graphite and blue-black family.

## Typography

**Display Font:** Schibsted Grotesk (with system-ui, sans-serif), weights 400, 500 and 700
**Body Font:** Schibsted Grotesk
**Label/Mono Font:** JetBrains Mono (with ui-monospace, monospace), weights 400 and 500, tabular numerals

**Character:** A sober news grotesk for the sentence that states the decision, and an engineering mono for every number that proves it. The pairing reads as an operator console with a plain-spoken caption.

### Hierarchy
- **Display** (500, clamp(1.8rem, 3.2vw, 2.9rem), 1.08, -0.025em, balanced): the Explore headline only, with a 1.02rem text-secondary lede at 54ch. The shared-link headline is smaller (clamp(1.35rem, 3vw, 1.85rem), max 26ch); sheet titles are 1.35rem.
- **Headline** (500, clamp(1.35rem, 2.1vw, 1.95rem), 1.18, -0.015em, balanced): the finding, set as the screen's h1; 1.1rem on phones. Emphasised spans are not italic, they take charge-turquoise (or bad).
- **Question** (400, 0.92rem, text-secondary; 0.85rem on phones): the sentence the screen answers, 6px above the finding. It stays put while the finding changes. Sentence case, never a tracked label.
- **Title** (500, 0.86-0.95rem): panel and sheet section heads, in text-secondary inside panels.
- **Body** (400, 16px root, 1.45): running text; briefs run at 1.6 line height and 70ch.
- **Label** (400, 0.8rem = 12.8px): stepper labels, captions, units, fine print, dial keys.
- **Wordmark** (700, 0.95rem, 0.26em tracking): NORDGRID in the masthead and on the shared link; 0.18em on phones.
- **Figures** (JetBrains Mono, tabular, -0.01em): the scrubber time at 1.7rem/500, panel totals at 1.15rem/500, ledger values at 0.82rem, the analyst line under the insight at 0.8rem/1.55 with middle-dot separators, and all 3D tags and axis ticks at 12px.

### Named Rules
**The Twelve Pixel Floor.** No text renders below 12px: the smallest interface role is 0.8rem (12.8px) on the 16px root, and 3D notes, tags and SVG ticks are set at 12px.

**The Mono Figures Rule.** Any number a visitor might compare (prices, kWh, euros, times, ticks) is JetBrains Mono with tabular numerals; its unit drops back to the sans in text-tertiary.

## Layout

The scene is full-bleed and fixed; instruments float over it in fixed positions with a 20px edge gutter. Investment is a full-screen dialog without the masthead. A 46px blurred masthead runs across the top (wordmark, navigation, status chip). The insight strip sits top-left (62px down, max 420-430px wide on Market and Household), the view tools top-right, the instrument panel right (300px wide, 102px down), the control rail bottom-left (272px), the time scrubber bottom-centre (420px) and the colophon bottom-right. Spacing inside panels steps 4, 8, 12, 16px; ledgers are a two-column grid with 7px by 12px gaps.

Explore is the one text-led screen: a column on the left holds the headline and the hairline-separated experiments; the market map fades in behind it from 40% as an unlabelled, non-interactive backdrop.

Breakpoints, as shipped:
- **Above 1180px:** the full console as described.
- **961-1180px (laptop windows, tablets):** the colophon hides, panels narrow to 268px, the rail to 260px, and the scrubber stretches between 300px insets.
- **640-960px (compact laptop windows):** a two-column grid: insight and view tools, then the scene (height from the viewport) with a 244px panel beside it and the scrubber docked under the scene. The rail follows in two columns. The status chip stays in the masthead without "Not live". On Explore the map becomes a band above the text.
- **Below 640px (phones):** one scrolling column: sticky masthead whose links scroll sideways, the status chip on its own line, the insight, view tools, the scene (38vh, 32vh on Household, min 240px), the scrubber directly under the scene, then the panel, the single-column rail and the colophon. The analyst line and the map's flow tags hide; the Market panel lists the flows. Household sets its view tools beside the status chip and drops the scrubber legend. Explore shows the map, then the text.

**The Decision First Rule.** On Market, Household, Forecast and Investment, at every width, the question and its finding come before the model, and the figures after it. On phones the scrubber stays attached to the scene it moves.

## Elevation & Depth

Depth comes from the 3D scene itself (lighting, hillshaded terrain, fog in the house and battery scenes, a fading grid floor) and from translucency, not from stacked cards. Floating chrome is smoked glass with a 14px backdrop blur and 1.15 saturation; elevation shadows are rare, soft and black.

### Shadow Vocabulary
- **Panel lift** (`box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45)`): the instrument panel and the shared-link postcard.
- **Sheet lift** (`box-shadow: 0 24px 48px rgba(0, 0, 0, 0.55)`): modal sheets over a rgba(4, 7, 10, 0.7) scrim.
- **Note glow** (`box-shadow: 0 0 8px <tone>`): the status dot on a 3D note, in the flow colour it reports.

### Named Rules
**The Light Is Data Rule.** Glow appears only where data is: emissive `Emit_*` parts, flow particles, price-lit terrain, note dots. Two exceptions, both named as illustration: the town lights and floodlights on the map and the town behind the village.

## Shapes

Small, precise corners: 6px on panels and primary buttons, 4px on nav links, inputs, preset buttons and notices, 3px on stepper keys, status chips and tags, 2px on ticks and track bars. Notes collapse to a 16px circle on narrow screens. Borders are 1px hairlines; selection is a border recolour (to charge-turquoise or a 35% turquoise inset), never a thicker stroke. The 3D models carry real bevels, frames and seams; the flat chrome stays rectilinear.

## Components

### Buttons
- **Shape:** 6px corners.
- **Primary (verdict / solve):** full-width charge-turquoise with charge-ink text, 700 weight, 0.9rem, 10px 14px padding; hover to charge-turquoise-hover over 160ms cubic-bezier(0.16, 1, 0.3, 1). Disabled turns transparent with a hairline-strong border and text-tertiary label.
- **Tool button:** a 32px square of smoked glass with a 15-16px Lucide stroke icon in text-secondary; hover brightens text and border; pressed shows turquoise icon and a 50% turquoise border. The wide variant carries a 0.84rem label. The play button is the 40px filled turquoise variant.
- **Link button:** turquoise underlined text with a 40% turquoise underline at 3px offset.

### Control Rail (signature)
One glass strip bottom-left holding every input as a row: a 14px Lucide icon and 0.8rem label, the value in mono at 0.9rem with its unit in the sans, and a pair of 24px outlined stepper keys (3px corners) whose border turns turquoise on hover. Rows are separated by hairlines. Segmented choices use the same keys, the selected one filled in text colour. Secondary settings (power, reserve and heating on Household; transfer on Market) sit behind one "More settings" disclosure with the same rotating chevron as the panel. The rail never holds more than one strip; it goes two-column then single-column on narrow screens.

### Scenario Presets
On Market, a "What if?" row in the rail offers one-click scenarios (Calm day, Lose 1,600 MW nuclear, Cold snap, Twice the wind) as outlined 4px buttons that wrap; the active one takes a turquoise border and text, and a reset button returns to the unchanged day. Running one replaces the finding with the modelled price change and what it costs the visitor's own house. The panel lists the house's cost before and after, without and with its battery, above a chart with the unchanged model dashed in text-tertiary and the scenario solid in turquoise. If the model runs short of power, the household cost is withheld and the reason given. When grid data for a day is incomplete, the buttons are disabled and the rail says why.

### Insight Strip (signature)
A non-interactive header top-left: the screen's question in text-secondary, the finding as the h1 with its key figures emphasised in turquoise, and below it one mono analyst line of facts joined by middle dots (price range, kWh cycled, binding limits). The finding is announced politely to screen readers when it changes, and its hours are also marked on the scrubber track.

### Instrument Panel
A 300px glass panel right with a title in text-secondary, a fine-print subtitle, a two-column ledger (labels sans, values mono right-aligned, good/bad tinted), a total row between hairlines, and a disclosure for alternatives with a chevron that rotates 90 degrees. The Household panel goes to 50% opacity while results are stale. A missing value reads "no data" ("no price" on a zone label, a dash in the large price figure), never zero.

### Time Scrubber
A glass bar bottom-centre: play, previous, a draggable clock face (mono time 1.7rem plus interval and price), next, then a 10px track with a 2px white "now" mark, and a dial key of 8 by 3px swatches. The track marks what the finding is about: charge window in turquoise and use window in lime on Household, hours split from SE1 in faint price-steel with the widest in white on Market, the peak hour in white on Forecast (which has no play button).

### Navigation
The masthead lists Explore, Simulate and Research, text-secondary at 0.86rem with 6px 10px padding and 4px corners; hover adds a 3.5% white raise; the current page takes a 10% turquoise fill with a 35% turquoise inset ring. Under it, Simulate has the scale bar: Market, Community and Household on one line, then the experiment being carried (its name, what was changed, the day, its ID, the way back to the day as it was, and the way on to the next scale). Investment opens as a dialog over Household. The 3D/flat toggle lives in the view tools, not here.

### Status Chip
One status, not a switch: a hairline-bordered group at the right of the masthead (its own line on phones) naming what kind of numbers are on screen. The current one, filled in text-secondary with ground text, is Replay, Simulation, Forecast or Forecast replay; "Not live" follows in text-tertiary. "Demo data" comes first when the server runs on synthetic data. Each carries a title that explains it. Investment covers the masthead, so it repeats the status as a small tag after its question.

### Experiment Rows
A plain list, not cards: hairlines between rows, the question at 500 weight, what it lets you do, the finding at 0.88rem with its kind (Simulated, Forecast, Synthetic, Published), and an arrow at the right. The whole row is the link; hover turns the question and arrow turquoise and moves the arrow 6px.

### Village (signature)
A neighbourhood on a small island: each home on its plot, the shared equipment on the square, a town across the water. Neighbours are painted in Nordic house colours; your own house keeps the dark cladding of the household view and always stands on the same plot, seen from the same side. Only cables, windows of the homes, panels, battery columns and labels carry data. Scenery (gardens, trees, lamps, sauna, town) is muted and hazy so that it never competes with them. The tilt-shift blur is allowed here only.

### Dialogs
The market brief is a glass sheet (max 880px) over a scrim; Investment fills the screen. Both behave the same: focus moves into the dialog, Tab stays inside, Escape closes it, and focus returns to what opened it.

### Inputs / Fields
Number inputs are 100px wide, ground-raised with a hairline-strong border, 4px corners and mono text. Focus everywhere is a 2px turquoise outline at 2px offset; the caret, selection tint and native accent are turquoise.

### Scene Notes
Glass callouts anchored to model parts by a thin leader line: 12px text, a 6px status dot glowing in the flow colour it reports, a mono detail line. Clickable notes select their part; on narrow screens unselected notes collapse to dots. Tags along flows and price tags are small near-opaque ground chips with mono 12px figures.

### Market Map (signature)
One continuous landscape of the Nordics from NOAA ETOPO 2022: measured heights drawn 35 times taller than true scale (the legend says so), hillshaded in graphite. Each bidding zone is lit by its price through `priceFill`, on the ground, on contours every 100 m and along its outline. Countries outside the model and zones without a price stay dark. Particle streams run along the interconnectors, more particles for more megawatts, amber into Finland and lilac out. Generation models are sized and lit by output, not to scale; an hour without generation data shows none. A scenario adds a turquoise outline floating above Finland. Clicking a zone or its label frames it with one eased camera move. The ground is kept dark at every hour, so its brightness only ever means price. Over it, Finland's towns and roads shine faintly as seen from orbit, in the same warm yellow as the village windows, with weaker lights across the borders: an illustration (rough population, made-up scatter), always named as one, stronger after dark. Small floodlights at the foot of every power station wash its walls in the same yellow, equally at any output, so only the coloured parts speak of megawatts. The flat map uses the same outlines, colours and figures. Coastlines are measured; land borders are simplified, and the flat map says so.

### Twin Models (Blender)
All models are own work, built procedurally by `tools/blender/build_models.py` and exported as glTF to `public/models/twin/`. Base materials are matte: Twin_Graphite, Twin_GraphiteDark, Twin_Concrete, Twin_Metal, Twin_Glass, Twin_PV, Twin_Frame. Data is never baked: any part that lights up carries a stable name (`battery_led`, `pv_*`, `window_light_*`, `rotor`) and an `Emit_*` material (Emit_Data, Emit_Window), and the web app sets its emissive colour and strength from solver or market data at runtime (idle at idle-emit, active at intensity up to about 2.4).

## Do's and Don'ts

### Do:
- **Do** open each question screen with its question, then a finding taken from the data on screen, with the analyst facts in mono beneath it.
- **Do** name the kind of number (Replay, Simulation, Forecast) on every screen, and flag "Demo data" whenever it is synthetic.
- **Do** write "no data" for a missing value and leave its model or flow out of the scene.
- **Do** keep each flow colour to its one meaning across scene, chart, legend and table: turquoise charge, lime discharge/use, amber import, lilac export, yellow solar.
- **Do** draw price as brightness on the steel-blue ramp through `priceFill`, with pink for negative prices.
- **Do** set every comparable figure in JetBrains Mono with tabular numerals, and keep all text at 12px or above.
- **Do** build floating chrome from the one glass material: panel-glass, 1px hairline, 6px corners, 14px blur.
- **Do** author new models in Blender with matte Twin_* materials and name every data-driven part with an `Emit_*` material so the app can light it.
- **Do** stop every self-running motion (particles, dashes, rotors, transitions) under prefers-reduced-motion, and keep a flat view (table, map or chart) for each interactive scene.
- **Do** give every dialog the shared keyboard behaviour: focus in, Tab contained, Escape closes, focus returned.

### Don't:
- **Don't** build the toy diorama: no paper textures, pastel low-poly or cutout scenery. Scenery and tilt-shift belong to the village alone.
- **Don't** build a KPI-card dashboard: the scene owns the viewport and the figures live in one slim panel.
- **Don't** colour price with a flow hue, or use a flow colour as decoration.
- **Don't** bake data colours into model textures; light them at runtime through `Emit_*` materials.
- **Don't** show a missing value as zero, or draw invented terrain: heights come from the elevation data and their exaggeration is stated.
- **Don't** animate anything that is not data, beyond one eased camera move per selection and the zoom between scales.
