# A Map with one root is built around it

KKS lays its story Maps out on one island: every Map hangs from a single root node, `Map`, placed where the Map lies there, from (-105, 70) for the aquarium to (60, 190) for seacretbeach. Built as the bundle has them, 27 of KKS's 101 Maps sat 30 to 200 m from Blender's origin, so a Map Variant dragged into a scene landed far from where it was dropped, and moving it meant finding it first. Studio's own copies of the same rooms (`forest_studio` and the others) put that root at 0, and so do KK's Maps.

So a Map whose nodes all hang from one root is built with that root's position at Blender's origin, as Studio places it. The Builder's plan decides it (`plan.map_origin`), from the bundle alone; the Map Bundle stays as the game has it (ADR 0011), and the Extractor doesn't change. Only the position moves: five story Maps (lighthouse, the two public toilets, seacretbeach, showerroom) are also turned on the island, by 90° or 180°, and keep that turn, so their sun and the story camera's Reference Captures still agree with them. A Map with more than one root keeps the game's origin; KKS has two, both Studio Maps already at 0.

What the game lays out in world space moves with the root or is shaded where the game has it:

- The root's delta transform (ADR 0046) is its position less the origin, so everything under it moves.
- Point and spot lights are placed less the origin; suns have no position.
- What is shaded by position — water's waves, foam and depth images, reflection probes' boxes, height fog — reads the position in the game's space, Blender's plus the origin (`materials.game_position`), so its patterns and boxes stay where the game has them and the look doesn't change.
- Each Map Variant collection records the origin as `kkbp_maps_origin`. The look check takes it off its Capture Views' cameras, which are in the game's space, and the survey adds it to the bounds it reports.

## Considered Options

- **Keep the game's positions (rejected)**: the island's layout means nothing outside the game.
- **Centre each Map on its bounds (rejected)**: a sky dome or a far backdrop pulls the centre off the room, the floor isn't at 0, and the story Map and its Studio copy would no longer line up.
- **Undo the root's turn as well (rejected for now)**: matches Studio for five more Maps, but turns their suns, probe boxes and Capture Views with them.
- **Move the origin in the Extractor (rejected)**: the Map Bundle is the game's data; where Blender puts a Map is the Builder's choice.

## Consequences

- Rebuilding a KKS story Map moves it; files already made from it keep the old position.
- Preview Cameras (ADR 0045) are in the built file's space, so they are placed after this change.
- A KKBP Hook that places a Character where the game does adds `kkbp_maps_origin` back.
