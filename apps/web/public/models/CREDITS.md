# 3D model credits

Market terrain (`../terrain/market.bin`): NOAA National Centers for Environmental Information, 2022: ETOPO 2022 60
Arc-Second Global Relief Model, DOI 10.25921/fd45-gt74, resampled by `tools/terrain/build_market_terrain.py`.

All 3D models are NORDGRID's own work, authored procedurally in Blender 5.3 and exported as glTF binaries by
`tools/blender/build_models.py` (rebuild: see the command at the top of that file). No third-party meshes.

- `twin/house.glb` — two-storey Nordic house: board-and-batten cladding, standing-seam roof, 14-module PV array,
  wall battery with status LED, inverter, meter.
- `twin/battery_module.glb` — 2.5 kWh home battery module (showroom stacks).
- `twin/house_village.glb` — the same house with its parts merged, for the community village; `twin/apartment.glb` (four floors,
  six flats with their own lights), `twin/carport.glb`, `twin/charger.glb`, `twin/car.glb`, `twin/battery_container.glb`,
  `twin/pine.glb`.
- `twin/garden.glb`, `twin/birch.glb`, `twin/lamp.glb`, `twin/sauna.glb`, `twin/city.glb` — scenery round the homes. It stands for no data.
- `twin/turbine.glb`, `twin/nuclear.glb`, `twin/chp.glb`, `twin/dam.glb` — generation fleet for the market map.

Parts that light up carry names (`battery_led`, `pv_*`, `window_light_*`, `rotor`) and `Emit_*` materials; the web
app sets their colour and strength from the solver and market data.

Earlier builds used Polyfork scenery (CC BY 4.0); it was removed on 2026-12-17 with the control-room redesign.
