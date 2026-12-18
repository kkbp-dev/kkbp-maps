# A Map Variant without a game thumbnail gets a rendered preview

D18 gave Map Variants the game's own thumbnails. Only the story list has them, so every Map listed by Studio alone showed no preview, and neither did its World: in a Build of every KKS Map, 198 of 301 Map Variants, in 65 Map files. KK has four such Maps, two of them story Maps whose list entries name no thumbnail.

So, in this order:

1. **A KKS Studio Map named after a story Map** (`studio/map/beach_studio` and `map/scene/beach`) shows that Map's thumbnails, for the Times of Day they share. The Extractor copies them when it lists the Maps, so the Studio Map's bundle carries them even when its story Map isn't built. The suffix is Game data (`Game.studio_suffix`). This covers 29 of KKS's Studio Maps.
2. **A Preview Camera**, placed by hand in a built Map file as a camera named `Preview` and recorded by `tools/preview_cameras.py` into `names/<Game>.cameras.toml`. A Studio Map built as another Map (D22) uses that Map's.
3. **Otherwise a viewpoint the Builder finds** (`builder/viewpoint.py`): over a grid of spots across the middle of the Map's objects, leaving out sky domes and far backdrops, a ray cast straight down finds a floor, preferring a room's floor under a ceiling to its roof; rays outward at eye height pass over spots inside a wall or a tree; the most open spot wins, looking down its longest line of sight. If most spots are in rooms, only rooms count.

The render is EEVEE at the game's thumbnail size (320 by 180), with the Map Variant's own World, lights and Grade; its World gets the same picture cut to a circle.

## Considered Options

- **No preview where the game has none (rejected)**: two thirds of KKS's Map Variants without one.
- **Only the found viewpoint (rejected)**: tried on five Maps; it put the camera outside a classroom and under a floor of the hotel. Good enough where nobody has placed a camera, not as the only way.
- **A fixed exterior view from above, as for Props (rejected)**: shows the roof of every room.

## Consequences

- A Build renders each such Map Variant: the first in a Map file compiles its shaders (10 to 46 s measured), the rest take 1 to 2 s.
- Whether a Map is outdoors isn't asked: Studio's list doesn't say, and the Extractor's guess from sky domes misses KKS's skies.
- Preview Cameras are numbers in Blender's space, not game content (ADR 0007), and change with the Map's geometry only if it moves.
