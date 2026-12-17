# A light the game measurably doesn't use is left out by name

KKS's hoteloutside turns on `Map/light/night_light` at night (SunLightInfo's night `visibleList`). Under it, `Directional Light` is a white directional light of intensity 1.5, pointing straight down, with no shadows, culling mask 2048 (layer 11, the layer of every renderer in the Map). The Extractor read it correctly: the capture plugin's runtime dump (`tools/capture.py --lights`) shows it active and enabled at full intensity at night. The story game renders forward, in linear colour space, with 4 pixel lights, and the Map's materials use a Standard shader whose additive pass has its directional variants.

Yet in the game's frames it lights nothing. Captured with that one light switched off (`tools/capture.py --light-off`), the five night views change by 0.0 to 1.8 % of their mean, and the deck in front of the camera, lit and in the table's shadow, is the same to three decimals. The few pixels that change are the pool water, flowers and distant faces, which move or are refreshed between frames.

The Builder lit the whole Map with it, on top of the night sun (1.2, also straight down). The deck and sand came out nearly white (mean ΔE before the Grade 7.5 to 12.3 in the night views). Without it they match the game's brightness (4.1 to 7.6, what remains is mostly the pool water).

Which Unity rule leaves the light dark isn't known. Until it is, the Game's data lists the light by its path, and the Extractor leaves it out of every Map Variant: `Game.dark_lights`, by Map key.

## Considered Options

- **Leave it in (rejected)**: the night views stay too bright by far.
- **Leave it out in the Builder (rejected)**: a Map Bundle's lights carry no name or path, so the Builder can't tell this one from the night sun.
- **A rule, such as "only SunLightInfo's sun lights the Map" (not yet)**: one Map's measurement doesn't support it. The daytime fill lights under `Map/light/daytime` (0.74 and 0.4, pointing up) are the same kind of light; a capture with them off would test the rule.
- **Listed by path in the Game's data (chosen)**: names are the only marker here, and `extractor/games.py` is where names live.

## Consequences

- The Map Bundle contract is unchanged: the night variant lists the lights that light the Map.
- A listed path that names no light stops the extraction, so a game update that moves or renames the light isn't missed.
- Each entry rests on a measurement in the game, `--light-off` against the Reference Captures. An entry is added only with one.
- Finding the rule would replace the list, and may explain why hoteloutside's days are too dark as well.
