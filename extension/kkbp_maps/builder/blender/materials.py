"""Base Materials, Variant Materials, the Grade and each Map Variant's light, as node graphs (D9, D13,
ADR 0002, 0008, 0020, 0021).

- A **Base Material** is a node group per game material (`.KKM <name> <hash8>`), built from its Shader
  Tier's model. Its outputs: the BSDF (the direct light and Cycles' whole surface), and the surface
  values the indirect light needs: Alpha, Albedo, Metallic, Smoothness, Occlusion, Normal (world) and
  Reflections (1 where the probe reflection applies).
- A Map Variant's **light** is a node group (`.KKM Light <Map Variant>`) that adds Unity Standard's
  indirect light to the direct light: the lightmap or the ambient, and the reflection, then the fog and
  the Grade. Per-object values (lightmap tile, scale-offset and UV set, reflection probe) are object
  properties it reads through Attribute nodes.
- A **Variant Material** wraps the two: EEVEE gets Shader to RGB of the BSDF, through the light group,
  emitted; Cycles gets the BSDF, ungraded (ADR 0008).

Colours are as the game serialized them; a linear-space Unity converts colour properties to linear
before its shaders see them, and so does `linear()` here.
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy

from .. import look, shaders
from ..games import light_convention
from ..plan import map_origin
from ..reach import match_distance
from .nodes import Graph, io, new_group

PROP_TILE = "kkbp_maps_lightmap_tile"
PROP_SCALE_OFFSET = "kkbp_maps_lightmap_scale_offset"
PROP_UV = "kkbp_maps_lightmap_uv"
PROP_PROBE = "kkbp_maps_reflection_probe"
PROP_REALTIME_GI = "kkbp_maps_realtime_gi"   # 1 where the game adds real-time GI (ADR 0025)
PROP_HASH = "kkbp_maps_hash"

UV0, UV1 = "UVMap", "Lightmap"
COLOR_SPACE = {"srgb": "sRGB", "linear": "Non-Color"}
OPAQUE_QUEUE = 2500       # Unity's last opaque queue: [ImageEffectOpaque] effects such as GlobalFog end here
SPECCUBE_LOD_STEPS = 6   # UnityStandardConfig: the mip a fully rough surface samples
EXTENSION = {"repeat": "REPEAT", "clamp": "EXTEND", "mirror": "MIRROR", "mirror_once": "MIRROR"}
INTERPOLATION = {"point": "Closest", "bilinear": "Linear", "trilinear": "Linear"}
COLOR_SPACE_DOUBLE = 4.59479380  # unity_ColorSpaceDouble in a linear project
DIELECTRIC_SPEC = 0.04


def linear(c: float) -> float:
    """Unity's GammaToLinearSpace for one colour channel (the sRGB curve)."""
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def linear_rgb(color) -> tuple[float, float, float]:
    return tuple(linear(float(x)) for x in color[:3])


# --- images ------------------------------------------------------------------------------------

class Images:
    """The images of one file of the Map Library, loaded from the Library's textures folder. A texture
    file is copied there from its Map Bundle once. The paths are absolute while the file is built, and
    made relative when it is saved, so the Map Library can move."""

    def __init__(self, library: Path):
        self.library = library
        self.loaded: dict[str, bpy.types.Image] = {}

    def library_file(self, bundle, texture_id: str) -> Path:
        t = bundle.textures[texture_id]
        path = self.library / "textures" / f"{texture_id}.{t['format']}"
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            _copy(bundle.texture_path(texture_id), path)
        return path

    def get(self, bundle, texture_id: str) -> bpy.types.Image:
        img = self.loaded.get(texture_id)
        if img is None:
            t = bundle.textures[texture_id]
            path = self.library_file(bundle, texture_id)
            img = bpy.data.images.load(str(path), check_existing=False)
            img.name = t["name"] or texture_id
            img.colorspace_settings.name = COLOR_SPACE[t["color_space"]]
            img.alpha_mode = "CHANNEL_PACKED"
            img[PROP_HASH] = texture_id
            self.loaded[texture_id] = img
        return img

    def mips(self, bundle, texture_id: str, levels: int = SPECCUBE_LOD_STEPS) -> list[bpy.types.Image]:
        """An environment map and its mip chain, each level half the size of the one before, written once
        to textures/mips/<id>.mip<k>.exr. Level 0 is the map itself."""
        chain = [self.get(bundle, texture_id)]
        folder = self.library / "textures" / "mips"
        for k in range(1, levels + 1):
            key = f"mip:{texture_id}:{k}"
            img = self.loaded.get(key)
            if img is None:
                path = folder / f"{texture_id}.mip{k}.exr"
                if not path.is_file():
                    folder.mkdir(parents=True, exist_ok=True)
                    src = chain[0]
                    tmp = src.copy()
                    tmp.scale(max(src.size[0] >> k, 4), max(src.size[1] >> k, 2))
                    tmp.filepath_raw = str(path)
                    tmp.file_format = "OPEN_EXR"
                    tmp.save()
                    bpy.data.images.remove(tmp)
                img = bpy.data.images.load(str(path), check_existing=False)
                img.name = f"{chain[0].name} mip {k}"
                img.colorspace_settings.name = chain[0].colorspace_settings.name
                img[PROP_HASH] = f"{texture_id}.mip{k}"
                self.loaded[key] = img
            chain.append(img)
        return chain

    def udim(self, bundle, name: str, tiles: dict[int, str]) -> bpy.types.Image:
        """A UDIM image whose tiles (UDIM number -> texture id) may differ in size. Its tile files are
        copies named <name>.<UDIM>.<format> in textures/lightmaps/."""
        key = f"udim:{name}"
        if key in self.loaded:
            return self.loaded[key]
        folder = self.library / "textures" / "lightmaps"
        folder.mkdir(parents=True, exist_ok=True)
        fmt = None
        for number, tid in sorted(tiles.items()):
            fmt = bundle.textures[tid]["format"]
            target = folder / f"{name}.{number}.{fmt}"
            if not target.is_file():
                _copy(bundle.texture_path(tid), target)
        first = min(tiles)
        img = bpy.data.images.load(str(folder / f"{name}.{first}.{fmt}"), check_existing=False)
        img.source = "TILED"
        img.filepath = str(folder / f"{name}.<UDIM>.{fmt}")
        for number in sorted(tiles):
            if not any(t.number == number for t in img.tiles):
                img.tiles.new(tile_number=number)
        img.reload()
        img.name = name
        img.colorspace_settings.name = "Non-Color"
        img.alpha_mode = "CHANNEL_PACKED"
        self.loaded[key] = img
        return img


def _copy(source: Path, target: Path):
    import shutil
    tmp = target.with_name(target.name + ".partial")
    shutil.copyfile(source, tmp)
    tmp.replace(target)


def image_node(g: Graph, img, record: dict | None, uv, slot=None):
    """An Image Texture node sampling `img` at `uv`, through the material slot's offset and scale."""
    if slot is not None and (slot["scale"] != [1.0, 1.0] or slot["offset"] != [0.0, 0.0]):
        uv = g.vmath("MULTIPLY_ADD", uv, (*slot["scale"], 1.0), (*slot["offset"], 0.0))
    ext = EXTENSION[record["wrap"][0]] if record else "REPEAT"
    interp = INTERPOLATION[record["filter"]] if record else "Linear"
    return g.node("ShaderNodeTexImage", image=img, interpolation=interp, extension=ext, Vector=uv)


# --- the Grade --------------------------------------------------------------------------------

def _srgb_encode(g: Graph, color):
    """AmplifyColor's LinearToGammaSpace: max(1.055·x^(1/2.4) − 0.055, 0), per channel."""
    sep = g.node("ShaderNodeSeparateColor", Color=color)
    chans = []
    for c in ("Red", "Green", "Blue"):
        x = g.math("MAXIMUM", (sep, c), 0.0)
        p = g.math("POWER", x, 1 / 2.4)
        chans.append(g.math("MAXIMUM", g.math("MULTIPLY_ADD", p, 1.055, -0.055), 0.0))
    return g.combine(*chans)


def _srgb_decode(g: Graph, color):
    """AmplifyColor's GammaToLinearSpace: x·(x·(x·0.305306011 + 0.682171111) + 0.012522878)."""
    sep = g.node("ShaderNodeSeparateColor", Color=color)
    chans = []
    for c in ("Red", "Green", "Blue"):
        x = (sep, c)
        inner = g.math("MULTIPLY_ADD", x, 0.305306011, 0.682171111)
        inner = g.math("MULTIPLY_ADD", x, inner, 0.012522878)
        chans.append(g.math("MULTIPLY", x, inner))
    return g.combine(*chans)


def _lut_lookup(g: Graph, image, color):
    """A 32³ AmplifyColor LUT (1024 × 32, README "The AmplifyColor LUT") read in nodes: two slices around
    blue, each bilinear from four Closest reads, so EEVEE's mipmaps never blur it (KKBP's lut_nodes)."""
    sep = g.node("ShaderNodeSeparateColor", Color=color)
    r = g.math("ADD", (sep, "Red"), 0.0, clamp=True)
    gr = g.math("ADD", (sep, "Green"), 0.0, clamp=True)
    b = g.math("ADD", (sep, "Blue"), 0.0, clamp=True)
    x = g.math("MULTIPLY", r, 31.0)
    x0 = g.math("FLOOR", x)
    fx = g.math("SUBTRACT", x, x0)
    x1 = g.math("MINIMUM", g.math("ADD", x0, 1.0), 31.0)
    y = g.math("MULTIPLY", gr, 31.0)
    y0 = g.math("FLOOR", y)
    fy = g.math("SUBTRACT", y, y0)
    y1 = g.math("MINIMUM", g.math("ADD", y0, 1.0), 31.0)
    v0 = g.math("MULTIPLY_ADD", y0, 1 / 32, 0.5 / 32)
    v1 = g.math("MULTIPLY_ADD", y1, 1 / 32, 0.5 / 32)
    blue = g.math("MULTIPLY", b, 31.0)
    low = g.math("FLOOR", blue)
    high = g.math("MINIMUM", g.math("ADD", low, 1.0), 31.0)
    frac = g.math("SUBTRACT", blue, low)
    texels = []
    for s in (low, high):
        col0 = g.math("MULTIPLY_ADD", s, 32.0, x0)
        col1 = g.math("MULTIPLY_ADD", s, 32.0, x1)
        u0 = g.math("MULTIPLY_ADD", col0, 1 / 1024, 0.5 / 1024)
        u1 = g.math("MULTIPLY_ADD", col1, 1 / 1024, 0.5 / 1024)
        reads = {}
        for name, u, v in (("00", u0, v0), ("10", u1, v0), ("01", u0, v1), ("11", u1, v1)):
            uv = g.node("ShaderNodeCombineXYZ", X=u, Y=v)
            reads[name] = (g.node("ShaderNodeTexImage", image=image, interpolation="Closest", extension="EXTEND",
                                  Vector=uv), "Color")
        row0 = g.mix(fx, reads["00"], reads["10"])
        row1 = g.mix(fx, reads["01"], reads["11"])
        texels.append(g.mix(fy, row0, row1))
    return g.mix(frac, texels[0], texels[1])


def grade_group(name: str, lut_image, blend_image=None, amount: float = 0.0) -> bpy.types.ShaderNodeTree:
    """`.KKM Grade <LUT>`: AmplifyColor on a linear colour, with no tonemapper and exposure 1 (the assumed
    Camera Profile, ADR 0010): sRGB-encode, look up the LUT, decode. With a blend LUT (KKS, Map Bundle
    0.7) both are looked up and mixed by `amount`, as AmplifyColor does when its BlendAmount isn't 0."""
    tree = bpy.data.node_groups.get(name)
    if tree is not None:
        return tree
    tree = new_group(name, inputs=[("Color", "NodeSocketColor", (0.5, 0.5, 0.5, 1.0))],
                     outputs=[("Color", "NodeSocketColor")])
    g, i, o = io(tree)
    enc = _srgb_encode(g, (i, "Color"))
    graded = _lut_lookup(g, lut_image, enc)
    if blend_image is not None and amount > 0:
        graded = g.mix(amount, graded, _lut_lookup(g, blend_image, enc))
    g.link(_srgb_decode(g, graded), (o, "Color"))
    return tree


# --- Base Materials --------------------------------------------------------------------------------

BASE_OUTPUTS = [("BSDF", "NodeSocketShader"), ("Alpha", "NodeSocketFloat"), ("Albedo", "NodeSocketColor"),
                ("Metallic", "NodeSocketFloat"), ("Smoothness", "NodeSocketFloat"),
                ("Occlusion", "NodeSocketFloat"), ("Normal", "NodeSocketVector"), ("Reflections", "NodeSocketFloat")]


def base_material(bundle, material_id: str, images: Images) -> bpy.types.ShaderNodeTree:
    """The Base Material of a game material: one node group per Content Hash in each file."""
    for tree in bpy.data.node_groups:
        if tree.get(PROP_HASH) == material_id:
            return tree
    m = bundle.materials[material_id]
    tier = shaders.tier(m["shader"])
    inputs = [("Light Tint", "NodeSocketColor", (1.0, 1.0, 1.0, 1.0))] if tier.model == "koikano" else []
    depth_aware = tier.model == "water" and tier.depth_model
    if depth_aware:
        inputs = [(WATER_DEPTH_INPUT, "NodeSocketFloat", WATER_DEEP), (WATER_BAKED_INPUT, "NodeSocketFloat", 0.0)]
    outputs = BASE_OUTPUTS + ([(WATER_TINT_OUTPUT, "NodeSocketColor"), (WATER_REFRACT_OUTPUT, "NodeSocketVector")]
                              if depth_aware else [])
    tree = new_group(f".KKM {m['name']} {material_id[:8]}", inputs=inputs, outputs=outputs)
    tree[PROP_HASH] = material_id
    tree["kkbp_maps_shader"] = m["shader"]
    tree["kkbp_maps_tier"] = tier.level
    g, tree_in, out = io(tree)
    if tier.model == "koikano":
        _koikano(g, out, tree_in, bundle, m, images)
    elif tier.model == "unlit":
        _unlit(g, out, bundle, m, tier, images)
    elif tier.model == "filter":
        _filter(g, out, bundle, m, images)
    elif tier.model == "mirror":
        _mirror(g, out, m)
    elif tier.model == "water":
        _water(g, out, bundle, m, tier, images, ((tree_in, WATER_DEPTH_INPUT), (tree_in, WATER_BAKED_INPUT)) if depth_aware else None)
    else:
        _standard(g, out, bundle, m, images, vertex_color=tier.vertex_color)
    return tree


def _texture(bundle, m, raw):
    return next((t for t in m["textures"] if t["raw"] == raw), None)


def _sample(g, bundle, m, raw, images, uv, tiling_of=None):
    """A texture slot's sample; with `tiling_of`, at another slot's scale and offset: Unity's Standard samples
    its normal, metallic, occlusion, emission and detail-mask maps with _MainTex_ST, whatever their own
    tiling, and its detail normal map with _DetailAlbedoMap_ST."""
    slot = _texture(bundle, m, raw)
    if slot is None:
        return None
    if tiling_of is not None and _texture(bundle, m, tiling_of) is not None:
        other = _texture(bundle, m, tiling_of)
        slot = {**slot, "scale": other["scale"], "offset": other["offset"]}
    img = images.get(bundle, slot["texture"])
    return image_node(g, img, bundle.textures[slot["texture"]], uv, slot)


def _uv(g, name=UV0):
    return (g.node("ShaderNodeUVMap", uv_map=name), "UV")


def _standard(g: Graph, out, bundle, m, images, vertex_color: bool = False):
    """Unity's Standard shader by its fixed rules (D13): metallic setup, albedo alpha or metallic alpha
    smoothness, normal and detail maps, occlusion, emission, cutout. Parallax is left out. With
    `vertex_color` (ProBuilder's Standard Vertex Color) the albedo is multiplied by the mesh's colour."""
    kw = set(m["keywords"])
    fl, co = m["floats"], m["colors"]
    uv = _uv(g)
    color = co.get("_Color", [1.0, 1.0, 1.0, 1.0])
    main = _sample(g, bundle, m, "_MainTex", images, uv)
    albedo = g.rgb(linear_rgb(color))
    if main is not None:
        albedo = g.mix(1.0, albedo, (main, "Color"), blend_type="MULTIPLY")
    if vertex_color:   # the colour as stored; the look check says whether ProBuilder decodes it
        vc = g.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="color0")
        albedo = g.mix(1.0, albedo, (vc, "Color"), blend_type="MULTIPLY")
    smooth_from_albedo = fl.get("_SmoothnessTextureChannel", 0.0) >= 0.5
    if main is not None and not smooth_from_albedo:
        alpha = g.math("MULTIPLY", (main, "Alpha"), float(color[3]))
    else:
        alpha = g.value(float(color[3]))

    if "_DETAIL_MULX2" in kw:
        uv_detail = _uv(g, UV1) if fl.get("_UVSec", 0.0) >= 0.5 else uv
        detail = _sample(g, bundle, m, "_DetailAlbedoMap", images, uv_detail)
        mask_tex = _sample(g, bundle, m, "_DetailMask", images, uv, tiling_of="_MainTex")
        mask = (mask_tex, "Alpha") if mask_tex is not None else 1.0
        if detail is not None:
            doubled = g.mix(1.0, (detail, "Color"), (COLOR_SPACE_DOUBLE,) * 3 + (1.0,), blend_type="MULTIPLY")
            factor = g.mix(mask, (1.0, 1.0, 1.0, 1.0), doubled)
            albedo = g.mix(1.0, albedo, factor, blend_type="MULTIPLY")

    gloss_map = _sample(g, bundle, m, "_MetallicGlossMap", images, uv, tiling_of="_MainTex") if "_METALLICGLOSSMAP" in kw else None
    if gloss_map is not None:
        metallic = (g.node("ShaderNodeSeparateColor", Color=(gloss_map, "Color")), "Red")
        source = (main, "Alpha") if smooth_from_albedo and main is not None else (gloss_map, "Alpha")
        smoothness = g.math("MULTIPLY", source, fl.get("_GlossMapScale", 1.0))
    else:
        metallic = g.value(fl.get("_Metallic", 0.0))
        if smooth_from_albedo and main is not None:
            smoothness = g.math("MULTIPLY", (main, "Alpha"), fl.get("_GlossMapScale", 1.0))
        else:
            smoothness = g.value(fl.get("_Glossiness", 0.5))

    normal = (g.node("ShaderNodeNewGeometry"), "Normal")
    bump = _sample(g, bundle, m, "_BumpMap", images, uv, tiling_of="_MainTex") if "_NORMALMAP" in kw else None
    detail_bump = None
    if "_DETAIL_MULX2" in kw:
        uv_detail = _uv(g, UV1) if fl.get("_UVSec", 0.0) >= 0.5 else uv
        detail_bump = _sample(g, bundle, m, "_DetailNormalMap", images, uv_detail, tiling_of="_DetailAlbedoMap")
    if bump is not None or detail_bump is not None:
        tangent = _tangent_normal(g, bump, fl.get("_BumpScale", 1.0))
        if detail_bump is not None:
            mask_tex = _sample(g, bundle, m, "_DetailMask", images, uv, tiling_of="_MainTex")
            detail_t = _tangent_normal(g, detail_bump, fl.get("_DetailNormalMapScale", 1.0))
            if mask_tex is not None:
                detail_t = g.mix((mask_tex, "Alpha"), (0.0, 0.0, 1.0), detail_t, data_type="VECTOR")
            tangent = _blend_normals(g, tangent, detail_t)
        encoded = g.vmath("MULTIPLY_ADD", tangent, (0.5, 0.5, 0.5), (0.5, 0.5, 0.5))
        normal = (g.node("ShaderNodeNormalMap", uv_map=UV0, Color=encoded), "Normal")

    occlusion = 1.0
    occ = _sample(g, bundle, m, "_OcclusionMap", images, uv, tiling_of="_MainTex")
    if occ is not None:
        green = (g.node("ShaderNodeSeparateColor", Color=(occ, "Color")), "Green")
        occlusion = g.math("MULTIPLY_ADD", g.math("SUBTRACT", green, 1.0), fl.get("_OcclusionStrength", 1.0), 1.0)

    emission = (0.0, 0.0, 0.0, 1.0)
    if "_EMISSION" in kw:
        e = co.get("_EmissionColor", [0.0, 0.0, 0.0, 1.0])
        emission = g.rgb(linear_rgb(e))
        etex = _sample(g, bundle, m, "_EmissionMap", images, uv, tiling_of="_MainTex")
        if etex is not None:
            emission = g.mix(1.0, emission, (etex, "Color"), blend_type="MULTIPLY")

    if m["blend_mode"] == "cutout":
        alpha = g.math("GREATER_THAN", alpha, fl.get("_Cutoff", 0.5) - 1e-6)
    elif m["blend_mode"] == "opaque":
        alpha = 1.0

    roughness = g.math("SUBTRACT", 1.0, smoothness)
    specular = 0.0 if "_SPECULARHIGHLIGHTS_OFF" in kw else 0.5
    bsdf = g.node("ShaderNodeBsdfPrincipled", **{"Base Color": albedo, "Metallic": metallic, "Roughness": roughness,
                                                  "Normal": normal, "Emission Color": emission,
                                                  "Emission Strength": 1.0, "Specular IOR Level": specular})
    g.link(bsdf, (out, "BSDF"))
    for key, value in (("Alpha", alpha), ("Albedo", albedo), ("Metallic", metallic), ("Smoothness", smoothness),
                       ("Occlusion", occlusion), ("Normal", normal),
                       ("Reflections", 0.0 if "_GLOSSYREFLECTIONS_OFF" in kw else 1.0)):
        g.set(out, key, value)


def _koikano(g: Graph, out, tree_in, bundle, m, images):
    """Koikano/main_item_map as KKS's globals leave it (games.KOIKANO, transcribed from its ForwardBase
    program): the colour mask's mix of _Color to _Color4 over the main texture, times the Map Variant's
    light tint (the group's input, plan.koikano_tint), lit as Unity's Standard with metallic 0 and
    smoothness 0, with its DXT5nm _NormalMap; alpha-tested at _Cutoff."""
    co, fl = m["colors"], m["floats"]
    uv = _uv(g)
    main = _sample(g, bundle, m, "_MainTex", images, uv)
    mask = _sample(g, bundle, m, "_ColorMask", images, uv)   # unset: black, so _Color4 alone

    def col(name):
        return g.rgb(linear_rgb(co.get(name, [1.0, 1.0, 1.0, 1.0])))
    if mask is not None:
        ch = g.node("ShaderNodeSeparateColor", Color=(mask, "Color"))
        r, gg, b = (ch, "Red"), (ch, "Green"), (ch, "Blue")
        c = g.mix(r, g.rgb((1.0, 1.0, 1.0)), col("_Color"))
        c = g.mix(gg, c, col("_Color2"))
        c = g.mix(b, c, col("_Color3"))
        rest = g.math("SUBTRACT", 1.0, g.math("MAXIMUM", g.math("MAXIMUM", r, gg), b))
        colors = g.mix(rest, c, col("_Color4"))
    else:
        colors = col("_Color4")
    albedo = colors if main is None else g.mix(1.0, (main, "Color"), colors, blend_type="MULTIPLY")
    albedo = g.mix(1.0, albedo, (tree_in, "Light Tint"), blend_type="MULTIPLY")
    alpha = g.math("GREATER_THAN", (main, "Alpha") if main is not None else 1.0, fl.get("_Cutoff", 0.5) - 1e-6)

    normal = (g.node("ShaderNodeNewGeometry"), "Normal")
    nm = _sample(g, bundle, m, "_NormalMap", images, uv)
    if nm is not None:   # DXT5nm: x from R · A, y from G; scaled by _BumpScale
        ch = g.node("ShaderNodeSeparateColor", Color=(nm, "Color"))
        scale = fl.get("_BumpScale", 1.0)
        x = g.math("MULTIPLY", g.math("MULTIPLY_ADD", g.math("MULTIPLY", (ch, "Red"), (nm, "Alpha")), 2.0, -1.0), scale)
        y = g.math("MULTIPLY", g.math("MULTIPLY_ADD", (ch, "Green"), 2.0, -1.0), scale)
        z = g.math("SQRT", g.math("MAXIMUM", g.math("SUBTRACT", 1.0, g.math("ADD", g.math("MULTIPLY", x, x),
                                                                              g.math("MULTIPLY", y, y))), 0.0))
        tangent = g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=z)
        encoded = g.vmath("MULTIPLY_ADD", (tangent, "Vector"), (0.5, 0.5, 0.5), (0.5, 0.5, 0.5))
        normal = (g.node("ShaderNodeNormalMap", uv_map=UV0, Color=encoded), "Normal")
    bsdf = g.node("ShaderNodeBsdfPrincipled", **{"Base Color": albedo, "Metallic": 0.0, "Roughness": 1.0,
                                                  "Normal": normal, "Specular IOR Level": 0.5})
    g.link(bsdf, (out, "BSDF"))
    for key, value in (("Alpha", alpha), ("Albedo", albedo), ("Metallic", 0.0), ("Smoothness", 0.0),
                       ("Occlusion", 1.0), ("Normal", normal), ("Reflections", 1.0)):
        g.set(out, key, value)


# The depth of water a see-through water surface is drawn as covering, in metres: Lux Water absorbs what
# lies behind it by its _Density over the depth it sees through, which a surface in Blender can't measure.
# Fitted on the KKS Golden Maps' captures 2026-11-26 (2, 5 and 15 tried; aquariuminside's ΔE 8.4 with
# the tier's constant alpha, 6.5 at 5).
WATER_DEPTH = 5.0


WATER_DEPTH_INPUT = "Water Depth"   # water.DEPTH_INPUT: metres of water straight down from the surface
WATER_BAKED_INPUT = "Water Depth Baked"   # water.BAKED_INPUT: 1 where the depth was measured, else the flat rule
WATER_DEEP = 1000.0                 # water.DEEP
OVER_GRADE_OUTPUT = "Over the Grade"   # the light group's ungraded colour above 1 (variant_light)
WATER_TINT_OUTPUT = "Water Transmission Tint"   # what the refracted scene is multiplied by (water._refract)
WATER_REFRACT_OUTPUT = "Water Refraction Normal"  # the normal it is refracted through
# The games bend what shows through by a screen-space offset, far more than a surface this smooth refracts;
# the refraction's normal is the waves' at this many times their strength. Fitted on hoteloutside's pool.
RIPPLE_GAIN = 6.0
RIPPLE_SIZE = 4.0   # metres the river's normal map spans in world space
GRAZING = 0.05                      # the least |N·V| the depth along the view is divided by


# Sea foam where the water is shallow: the band of vertical depth it fades out over, and its
# colour, which the captures show near white. Fitted on hoteloutside's captures (0.5, 1 and 2 m tried).
FOAM_BAND = 1.0
FOAM_ALBEDO = 0.8


def game_position(g: Graph, bundle):
    """The shaded point in the game's space, for what the game lays out in world space (waves, foam, depth
    images, reflection boxes, height fog): Blender's position plus the Map's origin (ADR 0047)."""
    pos = (g.node("ShaderNodeNewGeometry"), "Position")
    origin = map_origin(bundle)
    return g.vmath("ADD", pos, origin) if any(origin) else pos


def _water_waves(g: Graph, bundle, m, images, gain: float = 1.0):
    """A NatureManufacture river's normal map (_WaterNormal, xy in alpha and green as Unity's DXT5nm),
    scaled by _NormalScale and `gain`, as a world normal of water lying flat, the map laid out in world
    space RIPPLE_SIZE metres across (the river's own UVs stretch it over the whole pool); None where it
    has none."""
    slot = _texture(bundle, m, "_WaterNormal")
    if slot is None:
        return None
    img = images.get(bundle, slot["texture"])
    size = look.number("ripple_size", RIPPLE_SIZE)
    uv = g.vmath("MULTIPLY", game_position(g, bundle), (1.0 / size, 1.0 / size, 0.0))
    tex = g.node("ShaderNodeTexImage", image=img, interpolation="Linear", extension="REPEAT", Vector=uv)
    k = m["floats"].get("_NormalScale", 1.0) * gain
    x = g.math("MULTIPLY", g.math("MULTIPLY_ADD", (tex, "Alpha"), 2.0, -1.0), k)
    y = g.math("MULTIPLY", g.math("MULTIPLY_ADD", (g.node("ShaderNodeSeparateColor", Color=(tex, "Color")), "Green"),
                                  2.0, -1.0), k)
    return g.vmath("NORMALIZE", g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=1.0))


def _lux_waves(g: Graph, bundle, m, images):
    """Lux Water's waves: its normal map sampled in three layers, each laid out in world space at
    _BumpTiling[k] · _BumpTiling.w per metre, turned by _BumpRotation[k] degrees and scaled by _BumpScale[k], their x and y
    added, as a world normal of water lying flat; None without one."""
    slot = _texture(bundle, m, "_BumpMap")
    vec = m.get("vectors", {})
    if slot is None or "_BumpTiling" not in vec:
        return None
    img = images.get(bundle, slot["texture"])
    tiling, scale, turn = vec["_BumpTiling"], vec.get("_BumpScale", [1.0, 1.0, 1.0]), vec.get("_BumpRotation", [0.0] * 3)
    pos = game_position(g, bundle)
    overall = tiling[3] if len(tiling) > 3 else 1.0   # _BumpTiling.w scales all three, as _BumpSpeed.w their speeds
    xs, ys = [], []
    for layer in range(3):
        if not scale[layer]:
            continue
        a = math.radians(turn[layer])
        t = tiling[layer] * overall
        uv = g.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS", Angle=a,
                    Vector=g.vmath("MULTIPLY", pos, (t, t, 0.0)))
        tex = g.node("ShaderNodeTexImage", image=img, interpolation="Linear", extension="REPEAT", Vector=(uv, "Vector"))
        ch = g.node("ShaderNodeSeparateColor", Color=(tex, "Color"))
        xs.append(g.math("MULTIPLY", g.math("MULTIPLY_ADD", (ch, "Red"), 2.0, -1.0), scale[layer]))
        ys.append(g.math("MULTIPLY", g.math("MULTIPLY_ADD", (ch, "Green"), 2.0, -1.0), scale[layer]))
    if not xs:
        return None
    x, y = xs[0], ys[0]
    for a, b in zip(xs[1:], ys[1:]):
        x, y = g.math("ADD", x, a), g.math("ADD", y, b)
    return g.vmath("NORMALIZE", g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=1.0))


def _water_foam(g: Graph, bundle, m, images, depth, baked):
    """Lux Water's foam where the water is shallow: its foam mask (_MainTex's alpha, mapped by world
    position at _FoamTiling) over a band FOAM_BAND deep at the shore; 0 where the depth wasn't measured."""
    slot = _texture(bundle, m, "_MainTex")
    if slot is None or not m["floats"].get("_FoamEnabled", 0.0):
        return None
    img = images.get(bundle, slot["texture"])
    tiling = m["floats"].get("_FoamTiling", 1.0)
    uv = g.vmath("MULTIPLY", game_position(g, bundle), (tiling, tiling, 0.0))
    tex = g.node("ShaderNodeTexImage", image=img, interpolation="Linear", extension="REPEAT", Vector=uv)
    shore = g.math("SUBTRACT", 1.0, g.math("DIVIDE", depth, FOAM_BAND), clamp=True)
    edge = g.math("MULTIPLY", shore, shore)
    mask = g.math("MULTIPLY_ADD", (tex, "Alpha"), 2.0, edge)                 # the mask, widened at the edge
    return g.math("MULTIPLY", g.math("MULTIPLY", g.math("MINIMUM", mask, 1.0), shore), baked)


def _water(g: Graph, out, bundle, m, tier, images, depth=None):
    """Water as a smooth surface of one colour, partly see-through (shaders._water): its alpha is the
    tier's, or 1 − exp(−density · WATER_DEPTH) where the tier names a density property.

    With `depth` (blender/water.py: the measured depth straight down, and 1
    where it was measured) it shades by the depth along the view, d = depth / |N·V|. Lux Water absorbs,
    alpha 1 − exp(−density · d), adds its translucency to the direct light, and foams at the shore; a
    NatureManufacture river mixes its deep and shallow colours by shallow = saturate((d +
    _ShalowDepth)^_ShalowFalloff), shows what is under it by 1 − shallow, brightened by its translucency,
    and ripples by its normal map. The reflection lies over the water whole, and what shows through is
    refracted (water._refract). Unmeasured water keeps the flat rule."""
    color = tier.color
    fl, co = m["floats"], m["colors"]
    albedo = g.rgb(linear_rgb(co.get(color, [0.0, 0.4, 0.7, 1.0])))
    geo = g.node("ShaderNodeNewGeometry")
    normal = (geo, "Normal")
    alpha = tier.alpha
    smoothness = 0.95
    if tier.density and tier.density in fl:
        alpha = 1.0 - math.exp(-fl[tier.density] * WATER_DEPTH)
    flat_alpha = alpha
    tint = None
    direct_color = None
    if depth is not None:
        depth, baked = depth
        nv = g.math("MAXIMUM", g.math("ABSOLUTE", g.vmath("DOT_PRODUCT", normal, (geo, "Incoming"))), GRAZING)
        d = g.math("DIVIDE", depth, nv)
        if tier.depth_model == "absorb" and tier.density in fl:
            alpha = g.math("SUBTRACT", 1.0, g.math("EXPONENT", g.math("MULTIPLY", d, -fl[tier.density])))
            if "_TranslucencyColor" in co:   # the sun or moon scattered back through the waves: direct light only
                k = fl.get("_TranslucencyIntensity", 1.0)
                scatter = g.rgb(tuple(k * c for c in linear_rgb(co["_TranslucencyColor"])))
                direct_color = g.mix(baked, albedo, g.mix(1.0, albedo, scatter, blend_type="ADD"))
        elif tier.depth_model == "river":
            shallow = g.math("POWER", g.math("ADD", d, fl.get("_ShalowDepth", 0.7)), fl.get("_ShalowFalloff", 0.0),
                             clamp=True)
            albedo = g.mix(g.math("MULTIPLY", shallow, baked), albedo,
                           g.mix(shallow, g.rgb(linear_rgb(co.get("_DeepColor", [0.0, 0.0, 0.0, 1.0]))), albedo))
            alpha = g.math("SUBTRACT", 1.0, shallow)
            # its translucency brightens what shows through: 1 + power, the shallow one by the shallow mask
            k = g.math("MULTIPLY_ADD", shallow, fl.get("_WaterShalowTranslucencyPower", 0.0),
                       g.math("MULTIPLY", g.math("SUBTRACT", 1.0, shallow), fl.get("_WaterDeepTranslucencyPower", 0.0)))
            k = g.math("ADD", k, 1.0)
            tint = g.combine(k, k, k)
        alpha = g.mix(baked, flat_alpha, alpha, data_type="FLOAT")
        waves = _water_waves(g, bundle, m, images) if tier.depth_model == "river" else None
        if tier.depth_model == "absorb":
            waves = _lux_waves(g, bundle, m, images)
            if waves is not None:   # only where the depth was measured: water lying open, not a tank's glass
                waves = g.mix(baked, normal, waves, data_type="VECTOR")
        refract_normal = normal
        if waves is not None:
            normal = waves
            if tier.depth_model == "river":
                refract_normal = _water_waves(g, bundle, m, images, look.number("ripple_gain", RIPPLE_GAIN))
        foam = _water_foam(g, bundle, m, images, depth, baked) if tier.depth_model == "absorb" else None
        if foam is not None:
            albedo = g.mix(foam, albedo, (FOAM_ALBEDO,) * 3 + (1.0,))
            if direct_color is not None:
                direct_color = g.mix(foam, direct_color, (FOAM_ALBEDO,) * 3 + (1.0,))
            alpha = g.math("MAXIMUM", alpha, foam)
            smoothness = g.math("MULTIPLY_ADD", foam, -0.65, 0.95)
    reflections = 1.0
    if depth is not None:   # the reflection lies over the water whole, however much shows through it
        reflections = g.mix(baked, 1.0, g.math("DIVIDE", 1.0, g.math("MAXIMUM", alpha, 0.05)), data_type="FLOAT")
        if tier.depth_model == "absorb" and "_FresnelPower" in fl:
            # Lux's weight, _ReflectionStrength · (1 − N·V)^_FresnelPower, over the Standard one the
            # lighting applies, lerp(0.04, 1, (1 − N·V)^5), at the smoothness the water has
            nv_w = g.math("ABSOLUTE", g.vmath("DOT_PRODUCT", normal, (geo, "Incoming")))
            edge = g.math("SUBTRACT", 1.0, nv_w, clamp=True)
            lux = g.math("MULTIPLY", g.math("POWER", edge, fl["_FresnelPower"]), fl.get("_ReflectionStrength", 1.0))
            unity = g.math("MULTIPLY_ADD", g.math("POWER", edge, 5.0), 0.96, 0.04)
            reflections = g.math("MULTIPLY", reflections, g.math("DIVIDE", lux, unity))
    bsdf = g.node("ShaderNodeBsdfPrincipled", **{"Base Color": direct_color or albedo, "Metallic": 0.0,
                                                  "Roughness": 0.05, "Normal": normal, "Specular IOR Level": 0.5})
    g.link(bsdf, (out, "BSDF"))
    if depth is not None:
        g.set(out, WATER_TINT_OUTPUT, tint if tint is not None else (1.0, 1.0, 1.0, 1.0))
        g.set(out, WATER_REFRACT_OUTPUT, refract_normal)
    for key, value in (("Alpha", alpha), ("Albedo", albedo), ("Metallic", 0.0), ("Smoothness", smoothness),
                       ("Occlusion", 1.0), ("Normal", normal), ("Reflections", reflections)):
        g.set(out, key, value)


def _tangent_normal(g, tex, scale):
    """A standard tangent-space normal map's vector as UnpackScaleNormal makes it: x and y scaled, then z
    rebuilt from them, so a small scale flattens the normal (the stored z would keep it tilted)."""
    if tex is None:
        return (0.0, 0.0, 1.0)
    ch = g.node("ShaderNodeSeparateColor", Color=(tex, "Color"))
    x = g.math("MULTIPLY", g.math("MULTIPLY_ADD", (ch, "Red"), 2.0, -1.0), scale)
    y = g.math("MULTIPLY", g.math("MULTIPLY_ADD", (ch, "Green"), 2.0, -1.0), scale)
    z = g.math("SQRT", g.math("MAXIMUM", g.math("SUBTRACT", 1.0, g.math("ADD", g.math("MULTIPLY", x, x),
                                                                          g.math("MULTIPLY", y, y))), 0.0))
    return (g.node("ShaderNodeCombineXYZ", X=x, Y=y, Z=z), "Vector")


def _blend_normals(g, a, b):
    """Unity's BlendNormals: normalize(a.xy + b.xy, a.z · b.z)."""
    sa = g.node("ShaderNodeSeparateXYZ", Vector=a)
    sb = g.node("ShaderNodeSeparateXYZ", Vector=b)
    v = g.node("ShaderNodeCombineXYZ", X=g.math("ADD", (sa, "X"), (sb, "X")), Y=g.math("ADD", (sa, "Y"), (sb, "Y")),
               Z=g.math("MULTIPLY", (sa, "Z"), (sb, "Z")))
    return g.vmath("NORMALIZE", v)


def _unlit(g: Graph, out, bundle, m, tier, images):
    """An unlit shader: the main texture times its tint (Unity's particle shaders double it), alpha the
    product's. KK's meshes have no vertex colours, which Unity then takes as white."""
    uv = _uv(g)
    main = _sample(g, bundle, m, "_MainTex", images, uv)
    tint = m["colors"].get(tier.tint, [1.0, 1.0, 1.0, 1.0]) if tier.tint else [1.0, 1.0, 1.0, 1.0]
    k = tier.tint_scale
    color = g.rgb(tuple(k * c for c in linear_rgb(tint)))
    alpha = g.value(min(1.0, k * float(tint[3])) if main is None else k * float(tint[3]))
    if main is not None:
        color = g.mix(1.0, color, (main, "Color"), blend_type="MULTIPLY")
        alpha = g.math("MULTIPLY", (main, "Alpha"), k * float(tint[3]), clamp=True)
    if m["blend_mode"] == "opaque":
        alpha = 1.0
    elif m["blend_mode"] == "cutout":
        alpha = g.math("GREATER_THAN", alpha, m["floats"].get("_Cutoff", 0.5) - 1e-6)
    emit = g.node("ShaderNodeEmission", Color=color, Strength=1.0)
    g.link(emit, (out, "BSDF"))
    g.set(out, "Alpha", alpha)
    g.set(out, "Albedo", (0.0, 0.0, 0.0, 1.0))
    g.set(out, "Occlusion", 1.0)
    g.link((g.node("ShaderNodeNewGeometry"), "Normal"), (out, "Normal"))
    g.set(out, "Reflections", 0.0)


def _filter(g: Graph, out, bundle, m, images):
    """Xffect's heat distortion, read from its D3D11 code: the grabbed frame times _MainTex, alpha
    _MainTex's, blended over the frame, so what lies behind is multiplied by lerp(1, colour, alpha). Its
    BSDF is that Transparent BSDF, drawn as it is in both renderers: no light, no Grade of its own
    (ADR 0043). The grab is shifted by a noise texture scrolling with time, which isn't drawn."""
    main = _sample(g, bundle, m, "_MainTex", images, _uv(g))
    color = (1.0, 1.0, 1.0, 1.0)
    if main is not None:
        color = g.mix((main, "Alpha"), (1.0, 1.0, 1.0, 1.0), (main, "Color"))
    clear = g.node("ShaderNodeBsdfTransparent", Color=color)
    g.link(clear, (out, "BSDF"))
    g.set(out, "Alpha", 1.0)
    g.set(out, "Albedo", (0.0, 0.0, 0.0, 1.0))
    g.set(out, "Occlusion", 1.0)
    g.link((g.node("ShaderNodeNewGeometry"), "Normal"), (out, "Normal"))
    g.set(out, "Reflections", 0.0)


def _mirror(g: Graph, out, m):
    """A mirror (ADR 0048): a Glossy BSDF of no roughness, tinted by _Color, drawn as it is in both
    renderers like a filter. In EEVEE what it reflects is already lit and graded."""
    color = tuple(linear_rgb(m["colors"].get("_Color", [1.0, 1.0, 1.0, 1.0])))
    glossy = g.node("ShaderNodeBsdfGlossy", Color=(*color[:3], 1.0), Roughness=0.0)
    g.link(glossy, (out, "BSDF"))
    g.set(out, "Alpha", 1.0)
    g.set(out, "Albedo", (0.0, 0.0, 0.0, 1.0))
    g.set(out, "Occlusion", 1.0)
    g.link((g.node("ShaderNodeNewGeometry"), "Normal"), (out, "Normal"))
    g.set(out, "Reflections", 0.0)


# --- a Map Variant's light ----------------------------------------------------------------------------

LIGHT_INPUTS = [("Direct", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)), ("Albedo", "NodeSocketColor", (0.0, 0.0, 0.0, 1.0)),
                ("Metallic", "NodeSocketFloat", 0.0), ("Smoothness", "NodeSocketFloat", 0.0),
                ("Occlusion", "NodeSocketFloat", 1.0), ("Normal", "NodeSocketVector", (0.0, 0.0, 1.0)),
                ("Reflections", "NodeSocketFloat", 1.0), ("Additive", "NodeSocketFloat", 0.0),
                ("Opaque", "NodeSocketFloat", 1.0)]


def variant_light(bundle, variant: dict, name: str, images: Images, grade) -> bpy.types.ShaderNodeTree:
    """`.KKM Light <Map Variant>`: Unity Standard's indirect light added to the direct light, then the
    linear fog, the camera's height fog on opaque surfaces, and the Grade (ADR 0020, 0021, 0028). Takes the
    Map Variant as its Camera Profile shows it (LibraryPlan.as_shown). Outputs the graded colour, the
    ungraded one, and what the ungraded one has above 1, which the Grade's LUT can't hold (ADR 0042)."""
    tree = new_group(f".KKM Light {name}", inputs=LIGHT_INPUTS,
                     outputs=[("Color", "NodeSocketColor"), ("Ungraded", "NodeSocketColor"),
                              (OVER_GRADE_OUTPUT, "NodeSocketColor")])
    g, i, o = io(tree)
    n = (i, "Normal")
    geo = g.node("ShaderNodeNewGeometry")
    view = g.vmath("NORMALIZE", (geo, "Incoming"))
    nv = g.math("MAXIMUM", g.vmath("DOT_PRODUCT", n, view), 0.0)
    metallic, smooth = (i, "Metallic"), (i, "Smoothness")
    one_minus_refl = g.math("MULTIPLY", g.math("SUBTRACT", 1.0, metallic), 1.0 - DIELECTRIC_SPEC)
    diff_color = g.mix(1.0, (i, "Albedo"), g.combine(one_minus_refl, one_minus_refl, one_minus_refl),
                       blend_type="MULTIPLY")
    spec_color = g.mix(metallic, (DIELECTRIC_SPEC,) * 3 + (1.0,), (i, "Albedo"))

    gi = _ambient(g, variant["ambient"], n)
    lm_set = bundle.lightmap_sets.get(variant["lightmap_set"]) if variant["lightmap_set"] else None
    if lm_set is not None:
        lm = _lightmap(g, bundle, lm_set, images, n)
        share = look.number("realtime_gi_ambient", light_convention(bundle.game).realtime_gi_ambient)
        if share:   # real-time GI no file holds, as a share of the ambient on top of the lightmap (ADR 0025)
            k = g.math("MULTIPLY", (_attribute(g, PROP_REALTIME_GI), "Fac"), share)
            lm = g.vmath("ADD", lm, g.vmath("SCALE", gi, scale=k))
        gi = g.mix(_lightmapped(g), gi, lm)
    diffuse = g.mix(1.0, diff_color, gi, blend_type="MULTIPLY")
    diffuse = g.vmath("SCALE", diffuse, scale=(i, "Occlusion"))

    perceptual = g.math("SUBTRACT", 1.0, smooth)
    env = _reflection(g, bundle, variant, images, n, view, geo, perceptual)
    roughness = g.math("MULTIPLY", perceptual, perceptual)
    reduction = g.math("DIVIDE", 1.0, g.math("MULTIPLY_ADD", roughness, roughness, 1.0))
    grazing = g.math("ADD", smooth, g.math("SUBTRACT", 1.0, one_minus_refl), clamp=True)
    fresnel_t = g.math("POWER", g.math("SUBTRACT", 1.0, nv), 5.0)
    fresnel = g.mix(fresnel_t, spec_color, g.combine(grazing, grazing, grazing))
    spec = g.mix(1.0, env, fresnel, blend_type="MULTIPLY")
    spec_k = g.math("MULTIPLY", g.math("MULTIPLY", reduction, (i, "Occlusion")), (i, "Reflections"))
    spec = g.vmath("SCALE", spec, scale=spec_k)

    lit = g.vmath("ADD", g.vmath("ADD", (i, "Direct"), diffuse), spec)
    lit = _fog(g, variant["fog"], lit, (i, "Additive"))
    lit = _height_fog(g, variant, lit, (i, "Opaque"), game_position(g, bundle))
    g.link(lit, (o, "Ungraded"))
    g.link(g.group(grade, Color=lit) if grade is not None else lit, (o, "Color"))
    over = g.vmath("MAXIMUM", g.vmath("SUBTRACT", lit, (1.0, 1.0, 1.0)), (0.0, 0.0, 0.0)) if grade is not None else None
    g.set(o, OVER_GRADE_OUTPUT, over if over is not None else (0.0, 0.0, 0.0, 1.0))
    return tree


def _attribute(g, name):
    return g.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=name)


def _lightmapped(g):
    return g.math("GREATER_THAN", (_attribute(g, PROP_TILE), "Fac"), 0.5)


def _ambient(g, ambient: dict, n):
    """The Map's ambient light at the normal: a flat colour, or the L2 probe as UnityCG's SHEval9."""
    if ambient["mode"] == "flat":   # 1F also holds a stale probe; the look check confirms the Flat colour
        c = linear_rgb(ambient["sky_color"])
        k = ambient["intensity"]
        return g.rgb(tuple(k * x for x in c))
    sh = ambient["sh"]
    s = g.node("ShaderNodeSeparateXYZ", Vector=n)
    x, y, z = (s, "X"), (s, "Y"), (s, "Z")
    b0 = g.node("ShaderNodeCombineXYZ", X=1.0, Y=y, Z=z)
    b1 = g.node("ShaderNodeCombineXYZ", X=x, Y=g.math("MULTIPLY", x, y), Z=g.math("MULTIPLY", y, z))
    b2 = g.node("ShaderNodeCombineXYZ", X=g.math("MULTIPLY_ADD", g.math("MULTIPLY", z, z), 3.0, -1.0),
                Y=g.math("MULTIPLY", x, z),
                Z=g.math("SUBTRACT", g.math("MULTIPLY", x, x), g.math("MULTIPLY", y, y)))
    chans = []
    for c in range(3):
        k = sh[9 * c:9 * c + 9]
        d0 = g.vmath("DOT_PRODUCT", b0, tuple(k[0:3]))
        d1 = g.vmath("DOT_PRODUCT", b1, tuple(k[3:6]))
        d2 = g.vmath("DOT_PRODUCT", b2, tuple(k[6:9]))
        chans.append(g.math("MAXIMUM", g.math("ADD", g.math("ADD", d0, d1), d2), 0.0))
    return g.combine(*chans)


def _lightmap(g, bundle, lm_set: dict, images: Images, n):
    """The renderer's lightmap from the set's UDIMs: lightmap UV = uv · scale + offset + its tile's place,
    times the directional term (dot(N, d − 0.5) + 0.5) / max(d.a, 1e-4) in world axes."""
    name = lm_set_name(bundle, lm_set)
    color = images.udim(bundle, name, {udim(lm["index"]): lm["color"] for lm in lm_set["lightmaps"]})
    tile = (_attribute(g, PROP_TILE), "Fac")
    so = _attribute(g, PROP_SCALE_OFFSET)
    which = (_attribute(g, PROP_UV), "Fac")
    uv = g.mix(which, _uv(g, UV0), _uv(g, UV1), data_type="VECTOR")
    t = g.math("SUBTRACT", tile, 1001.0)
    du = g.math("FLOORED_MODULO", t, 10.0)
    dv = g.math("FLOOR", g.math("DIVIDE", t, 10.0))
    sep_so = g.node("ShaderNodeSeparateXYZ", Vector=(so, "Vector"))
    scale = g.node("ShaderNodeCombineXYZ", X=(sep_so, "X"), Y=(sep_so, "Y"), Z=0.0)
    offset = g.node("ShaderNodeCombineXYZ", X=g.math("ADD", (sep_so, "Z"), du), Y=g.math("ADD", (so, "Alpha"), dv), Z=0.0)
    lm_uv = g.vmath("MULTIPLY_ADD", uv, scale, offset)
    col = g.node("ShaderNodeTexImage", image=color, interpolation="Linear", extension="EXTEND", Vector=lm_uv)
    if lm_set["mode"] != "directional":
        return (col, "Color")
    direction = images.udim(bundle, name + "_dir", {udim(lm["index"]): lm["direction"] for lm in lm_set["lightmaps"]})
    d = g.node("ShaderNodeTexImage", image=direction, interpolation="Linear", extension="EXTEND", Vector=lm_uv)
    centred = g.vmath("SUBTRACT", (d, "Color"), (0.5, 0.5, 0.5))
    term = g.math("ADD", g.vmath("DOT_PRODUCT", n, centred), 0.5)
    term = g.math("DIVIDE", term, g.math("MAXIMUM", (d, "Alpha"), 1e-4))
    return g.vmath("SCALE", (col, "Color"), scale=term)


def udim(index: int) -> int:
    return 1001 + index % 10 + 10 * (index // 10)


def lm_set_name(bundle, lm_set: dict) -> str:
    """A Lightmap Set's file name: its colour textures' hashes decide it, so a rebuild names it the same."""
    import hashlib
    ids = ",".join(lm["color"] for lm in sorted(lm_set["lightmaps"], key=lambda lm: lm["index"]))
    return f"lightmap_{hashlib.sha256(ids.encode()).hexdigest()[:16]}"


def _env_sample(g, bundle, images, texture_id, direction, mip=None):
    """The environment map along `direction`; given `mip` (a socket, 0 to SPECCUBE_LOD_STEPS), blended
    between the two levels of its mip chain either side, as a trilinear cubemap lookup is."""
    if mip is None:
        img = images.get(bundle, texture_id)
        return (g.node("ShaderNodeTexEnvironment", image=img, interpolation="Linear", Vector=direction), "Color")
    chain = images.mips(bundle, texture_id)
    out = (g.node("ShaderNodeTexEnvironment", image=chain[0], interpolation="Linear", Vector=direction), "Color")
    for k, img in enumerate(chain[1:], start=1):
        level = (g.node("ShaderNodeTexEnvironment", image=img, interpolation="Linear", Vector=direction), "Color")
        out = g.mix(g.math("SUBTRACT", mip, float(k - 1), clamp=True), out, level)
    return out


def _reflection(g, bundle, variant, images, n, view, geo, perceptual):
    """The reflection along R = reflect(−V, N): the probe the object's property names (box-projected
    where the probe says so), else the Map's reflection cubemap, at Unity's mip for the surface's
    perceptual roughness, r · (1.7 − 0.7 r) · 6, from a chain of halved maps. A Map that reflects its
    skybox but holds no cubemap of it reflects its ambient light along R (ADR 0037); a custom reflection
    left empty reflects nothing."""
    if look.get("reflection") == "off":
        return (g.rgb((0.0, 0.0, 0.0)), "Color")
    mip = g.math("MULTIPLY", g.math("MULTIPLY", perceptual, g.math("MULTIPLY_ADD", perceptual, -0.7, 1.7)),
                 float(SPECCUBE_LOD_STEPS))
    r = g.vmath("REFLECT", g.vmath("SCALE", view, scale=-1.0), n)
    refl = variant["reflection"]
    if refl["texture"] is not None:
        env = g.vmath("SCALE", _env_sample(g, bundle, images, refl["texture"], r, mip), scale=refl["intensity"])
    elif refl["source"] == "skybox":
        env = g.vmath("SCALE", _ambient(g, variant["ambient"], r), scale=refl["intensity"])
    else:
        env = (g.rgb((0.0, 0.0, 0.0)), "Color")
    probe_index = (_attribute(g, PROP_PROBE), "Fac")
    for k, probe in enumerate(refl["probes"], start=1):
        direction = r
        if probe["box_projection"]:
            direction = _box_project(g, r, game_position(g, bundle), probe)
        sample = g.vmath("SCALE", _env_sample(g, bundle, images, probe["texture"], direction, mip),
                         scale=probe["intensity"])
        chosen = g.math("COMPARE", probe_index, float(k), 0.25)
        env = g.mix(chosen, env, sample)
    return env


def _box_project(g, r, position, probe):
    """Unity's BoxProjectedCubemapDirection: the ray from the surface to the probe's box, seen from its centre."""
    c = probe["position"]
    half = [s / 2 for s in probe["box_size"]]
    box_max = tuple(c[k] + half[k] for k in range(3))
    box_min = tuple(c[k] - half[k] for k in range(3))
    rn = g.vmath("NORMALIZE", r)
    to_max = g.vmath("DIVIDE", g.vmath("SUBTRACT", box_max, position), rn)
    to_min = g.vmath("DIVIDE", g.vmath("SUBTRACT", box_min, position), rn)
    sep_r = g.node("ShaderNodeSeparateXYZ", Vector=rn)
    sep_max = g.node("ShaderNodeSeparateXYZ", Vector=to_max)
    sep_min = g.node("ShaderNodeSeparateXYZ", Vector=to_min)
    dists = []
    for axis in ("X", "Y", "Z"):
        positive = g.math("GREATER_THAN", (sep_r, axis), 0.0)
        dists.append(g.mix(positive, (sep_min, axis), (sep_max, axis), data_type="FLOAT"))
    t = g.math("MINIMUM", g.math("MINIMUM", dists[0], dists[1]), dists[2])
    hit = g.vmath("MULTIPLY_ADD", rn, g.node("ShaderNodeCombineXYZ", X=t, Y=t, Z=t), position)
    return g.vmath("SUBTRACT", hit, tuple(c))


def _fog(g, fog: dict, lit, additive):
    """Unity's linear fog by view depth, before the Grade; an additive surface fades to black (ADR 0021)."""
    if not fog["enabled"]:
        return lit
    depth = (g.node("ShaderNodeCameraData"), "View Z Depth")
    span = max(fog["end"] - fog["start"], 1e-6)
    f = g.math("DIVIDE", g.math("SUBTRACT", fog["end"], depth), span, clamp=True)
    color = g.mix(additive, g.rgb(linear_rgb(fog["color"])), (0.0, 0.0, 0.0, 1.0))
    return g.mix(f, color, lit)


def _height_fog(g, variant: dict, lit, opaque, position):
    """The camera's height fog (ADR 0028), as Unity's GlobalFog draws it over the opaque surfaces after
    they are drawn (ComputeHalfSpace, height only): with C the camera, P the surface, V = P − C and F the
    fog's top, k = 1 if C is at or below F, c1 = k(P·F + C·F), c2 = (1 − 2k)·P·F,
    g = −(density/2)|V|·(c1 − min(c2, 0)² / |V·F|), and that distance through the linear fog."""
    h = variant.get("height_fog")
    if not h:
        return lit
    fog = variant["fog"]
    geo = g.node("ShaderNodeNewGeometry")
    dist = (g.node("ShaderNodeCameraData"), "View Distance")
    toward = g.node("ShaderNodeSeparateXYZ", Vector=g.vmath("NORMALIZE", (geo, "Incoming")))
    p_f = g.math("SUBTRACT", (g.node("ShaderNodeSeparateXYZ", Vector=position), "Z"), h["top"])
    v_f = g.math("MULTIPLY", g.math("MULTIPLY", (toward, "Z"), dist), -1.0)       # V·F, V from camera to surface
    c_f = g.math("SUBTRACT", p_f, v_f)                                             # C·F
    k = g.math("LESS_THAN", c_f, 1e-9)
    c1 = g.math("MULTIPLY", k, g.math("ADD", p_f, c_f))
    c2 = g.math("MULTIPLY", g.math("MULTIPLY_ADD", k, -2.0, 1.0), p_f)
    low = g.math("MINIMUM", c2, 0.0)
    term = g.math("DIVIDE", g.math("MULTIPLY", low, low), g.math("ABSOLUTE", g.math("ADD", v_f, 1e-5)))
    depth = g.math("MULTIPLY", g.math("MULTIPLY", dist, -0.5 * h["density"]), g.math("SUBTRACT", c1, term))
    span = max(fog["end"] - fog["start"], 1e-6)
    f = g.math("DIVIDE", g.math("SUBTRACT", fog["end"], g.math("MAXIMUM", depth, 0.0)), span, clamp=True)
    f = g.math("SUBTRACT", 1.0, g.math("MULTIPLY", opaque, g.math("SUBTRACT", 1.0, f)))  # 1 where not opaque
    return g.mix(f, g.rgb(linear_rgb(fog["color"])), lit)


def height_fog_sky(g, variant: dict, color, direction):
    """The camera's height fog over a Sky Dome at infinity (ADR 0016, 0028): every direction below the
    horizon goes the whole way through the fog, so it is the fog colour; above it, a camera above the fog's
    top sees no fog. (A camera below the top would see a little near the horizon; that isn't drawn.)"""
    if not variant.get("height_fog"):
        return color
    below = g.math("LESS_THAN", (g.node("ShaderNodeSeparateXYZ", Vector=direction), "Z"), 0.0)
    return g.mix(below, color, g.rgb(linear_rgb(variant["fog"]["color"])))


# --- materials --------------------------------------------------------------------------------------

def _finish(mat, m: dict, tier):
    mat.use_backface_culling = not (m["double_sided"] or tier.double_sided)
    # Unity's shadow pass culls as the material draws: a one-sided surface casts from its front only.
    mat.use_backface_culling_shadow = mat.use_backface_culling
    mat.surface_render_method = "BLENDED" if m["blend_mode"] in ("alpha", "additive") else "DITHERED"
    mat[PROP_HASH] = m["id"]


def variant_material(bundle, material_id: str, variant_name: str, base, light, tint=None) -> bpy.types.Material:
    """The Variant Material of a Base Material in a Map Variant (ADR 0002, 0008, 0020). `tint` is the
    Map Variant's light tint, for a Base Material that takes one (Koikano's)."""
    m = bundle.materials[material_id]
    tier = shaders.tier(m["shader"])
    mat = bpy.data.materials.new(f"{m['name']}, {variant_name}")
    mat.use_nodes = True
    mat.node_tree.nodes.clear()
    g = Graph(mat.node_tree)
    b = g.group(base)
    if tint is not None and "Light Tint" in b.inputs:
        b.inputs["Light Tint"].default_value = (*tint, 1.0)
    if tier.model in ("filter", "mirror"):
        _filter_outputs(g, (b, "BSDF"))
        _finish(mat, m, tier)
        mat["kkbp_maps_variant"] = variant_name
        return mat
    rgb = g.node("ShaderNodeShaderToRGB", Shader=(b, "BSDF"))
    additive = 1.0 if m["blend_mode"] == "additive" else 0.0
    lit = g.group(light, Direct=(rgb, "Color"), Albedo=(b, "Albedo"), Metallic=(b, "Metallic"),
                  Smoothness=(b, "Smoothness"), Occlusion=(b, "Occlusion"), Normal=(b, "Normal"),
                  Reflections=(b, "Reflections"), Additive=additive,
                  Opaque=1.0 if m["render_queue"] <= OPAQUE_QUEUE else 0.0)
    color = (lit, "Color")
    if tier.model == "water" and tier.depth_model:
        # the game blends the water over what shows through it before its Grade, so light above 1 still
        # brightens the mix; graded alone, it would be held at 1 first (ADR 0042)
        color = g.vmath("ADD", color, (lit, OVER_GRADE_OUTPUT))
    _outputs(g, m, color, (b, "BSDF"), (b, "Alpha"))
    _finish(mat, m, tier)
    mat["kkbp_maps_variant"] = variant_name
    return mat


def asset_material(bundle, material_id: str, base, grade) -> bpy.types.Material:
    """A Prop's or Structure's own material: its Base Material lit by whatever scene it is in, graded
    by the Library's day Grade in EEVEE (ADR 0002), ungraded in Cycles."""
    m = bundle.materials[material_id]
    tier = shaders.tier(m["shader"])
    mat = bpy.data.materials.new(m["name"])
    mat.use_nodes = True
    mat.node_tree.nodes.clear()
    g = Graph(mat.node_tree)
    b = g.group(base)
    if tier.model in ("filter", "mirror"):
        _filter_outputs(g, (b, "BSDF"))
        _finish(mat, m, tier)
        return mat
    rgb = g.node("ShaderNodeShaderToRGB", Shader=(b, "BSDF"))
    color = (g.group(grade, Color=(rgb, "Color")), "Color") if grade is not None else (rgb, "Color")
    _outputs(g, m, color, (b, "BSDF"), (b, "Alpha"))
    _finish(mat, m, tier)
    return mat


def _outputs(g: Graph, m: dict, color, bsdf, alpha):
    """EEVEE: the colour emitted; Cycles: the BSDF. Both let what is behind show through by alpha."""
    emit = g.node("ShaderNodeEmission", Color=color, Strength=1.0)
    eevee = _with_alpha(g, m, emit, alpha)
    cycles = _with_alpha(g, m, bsdf, alpha)
    g.link(eevee, (g.node("ShaderNodeOutputMaterial", target="EEVEE", is_active_output=True), "Surface"))
    g.link(cycles, (g.node("ShaderNodeOutputMaterial", target="CYCLES"), "Surface"))


def _filter_outputs(g: Graph, bsdf):
    """A filter's Transparent BSDF in both renderers: it shows what is behind, already lit and graded."""
    g.link(bsdf, (g.node("ShaderNodeOutputMaterial", target="EEVEE", is_active_output=True), "Surface"))
    g.link(bsdf, (g.node("ShaderNodeOutputMaterial", target="CYCLES"), "Surface"))


def _with_alpha(g, m, shader, alpha):
    if m["blend_mode"] == "opaque":
        return shader
    clear = g.node("ShaderNodeBsdfTransparent")
    if m["blend_mode"] == "additive":
        # Blend One One: the background stays whole and the surface adds alpha times its colour. Black
        # emission adds nothing and lets nothing through, so the Add keeps the background exactly once.
        nothing = g.node("ShaderNodeEmission", Color=(0.0, 0.0, 0.0, 1.0), Strength=0.0)
        scaled = g.node("ShaderNodeMixShader", Fac=alpha, Shader=nothing, Shader_001=shader)
        return g.node("ShaderNodeAddShader", Shader=clear, Shader_001=scaled)
    return g.node("ShaderNodeMixShader", Fac=alpha, Shader=clear, Shader_001=shader)


def left_out_material() -> bpy.types.Material:
    """What a skipped draw's faces get: nothing drawn, no shadow."""
    mat = bpy.data.materials.get(".KKM left out")
    if mat is None:
        mat = bpy.data.materials.new(".KKM left out")
        mat.use_nodes = True
        mat.node_tree.nodes.clear()
        g = Graph(mat.node_tree)
        g.link(g.node("ShaderNodeBsdfTransparent"), (g.node("ShaderNodeOutputMaterial"), "Surface"))
        mat.surface_render_method = "DITHERED"
        mat["kkbp_maps_left_out"] = True
    return mat


def unity_light_rgb(color, intensity: float, lights_use_linear_intensity: bool) -> list[float]:
    """A Unity light's colour as the shader receives it, linear."""
    if lights_use_linear_intensity:
        return [linear(c) * intensity for c in color[:3]]
    return [linear(c * intensity) for c in color[:3]]


def point_power(color, intensity: float, light_range: float, convention, reach: float | None = None
                ) -> tuple[tuple, float]:
    """A Unity point or spot light as a Blender light's (colour, watts). A Blender light of P watts lights
    a white diffuse surface at distance d to P / (4π² d²) (measured in both renderers); Unity's to
    colour · 1 / (1 + 25 (d/range)²). They agree at d = point_reference · range, or at the light's
    `reach` into the Map where that is nearer (builder/reach.py, ADR 0038)."""
    rgb = unity_light_rgb(color, intensity, convention.lights_use_linear_intensity)
    peak = max(rgb)
    if peak <= 0 or light_range <= 0:
        return (1.0, 1.0, 1.0), 0.0
    d = match_distance(look.number("point_reference", convention.point_reference), light_range, reach)
    share = d / light_range
    falloff = 1.0 / (1.0 + 25.0 * share ** 2)
    return tuple(c / peak for c in rgb), 4.0 * math.pi ** 2 * d * d * falloff * peak


def sun_strength(color, intensity: float, lights_use_linear_intensity: bool):
    """A Unity directional light as a Blender sun's (colour, strength). Unity's diffuse is
    albedo · N·L · light; a Blender sun of strength 1 lights a white diffuse surface to 1/π."""
    if lights_use_linear_intensity:
        rgb = [linear(c) * intensity for c in color[:3]]
    else:
        rgb = [linear(c * intensity) for c in color[:3]]
    peak = max(rgb)
    if peak <= 0:
        return (1.0, 1.0, 1.0), 0.0
    return tuple(c / peak for c in rgb), math.pi * peak
