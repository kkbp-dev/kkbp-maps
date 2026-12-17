# A built-in Plane drawn with a material is carried

ADR 0031 kept every Unity built-in mesh a Helper unless a Sky Dome uses it, on the grounds that the 19 built-in Planes KK draws all use shaders the Builder leaves out. ADR 0043 then drew `Xffect/heat_distortion` as a colour filter, and pool's water, `p_koi_map37_water00`, is one of those Planes: the pool showed its tiles bare where the game tints them blue.

So each Game lists in `extractor/games.py` the built-in meshes a renderer may be drawn on (`drawn_builtin_meshes`, the Plane for KK and KKS). A renderer on one of them with a material is carried like any other; an empty material slot, or any other built-in mesh, is still a Helper unless a Sky Dome uses it. The Plane's geometry is read from `unity default resources` like any mesh.

## Considered Options

- **Carrying pool's water by name (rejected)**: a marker the game doesn't give.
- **A generated quad for the water in the Builder (rejected)**: geometry the Map Bundle doesn't hold.
- **Carrying any built-in Plane drawn with a material (chosen)**.

## Consequences

- pool gains its water as a smooth blue filter. KK's other drawn Planes (mirrors, light beams, mosaic) are carried and then left out by their Shader Tiers, as their shaders were before; none is in a Golden Map, whose extraction is unchanged.
- KKS's hoteloutside gains five Planes under `Map/effecrt`, 9 to 18 m below the sea and up to 226 m across, drawn with opaque Standard sand and floor materials from KKS's shared material bundles: the sea floor. Through them the day sea shades from light cyan near the shore to deeper blue at the horizon, as the game's does. The look check moves both ways: mean errors after the Grade fall where the sea fills the view, while the 95th percentile rises by about 1 on day and morning eye-0 and the views facing inland move by about 0.1. Its views stay accepted.
- The built-in Cylinder under the same parent, 5000 m wide, stays a Helper.
