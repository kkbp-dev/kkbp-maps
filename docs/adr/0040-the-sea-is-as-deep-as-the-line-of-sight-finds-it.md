# The sea is as deep as the line of sight finds it

The Builder measures the depth under each water surface straight down, bakes it into an image, and the material looks through `depth / |N·V|` of water (`builder/blender/water.py`). Lux Water, the shader of KKS's sea, reads its depth from the depth buffer instead: how far behind the surface the first opaque thing lies, along the view.

The two agree over a floor that is level or near it, and disagree where it isn't. In hoteloutside the sand under the sea ends only about 2.7 m below the surface, some 60 m out, and nothing lies beyond it but rocks about 145 m out that reach 20 to 30 m down. Looking out from the beach the line of sight comes in at a grazing angle and drops more slowly than the sand falls away, so it never meets the sand. Straight down the water there is 1 to 1.5 m deep, and the Builder drew it clear; in the game the depth buffer finds nothing close behind it, and the water is opaque. Through the clear water EEVEE's screen-space refraction showed the sky and the rocks' submerged undersides, a grey band where the sea meets the sand.

So the sea's material follows the line of sight under the surface, in nine steps from 0.5 to 128 m out, through the baked depths, and takes the depth of the floor where the sight first meets it (between the last step above the floor and the first below it), or the water counts as deep if it meets none.

## Considered Options

- **Straight down (rejected for the sea)**: the grey band, and the rocks' undersides showing through.
- **One step along the line of sight (rejected)**: by the depth straight down, blended in over 1 to 3 m. It narrowed the band but didn't remove it; the sight from the gap's pixels doesn't reach past the sand's edge in one step.
- **The deeper of the two everywhere (rejected)**: took the foam and the clear shallows away, and changed the pool (42 views regressed).
- **Marched through the baked depths, on Lux's sea only (chosen)**: the band and the undersides are gone in every view tried, the beach keeps its foam, and the rocks get the pale ring at the waterline the game's frames have. Mean ΔE before the Grade improved in six of hoteloutside's eight shore views and rose by 0.05 in the two night views.
- **EEVEE's own depth buffer (not available)**: a material can't read the scene's depth behind it.

## Consequences

- Only open water, the surfaces drawn with Lux's absorbing depth model, is marched. Walled pools and tanks keep the depth straight down, where the two agree.
- The material carries nine more samples of its depth image per pixel; the sea is one surface per Map.
- Water that meets no floor within 128 m counts as deep, as it does outside the image.
