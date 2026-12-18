# A mirror is drawn as a Blender mirror

D13 skipped mirrors. KK draws them with `FX/MirrorReflection_Transparent` and KKS with `FX/MirrorReflection`: a script renders the scene from a reflected camera into a render texture each frame, and the material shows that texture. The bundle has no picture to rebuild, only a white `_Color`. Leaving them out left a hole or a blank wall in 15 Maps: KK's school toilets, staff toilet, locker room, manga club room and love hotel, and KKS's clothes shop, fitting room, public toilets and hotel and beach rooms.

So a mirror's material is a Glossy BSDF of no roughness, tinted by `_Color`, drawn as it is in both renderers, like a filter (ADR 0043). In EEVEE what it reflects is already lit and graded, so it doesn't go through the Map Variant's light or Grade. It is opaque even where the game blends it, since its colour's alpha is 1.

EEVEE traces reflections in screen space, which can't show what is behind the camera, and that is most of what a mirror shows. So each mirror gets a planar light probe (`scene.mirror_probe`), a child of its object, fitted to the faces of its mirror material: their area-weighted normal through the centre of their bounds, their extent, reaching 5 cm either side. A planar probe works only with ray tracing, so a Map file with a mirror turns EEVEE's ray tracing on. Cycles traces the mirror itself.

## Considered Options

- **Keep skipping mirrors (rejected)**: a hole where every bathroom's mirror is.
- **A metallic Principled BSDF through the Map Variant's light (rejected)**: the light group turns it into emission, which reflects nothing.
- **Screen-space reflection alone (rejected)**: only what is in front of the camera shows, so a mirror faced head-on comes out black.

## Consequences

- The Build Report lists mirrors as approximated: they show the Blender scene, Characters included, not what the game's reflection camera draws (its layers and clipping).
- Each visible planar probe renders the scene once more, so a Map Variant with a mirror renders more slowly in EEVEE.
- A Prop or Structure with a mirror carries its probe; a scene it is appended to needs EEVEE's ray tracing on for the probe to work.
