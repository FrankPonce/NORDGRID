# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Two audiences, equally weighted (confirmed 2026-12-16):
- **Installer or battery retailer with a homeowner**: a guided sales conversation on a laptop or tablet, where the
  answer to "should this house buy a battery?" must be legible at a glance and trustworthy.
- **Homeowner exploring alone**: self-serve on the web, often on a phone, deciding whether a battery (or a different
  size) makes sense for their house.
Secondary: personal AI agents and developers who call the same functions through MCP/REST without a browser.

## Product Purpose
NORDGRID shows what a home battery would actually have done for a specific Finnish house, interval by interval,
on real published day-ahead prices, and answers honestly whether it pays back. Success is a better purchase
decision (including "don't buy"), not time spent looking at charts.

## Positioning
NORDGRID sells the answer to "why should you buy a battery?", not a dashboard. Its mechanism: a deterministic,
constraint-checked optimiser drives an explorable miniature of the house, so every flow and every euro on screen
is a projection of the solved schedule, with the negative cases shown as plainly as the positive ones. People and
agents get identical numbers.

## Operating Context
Finland first (Europe/Helsinki time, 15-minute day-ahead market, Finnish tariff structure). Used in a sales
meeting, at home, or by an agent. Prices are published day-ahead auction results; household load is synthetic
unless the user uploads a CSV.

## Capabilities and Constraints
- Home surface: 3D household twin, timeline, asset inspector, accessible 2D equivalent, investment comparison,
  forecast benchmark (Lab). Market and Community surfaces are later phases.
- Advisory only: no device control. Savings are always labelled simulated.
- Scene assets: Polyfork free GLBs under CC BY 4.0 with credits; house, solar array and battery are hand-built
  because they are driven by solver data (confirmed 2026-12-16). threejsassets.com files cannot be committed.
- Price data source currently licensed for private/internal use only; public real-price deployment is blocked.
- Undecided: white-labelling for installers (NORDGRID brand only for now), pricing, hosting, auth provider.

## Brand Commitments
- Name: NORDGRID. One identity for now (confirmed 2026-12-16).
- Spec-pinned art direction: Nordic miniature diorama; stylised low-poly Scandinavian architecture; soft ambient
  light; restrained motion. Palette pinned by the master spec: deep navy, forest green, warm ivory, electric
  turquoise, with accessible semantic colours for import/export and charging/discharging. Reference principles:
  Monument Valley (geometric clarity), Townscaper (tactile miniature), Mini Motorways (readable network motion),
  Tesla Energy (intuitive flows) — inspiration, not assets to copy.
- Not a conventional analytics dashboard; no permanent sidebar.

## Evidence on Hand
- Archived FI day-ahead prices 2023-01-01 onward (internal-use licence).
- B01 backtest results (docs, CHANGELOG). No prospective scores yet.
- No customer testimonials, installer partners, pilot results or measured household savings exist. Do not invent them.

## Product Principles
1. The scene is a faithful projection of the model, never decoration that implies data we do not have.
2. Honest economics first: "a battery doesn't pay back here" is a successful answer.
3. One truth for people and agents: same services, same numbers, same IDs.
4. Label what is simulated, published, predicted or synthetic, every time.
5. Accessible by default: every scene action has a keyboard and 2D equivalent.

## Accessibility & Inclusion
Keyboard access, screen-reader-usable 2D view, reduced motion, non-colour-only indicators (spec requirement).
