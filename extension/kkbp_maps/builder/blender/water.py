"""Water shaded by the depth under it (look switch `water=depth`).

Lux Water and NatureManufacture's rivers shade a water surface by how much water the camera looks through:
the scene's depth behind the surface less the surface's own. A Blender material can't read the scene's
depth, so the Builder measures it once, at build time: for each water renderer of a Map Variant, straight
down from its surface to the first opaque surface below, on a grid over the part of the water that has
geometry under it. The depths are a float image (textures/water/<digest>.exr) the water's Variant Material
samples by world position; where the image has nothing, or the ray finds nothing, the water counts as deep.
The material turns the vertical depth into the depth along the view (materials._water).
"""

from __future__ import annotations

import hashlib

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .. import shaders

DEEP = 1000.0          # metres: what the water counts as where nothing lies under it
MAX_TEXELS = 512       # a depth image's longer side, at most
MIN_TEXEL = 0.1        # metres: its finest texel
DEPTH_INPUT = "Water Depth"
BAKED_INPUT = "Water Depth Baked"
TINT_OUTPUT = "Water Transmission Tint"
REFRACT_OUTPUT = "Water Refraction Normal"
WATER_IOR = 1.33       # what the see-through part refracts by, through the water's normal
REFRACTION_THICKNESS = 1.0   # metres: EEVEE's slab thickness for the refracted ray
FACING_UP = 0.9        # the least share of a water surface's area that faces up for its depth to be measured
_DRAWN_OPAQUE = ("opaque", "cutout")


def _triangles(mesh, matrix) -> tuple[list, list]:
    """A mesh's triangles in world space, as BVHTree.FromPolygons takes them."""
    import numpy as np
    mesh.calc_loop_triangles()
    co = np.empty(len(mesh.vertices) * 3, np.float64)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    m = np.array(matrix, np.float64)
    world = co @ m[:3, :3].T + m[:3, 3]
    tris = np.empty(len(mesh.loop_triangles) * 3, np.int64)
    mesh.loop_triangles.foreach_get("vertices", tris)
    return world, tris.reshape(-1, 3)


def _tree(parts):
    """One BVH tree of (world vertices, triangles) parts, and its bounds."""
    import numpy as np
    verts, polys, offset = [], [], 0
    for world, tris in parts:
        verts.append(world)
        polys.append(tris + offset)
        offset += len(world)
    if not verts:
        return None, None
    v = np.concatenate(verts)
    p = np.concatenate(polys)
    return BVHTree.FromPolygons(v.tolist(), p.tolist(), all_triangles=True), (v.min(0), v.max(0))


def _faces_up(world, tris) -> bool:
    """Whether a surface is water one looks down into: most of its area faces up or down. A tank's
    glass, which one looks through sideways, keeps the flat rule."""
    import numpy as np
    if not len(tris):
        return False
    a, b, c = world[tris[:, 0]], world[tris[:, 1]], world[tris[:, 2]]
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1)
    return float(np.abs(n[:, 2]).sum()) >= FACING_UP * float(area.sum())


def is_water(tiers) -> bool:
    return any(t.model == "water" and t.depth_model for t in tiers)


def bake_variant(b, world, shown: set[int], draws: dict, made: dict, fb, folder):
    """Bakes the depth under every water renderer the Map Variant shows and hooks it into its material.
    `made` is each node's objects (FileBuilder.make_object); `world` the nodes' world matrices."""
    import numpy as np
    waters = [i for i in sorted(shown) if is_water(draws.get(i, ())) and b.nodes[i].get("renderer")]
    water_parts = {i: _triangles(fb.mesh(b, b.nodes[i]["renderer"]["mesh"]), world[i]) for i in waters}
    waters = [i for i in waters if _faces_up(*water_parts[i])]
    if not waters:
        return
    water_parts = {i: water_parts[i] for i in waters}
    top = max(float(w[:, 2].max()) for w, _ in water_parts.values())
    lo = np.min([w.min(0) for w, _ in water_parts.values()], axis=0)
    hi = np.max([w.max(0) for w, _ in water_parts.values()], axis=0)
    ground = []
    for i in sorted(shown):
        n = b.nodes[i]
        r = n.get("renderer")
        tiers = draws.get(i, ())
        if r is None or r["shadows"] == "shadows_only" or is_water(tiers):
            continue
        if not any(t.level != shaders.SKIPPED and b.materials[d["material"]]["blend_mode"] in _DRAWN_OPAQUE
                   for d, t in zip(r["draws"], tiers)):
            continue
        part = _triangles(fb.mesh(b, r["mesh"]), world[i])
        w = part[0]
        if not len(w) or w[:, 2].min() > top or (w[:, :2].max(0) < lo[:2]).any() or (w[:, :2].min(0) > hi[:2]).any():
            continue
        ground.append(part)
    ground_tree, ground_bounds = _tree(ground)
    for i in waters:
        surface_tree, (w_lo, w_hi) = _tree([water_parts[i]])
        image, rect = _bake(surface_tree, w_lo, w_hi, ground_tree, ground_bounds, fb, folder)
        for o in made[i]:
            if o.type == "MESH":
                for slot in o.material_slots:
                    if slot.material is not None:
                        slot.material = _hooked(slot.material, image, rect, fb)


def _bake(surface, w_lo, w_hi, ground, ground_bounds, fb, folder):
    """The depth image under one water surface and the world rectangle it covers, or (None, None)
    where no geometry lies under it."""
    import numpy as np
    if ground is None:
        return None, None
    g_lo, g_hi = ground_bounds
    x0, y0 = max(w_lo[0], g_lo[0]), max(w_lo[1], g_lo[1])
    x1, y1 = min(w_hi[0], g_hi[0]), min(w_hi[1], g_hi[1])
    if x1 <= x0 or y1 <= y0:
        return None, None
    texel = max(MIN_TEXEL, max(x1 - x0, y1 - y0) / MAX_TEXELS)
    nx, ny = max(int(np.ceil((x1 - x0) / texel)), 2), max(int(np.ceil((y1 - y0) / texel)), 2)
    rect = (float(x0), float(y0), nx * texel, ny * texel)
    down = Vector((0.0, 0.0, -1.0))
    above = float(w_hi[2]) + 1.0
    pixels = np.zeros((ny, nx, 4), np.float32)
    for row in range(ny):
        y = y0 + (row + 0.5) * texel
        for col in range(nx):
            x = x0 + (col + 0.5) * texel
            hit, _, _, _ = surface.ray_cast(Vector((x, y, above)), down)
            if hit is None:
                continue
            below, _, _, _ = ground.ray_cast(hit + Vector((0.0, 0.0, -1e-4)), down)
            d = DEEP if below is None else hit.z - below.z
            pixels[row, col] = (d, d, d, 1.0)
    key = hashlib.sha256(np.array(rect, np.float64).tobytes() + pixels.tobytes()).hexdigest()[:16]
    cache = fb.__dict__.setdefault("water_depths", {})
    if key not in cache:
        path = folder / "textures" / "water" / f"{key}.exr"
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = bpy.data.images.new(f"water {key}", nx, ny, alpha=True, float_buffer=True)
            tmp.pixels.foreach_set(pixels.ravel())
            tmp.filepath_raw = str(path)
            tmp.file_format = "OPEN_EXR"
            tmp.save()
            bpy.data.images.remove(tmp)
        img = bpy.data.images.load(str(path), check_existing=False)
        img.name = f"Water depth {key}"
        img.colorspace_settings.name = "Non-Color"
        img.alpha_mode = "CHANNEL_PACKED"
        cache[key] = img
    return cache[key], rect


def _hooked(mat, image, rect, fb):
    """The material with the depth image feeding its Base Material's depth input; a copy where the
    material already takes another depth image."""
    group = next((n for n in mat.node_tree.nodes if n.type == "GROUP" and n.node_tree is not None
                  and DEPTH_INPUT in n.inputs), None)
    if group is None:
        return mat
    key = image.name if image is not None else "deep"
    hooked = fb.__dict__.setdefault("water_hooked", {})
    if mat.name in hooked:
        if hooked[mat.name] == key:
            return mat
        mat = mat.copy()
        group = next(n for n in mat.node_tree.nodes if n.type == "GROUP" and DEPTH_INPUT in n.inputs)
    hooked[mat.name] = key
    group.inputs[BAKED_INPUT].default_value = 1.0   # measured: deep where there is no image
    _refract(mat, group)
    if image is None:
        return mat
    from .nodes import Graph
    g = Graph(mat.node_tree)
    x0, y0, w, h = rect
    pos = (g.node("ShaderNodeNewGeometry"), "Position")
    uv = g.vmath("MULTIPLY_ADD", pos, (1.0 / w, 1.0 / h, 0.0), (-x0 / w, -y0 / h, 0.0))
    tex = g.node("ShaderNodeTexImage", image=image, interpolation="Linear", extension="CLIP", Vector=uv)
    depth = g.mix((tex, "Alpha"), DEEP, (g.node("ShaderNodeSeparateColor", Color=(tex, "Color")), "Red"),
                  data_type="FLOAT")
    g.link(depth, (group, DEPTH_INPUT))
    return mat


def _refract(mat, group):
    """EEVEE draws what shows through the water refracted through its normal, as the games' grab passes
    do, instead of straight through: a Refraction BSDF in place of the Transparent one, traced in screen
    space (the Map file turns ray tracing on; build.py). Cycles keeps its BSDF."""
    from .nodes import Graph
    tree = mat.node_tree
    output = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.target == "EEVEE"), None)
    if output is None:
        return
    seen, stack, clear = set(), [output], None
    while stack and clear is None:
        node = stack.pop()
        for socket in node.inputs:
            for link in socket.links:
                n = link.from_node
                if n.type == "BSDF_TRANSPARENT":
                    clear = (n, link)
                    break
                if n.name not in seen:
                    seen.add(n.name)
                    stack.append(n)
    if clear is None:
        return
    node, link = clear
    g = Graph(tree)
    refraction = g.node("ShaderNodeBsdfRefraction", distribution="GGX", IOR=WATER_IOR, Roughness=0.0,
                        Normal=(group, REFRACT_OUTPUT))
    if TINT_OUTPUT in group.outputs:
        g.link((group, TINT_OUTPUT), (refraction, "Color"))
    tree.links.new(refraction.outputs[0], link.to_socket)
    g.set(output, "Thickness", REFRACTION_THICKNESS)
    mat.surface_render_method = "DITHERED"
    mat.use_raytrace_refraction = True
    mat.thickness_mode = "SLAB"
