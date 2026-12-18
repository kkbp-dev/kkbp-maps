"""Where a rendered Map preview looks from, for a Map Variant the game gives no thumbnail (ADR 0045).
Never imports bpy: blender/previews.py measures the Map and casts the rays, and asks here.

The Map Bundle holds no camera, so the preview stands at eye height at the most open of a grid of spots
over the Map, looking along its longest open line of sight. The grid leaves out sky domes and far
backdrops. At each spot a ray cast straight down finds the floor: the highest floor with a ceiling at
least HEADROOM above it, so the camera is in a room and not on its roof, or else the first surface facing
up. Rays cast outward at eye height measure how open it is; a spot with something closer than CLEAR (in
a wall, a tree) is passed over. When most spots are in rooms the Map is a room, and only those count. It
doesn't ask whether the Map is outdoors: a Studio Map's list doesn't say, and the Extractor's guess from
sky domes misses KKS's skies."""

from __future__ import annotations

import math

EYE = 1.6           # metres above the floor
HEADROOM = 2.2      # metres from a floor to the ceiling above it, for it to count as a room's floor
BACKDROP = 400.0    # metres: an object wider than this (a sky dome, a sea, a far backdrop) isn't the Map
CORE = 0.8          # the share of the objects' centres the spots spread over
GRID = 9            # spots per side
DIRECTIONS = 8      # outward rays per spot
CLEAR = 0.5         # metres: a spot with anything closer than this at eye height is passed over
FAR = 30.0          # metres: an outward ray counts as open up to this
UP = 0.5            # a surface faces up when its normal's z is above this
LENS_MM = 24.0      # wide, so a room fits
SIZE = (320, 180)   # the game's thumbnails' size

Box = tuple[tuple[float, float, float], tuple[float, float, float]]


def extent(boxes: list[Box]) -> Box | None:
    """Where to look for a spot: the middle CORE of the Map's own objects' centres across, so scattered
    scenery doesn't stretch it, and every object's height. Objects wider than BACKDROP across (a sky dome,
    a sea, a far backdrop) aren't the Map's own."""
    kept = [b for b in boxes if b[1][0] - b[0][0] <= BACKDROP and b[1][1] - b[0][1] <= BACKDROP]
    if not kept:
        return None
    def middle(axis):
        c = sorted((b[0][axis] + b[1][axis]) / 2 for b in kept)
        cut = int(len(c) * (1 - CORE) / 2)
        return c[cut], c[len(c) - 1 - cut]
    (x0, x1), (y0, y1) = middle(0), middle(1)
    return (x0, y0, min(b[0][2] for b in kept)), (x1, y1, max(b[1][2] for b in kept))


def spots(box: Box) -> list[tuple[float, float]]:
    """GRID x GRID spots over the box, each in the middle of its cell."""
    (x0, y0, _), (x1, y1, _) = box
    return [(x0 + (x1 - x0) * (i + 0.5) / GRID, y0 + (y1 - y0) * (j + 0.5) / GRID)
            for j in range(GRID) for i in range(GRID)]


def directions() -> list[float]:
    """The outward rays' directions, as the camera's turn about Z (0 looks along +Y)."""
    return [2 * math.pi * k / DIRECTIONS for k in range(DIRECTIONS)]


def heading(turn: float) -> tuple[float, float]:
    """The horizontal direction a camera turned by `turn` about Z looks in."""
    return -math.sin(turn), math.cos(turn)


def choose(found: list[tuple[float, float, float | None, bool, list[float]]]) -> tuple[float, float, float, float] | None:
    """The camera (x, y, z, turn) from each spot's (x, y, eye z or None where nothing is below, in a room,
    outward ray lengths), the lengths in directions() order and None for a ray that hit nothing."""
    usable = [f for f in found if f[2] is not None and all(d is None or d >= CLEAR for d in f[4])]
    rooms = [f for f in usable if f[3]]
    pool = rooms if usable and len(rooms) * 2 >= len(usable) else usable
    if not pool:
        return None
    def openness(f):
        return sum(FAR if d is None else min(d, FAR) for d in f[4])
    best = max(pool, key=openness)
    turns = directions()
    k = max(range(len(turns)), key=lambda k: FAR if best[4][k] is None else min(best[4][k], FAR))
    return best[0], best[1], best[2], turns[k]


def floor(hits: list[tuple[float, float]]) -> tuple[float | None, bool]:
    """(the camera's height, whether it is in a room) from a ray cast straight down: `hits` are (z, normal
    z) from the top down. A room's floor faces up and has a ceiling, a surface facing down, at least
    HEADROOM right above it; the highest such floor wins. Without one (outdoors) the first surface facing
    up does; without that there is no floor here, and the height is None."""
    floors = [(i, z) for i, (z, nz) in enumerate(hits) if nz > UP]
    for i, z in floors:
        if i > 0 and hits[i - 1][1] < -UP and hits[i - 1][0] - z >= HEADROOM:
            return z + EYE, True
    return (floors[0][1] + EYE if floors else None), False
