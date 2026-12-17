# Water casts no shadow, whatever its renderer says

A Map Bundle gives each renderer Unity's shadow mode, and the Builder makes an object cast shadows where that mode is on. KKS's seas and aquariuminside's tank water are renderers with shadows on. Drawn that way, hoteloutside's sea plane shadowed the sand under it: what showed through the shallows was sand in shadow, a grey strip along the beach in every view of the shore, where the game shows sunlit sand.

Unity draws a renderer's shadow only through its shader's `ShadowCaster` pass, or its fallback's. Read from the game's shaders (`abdata/map/materials/00.unity3d`), `Lux Water/WaterSurface` has a grab pass, `FORWARDBASE` and `FORWARDADD`, and no fallback; `Lux Water/WaterSurface Tessellation` falls back to it; NatureManufacture's three river shaders have the same passes plus `DEFERRED`, and no fallback. None of them can cast a shadow, so in the game the renderer's mode does nothing. That the sun reaches the sand under the sea is also why the game draws Lux's caustics there.

So a Shader Tier says whether its shader casts shadows, false for every water tier, and an object casts a shadow only where its renderer's mode allows it and one of its drawn shaders can (`shaders.casts_shadows`).

## Considered Options

- **The renderer's mode alone (rejected)**: the grey strip along every shore.
- **Showing the shallows straight through instead of refracted (rejected)**: it hid the strip by showing what lay behind without the shadowed sand, but a Transparent BSDF in the sea's material darkened hoteloutside's pool (70 views regressed), and the sand under the water stayed shadowed.
- **The Extractor recording whether each shader has a ShadowCaster pass (not now)**: it would cover every shader, at the price of a contract change; water is the only case the look check has found, and the Shader Tiers already hold what the Builder knows per shader.
- **A Shader Tier flag (chosen)**.

## Consequences

- The Map Bundle contract is unchanged; the renderer's mode is still recorded as the game has it.
- hoteloutside's shore views improve slightly at every Time of Day (day eye-0 4.37 to 4.31 before the Grade). aquariuminside's tank no longer shadows the sand under it, as in the game's frames; its two morning views of the tank rise by 0.2 to 0.3 before the Grade (eye-180 by 0.8 after it), from its sun's harder shadows of the rocks, which the game draws softer.
- A new water shader's tier must say it casts no shadow, after reading its passes.
