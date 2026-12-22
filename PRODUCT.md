# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Repositioned 2026-12-22 (from the critique the owner passed on; replaces the installer/homeowner split of 2026-12-16):
- **Primary: researchers, analysts and students** of the Nordic power system, who want to test "what if" questions and
  see how far a model can be trusted.
- **Strategic: recruiters and technical reviewers**, who should grasp the scope from Explore within a minute.
- **Secondary: households** weighing a battery or solar.
- **Infrastructure: developers and AI agents** calling the same functions through REST and MCP.

## Product Purpose
An interactive laboratory for the Nordic energy transition: understand what the power system is doing, change something,
and see what the models say would follow, from the wholesale market down to one house's bill. Success is a better-informed
question or decision (including "don't buy a battery"), not time spent looking at charts.

## Positioning
"Understand energy. Simulate decisions." Each screen answers one question and leads with the finding. The mechanism is
counterfactual simulation at linked scales: a market scenario carries through to a household's cost. Every number on
screen is a projection of a service result, with negative and uncertain results shown as plainly as positive ones.
People and agents get identical numbers.

## Operating Context
Finland first (Europe/Helsinki time, 15-minute day-ahead market, Finnish tariff structure). Used at a
desk, on a phone, or by an agent. Prices are published day-ahead auction results; household load is synthetic
unless the user uploads a CSV.

## Capabilities and Constraints
- Places: Explore (guided experiments, a day as it was, the forecast), Simulate (one experiment at the scale of the market, the
  community and the household) and Research. Each 3D scene has an accessible flat equivalent.
- Four data modes, always named: Live (not available), Replay, Simulation, Forecast. A chip names the data, real or demo, and lists its sources.
- Advisory only: no device control. Savings are always labelled simulated.
- Scene assets: own Blender models; market terrain from NOAA ETOPO 2022. threejsassets.com files cannot be committed.
- Real prices are public through services that allow showing them, with credits; raw series are not passed on in bulk (ADR-0012).
- Undecided: white-labelling for installers (NORDGRID brand only for now), pricing, hosting, auth provider.

## Brand Commitments
- Name: NORDGRID. One identity for now (confirmed 2026-12-16).
- Art direction: control-room digital twin (owner's choice, replaces the master spec's miniature diorama): blue-black
  ground, glass panels, real terrain and graphite models, light only where it carries data, crisp mono figures,
  restrained motion, one meaning per flow colour. See DESIGN.md.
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
