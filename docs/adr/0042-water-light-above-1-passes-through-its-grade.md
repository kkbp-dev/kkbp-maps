# Water's light above 1 passes through its Grade

ADR 0002 and ADR 0008 apply the Grade inside each Variant Material: the lit colour is sRGB-encoded, looked up in the Map Variant's LUT and decoded, and the material emits the result. The LUT covers 0 to 1, so a lit colour above 1 is graded as 1. For an opaque surface that changes nothing: the frame is clipped at 1 anyway.

A see-through surface is different. The game draws the frame unclipped, blends the water over what shows through it, and grades the finished frame. Lux's sea in the sun is far brighter than 1 in green and blue, and its foam brighter still. Along hoteloutside's shore the water is only part opaque, and in the game its bright light blended over the sand still clips to white foam before AmplifyColor. Graded on its own first, the same light was held at 1 and then mixed with the warm sand: a grey-teal band along the beach in every view of the shore, where the game shows foam. Before the Grade, our frame already showed the pale band the game does.

So the light group also outputs what its ungraded colour has above 1, per channel (`Over the Grade`, black where the Map Variant has no Grade), and a depth water's Variant Material emits the graded colour plus that. Blended over what shows through, the excess brightens the mix as the game's unclipped blend does.

## Considered Options

- **Grading each surface's light alone (rejected)**: the grey band along the shore.
- **Grading the finished frame in the compositor (rejected)**: it is what the game does, but ADR 0002 keeps the look inside the materials.
- **The excess for every blended material (not now)**: alpha-blended glass and particles could be affected the same way, but water is the only case the look check has found, and an opaque surface's look must not change. Depth water is the one tier whose lit colour is blended with what shows through it.
- **The excess for depth water (chosen)**.

## Consequences

- Opaque surfaces and every other material are unchanged.
- A depth water's colour can now be above 1 in EEVEE, so its emission is no longer a colour in the LUT's range. Cycles is unaffected: it renders the BSDF, ungraded (ADR 0008).
- hoteloutside's shore views improve after the Grade at every Time of Day (day eye-0 6.11 to 6.05, morning eye-0 4.61 to 4.52, evening overview 8.79 to 8.70); no other view moves by more than about 0.01. The light groups' hashes change in every Map's build snapshot, for the new output.
