# A point or spot light is matched where it reaches

Unity's built-in point and spot lights fall off as 1 / (1 + 25 (d/range)²): nearly flat out to a fifth of their range, then fading. A Blender light falls off as 1/d². No Blender light reproduces Unity's curve, so the Builder makes the two agree at one distance. That distance was a share of the light's range: 0.2 for KK, 0.6 for KKS, fitted on the Golden Maps.

A share of the range assumes the range says how far the light has to go. In the KKS survey of the 31 story Maps it often doesn't. omiyageya lights a shop about ten metres across with a point light of range 101.6 m, so the Builder matched it at 61 m. Inside the shop it came out hundreds of times too bright and rendered white (mean ΔE before the Grade 22.0). bathroom (range 26.9 m) and gassyukulobby (130 m) were too bright in the same way.

A fixed cap in metres helped some Maps and hurt others: 2 m suited bathroom, 4 m omiyageya, 8 m or more gassyukulobby, and minsyukulobby wanted no cap at all. What each wanted was the distance at which its light meets the room. So the Builder now measures it.

A light's **Light Reach** is the median, over 256 rays spread evenly over its sphere (a spot's: those inside its cone), of the farthest surface it lights along each ray. A ray counts a surface only where the surface faces the light. It passes through back faces and through surfaces that cast no shadow, as the light does in both renderers. It stops at a shadow-casting surface if the light casts shadows. minsyukulobby's spot hangs 12 m up, above the roof. Its first hits are the outside scenery and the ceiling's back face, at 5 to 7 m, but it lights the floor at 12.5 m, and that is where it has to agree with Unity.

Surfaces nearer the light than 0.2 m, Unity's default shadow near plane, are left out, whether they face it or not. In the fitting room the point light sits a centimetre inside its lamp housing, and half its rays meet only the housing before they leave the room. Counted, they made the Light Reach 0.12 m and the room 35 times too dark (mean ΔE before the Grade 18.8, against 9.4 with 0.6 × range). Left out, those rays light nothing and give the light's range, as a ray that hits nothing does, and the room is back to 9.4.

The Builder matches each realtime point or spot light at the nearer of the Game's share of its range and its Light Reach. Mean ΔE before the Grade, through the story game's camera:

| | aquarium inside | bathroom | gassyuku lobby | hotel outside | hotel suite | minsyuku lobby | omiyageya | seacret beach | mean |
|---|---|---|---|---|---|---|---|---|---|
| 0.6 × range | 6.52 | 11.76 | 10.83 | 7.27 | 7.08 | 3.81 | 22.01 | 8.70 | 9.75 |
| first hit, × 1.5 | 6.35 | 8.05 | 5.75 | 7.27 | 7.37 | 6.25 | 7.14 | 8.70 | 7.11 |
| Light Reach (chosen) | 6.32 | 7.24 | 5.65 | 7.27 | 6.84 | 3.85 | 6.14 | 8.70 | 6.50 |
| Light Reach × 1.5 | 6.38 | 8.64 | 5.34 | 7.27 | 6.77 | 3.81 | 6.69 | 8.70 | 6.70 |
| Light Reach × 2 | 6.49 | 9.61 | 6.81 | 7.27 | 6.83 | 3.81 | 8.96 | 8.70 | 7.31 |

The Light Reach itself, with no factor, is both the plainest rule and the best of these. The KK Golden Maps don't change, to within 0.01 in every view: at 0.2 × range their lights are already matched nearer than they reach.

## Considered Options

- **A share of the range alone (rejected)**: what the Builder did. Right only where the range fits the room.
- **A fixed cap in metres (rejected)**: no single value suits rooms of different sizes.
- **The first surface each ray hits (rejected)**: stops at back faces and at scenery that doesn't block the light, so a light above a ceiling is matched far short of what it lights.
- **Unity's curve reproduced exactly (not possible in EEVEE)**: EEVEE lights have no custom falloff. A sphere light of radius 0.2 × range has the same curve, but a radius that size would put whole rooms inside the emitter.
- **Counting surfaces inside the shadow near plane (rejected)**: a light inside a lamp fitting is matched at the fitting.
- **Surfaces inside the shadow near plane let the light through, but still count where it lands (rejected)**: the fitting room's rays still end at its housing.
- **The farthest lit surface beyond the shadow near plane, as measured (chosen)**.

## Consequences

- The Builder casts rays at build time through one BVH tree per Map Variant (`builder/reach.py` holds the rule, `builder/blender/reach.py` casts the rays). Each Blender light keeps its Light Reach as the custom property `kkbp_maps_reach`.
- The Map Bundle contract is unchanged: a Light Reach depends only on the geometry and lights already in the bundle.
- `point_reference` still decides wherever a light's range is small for its room, which is every KK Golden Map's case.
- The shadow near plane is Unity's default, 0.2 m, for every light: the Map Bundle doesn't carry each light's own.
- One match distance can't fit a long-range light in a small room: Hotel Room's night light (range 23 m, Light Reach 0.9 m) is right near the light and too dark on the walls 2 to 4 m away, and the Map is worse than with 0.6 × range (mean ΔE before the Grade 8.3 against 6.7).
- Like the share it replaces, the rule rests on the Reference Captures, not on Unity's code. A Map whose look check disagrees reopens it.
