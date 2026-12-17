"""Measures each point and spot light's reach into the Map Variant it lights (builder/reach.py, ADR 0038):
rays cast through one BVH tree of every mesh the Variant draws."""

from __future__ import annotations

from mathutils import Quaternion, Vector

from .. import reach as rule
from . import water

MAX_CROSSINGS = 64


def map_tree(made: dict, world: dict):
    """One BVH tree of every mesh a Map Variant draws, in world space, and whether each of its triangles
    casts shadows; (None, None) if it draws none. A mirrored object's triangles are turned back over, so
    every face's normal points the way it faces."""
    import numpy as np
    parts, casts = [], []
    for i, objs in made.items():
        for o in objs:
            if o.type == "MESH" and len(o.data.polygons):
                verts, tris = water._triangles(o.data, world[i])
                if world[i].to_3x3().determinant() < 0:
                    tris = tris[:, ::-1].copy()
                parts.append((verts, tris))
                casts.append(np.full(len(tris), bool(o.visible_shadow)))
    if not parts:
        return None, None
    return water._tree(parts)[0], np.concatenate(casts)


def light_reach(tree, casts, light: dict) -> float | None:
    """A point or spot light's reach: the median over its rays of the farthest surface it lights; None if
    every ray meets only its fitting."""
    p = Vector(light["position"])
    rng = light["range"]
    rays = rule.directions()
    if light["type"] == "spot":
        rays = rule.in_cone(rays, tuple(Quaternion(light["rotation"]) @ Vector((0.0, 0.0, -1.0))),
                            light["spot_angle"])
    out = []
    for d in map(Vector, rays):
        t, hits = 0.0, []
        for _ in range(MAX_CROSSINGS):
            loc, normal, index, dist = tree.ray_cast(p + d * (t + 1e-3), d, rng - t)
            if loc is None:
                break
            t += 1e-3 + dist
            hits.append((t, normal.dot(d) < 0, bool(casts[index])))
        out.append(rule.farthest_lit(hits, light["shadows"] != "none", rng))
    return rule.median(out)
