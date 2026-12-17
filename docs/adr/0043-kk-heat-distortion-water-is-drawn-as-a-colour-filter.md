# KK's heat-distortion water is drawn as a colour filter

D13 skipped `Xffect/heat_distortion` as heat haze. In KK it is the water: park's fountain (`o_hunsui_water_00`) and the pool Map's pool use it, so park was built without its fountain water, and the basin showed grey where the game shows it blue.

Its D3D11 code, read from park's bundle (dumped with KKBP's `importer/tools/game_shaders/dump.py`), has a grab pass and one pass blended SrcAlpha, OneMinusSrcAlpha. The fragment shifts the grab's coordinates by two samples of `_NoiseTex` scrolling with `_Time` and `_HeatTime`, times `_HeatForce`; samples the grabbed frame there with its alpha set to 1; and returns it times `_MainTex`. Blended, the frame behind is multiplied by `lerp(1, _MainTex.rgb, _MainTex.a)`. park's `_MainTex` is one flat light blue with no alpha, so its water tints what lies under it, and the shimmer is a shift of about 1% of the screen.

So a `filter` Shader Tier draws such a material as a Transparent BSDF of that colour, in both renderers: no light, no Grade of its own, and no shadow (the shader has no ShadowCaster pass, ADR 0041). It is approximated: the shimmer isn't drawn.

## Considered Options

- **Skipping it (rejected)**: the water is missing from KK's park and pool.
- **Drawing the shimmer as a static refraction by the noise (rejected)**: the game's is animated, so no still frame matches it, and its average is no shift at all.
- **A colour filter (chosen)**.

## Consequences

- The filter multiplies a frame its materials have already graded, while the game grades after the multiply. For a light tint the difference is small.
- A heat-haze use of the shader with a white `_MainTex` draws nothing, as the game's does in a still frame.
- park gains its fountain water and a `Fountain Water 00` Structure; the Build Report lists the tier as approximated. park eye-90, which shows the fountain, improves after the Grade (4.19 to 4.14 through the Studio camera, 3.23 to 3.21 through the story camera); no other KK view moves.
- pool's water (`p_koi_map37_water00`) is drawn on Unity's built-in Plane, which the Extractor kept as a Helper (ADR 0031); ADR 0044 carries it.
