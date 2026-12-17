"""How far a point or spot light reaches into a Map, the rule without Blender (blender/reach.py casts the
rays). ADR 0038.

Unity's point and spot lights are nearly flat out to a fifth of their range; a Blender light falls off
as 1/d². The Builder matches the two at one distance: a share of the light's range (the Game's
point_reference), or, where that lies beyond the surfaces the light lands on, the light's reach: the
median, over rays spread evenly over its sphere or cone, of the farthest surface it lights along each.
"""

from __future__ import annotations

import math

RAYS = 256
# A light's fitting: surfaces nearer the light than this, such as the lamp housing or shade it sits in,
# neither stop it nor count as where it lands (a little beyond Unity's default shadow near plane, 0.2 m).
FITTING = 0.3


def directions(n: int = RAYS) -> list[tuple[float, float, float]]:
    """n unit vectors spread evenly over the sphere (a Fibonacci lattice): the same every build."""
    golden = math.pi * (3.0 - math.sqrt(5.0))
    out = []
    for i in range(n):
        z = 1.0 - 2.0 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1.0 - z * z))
        out.append((r * math.cos(golden * i), r * math.sin(golden * i), z))
    return out


def in_cone(rays, forward, angle_deg: float) -> list:
    """The rays inside a spot's cone of `angle_deg` (Unity's full spot angle) around `forward`; the
    forward ray alone if none is."""
    c = math.cos(math.radians(angle_deg) / 2)
    out = [d for d in rays if sum(a * b for a, b in zip(d, forward)) >= c]
    return out or [tuple(forward)]


def farthest_lit(hits, shadowed: bool, light_range: float) -> float | None:
    """Along one ray, the distance of the farthest surface the light lights. `hits` are the ray's
    crossings in order, (distance, faces the light, casts shadows): a surface lights only where it faces
    the light; a back face, or a surface that casts no shadow, lets the light through (as in both
    renderers); a shadow-casting surface facing a light that casts shadows stops it. Surfaces within the
    light's FITTING are passed over. None where the ray meets only the fitting, which says nothing about
    the room; the light's range where it meets nothing at all."""
    lit = None
    for dist, facing, casts in hits:
        if dist < FITTING:
            continue
        if facing:
            lit = dist
            if shadowed and casts:
                break
    if lit is None:
        return None if hits and hits[0][0] < FITTING else light_range
    return lit


def median(values) -> float | None:
    """The median of the values that aren't None; None if none is."""
    v = sorted(x for x in values if x is not None)
    return v[len(v) // 2] if v else None


def match_distance(share: float, light_range: float, reach: float | None) -> float:
    """Where a Blender light agrees with a Unity one: `share` of its range, or its reach where nearer."""
    d = share * light_range
    return min(d, reach) if reach is not None and reach > 0 else d
