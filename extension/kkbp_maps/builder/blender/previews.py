"""Asset previews (D18): Map Variants show the game's own thumbnail, or where the game has none an EEVEE
render from inside the Map (ADR 0045), and their Worlds the same picture cut to a circle
(shapes.round_preview); Props and Structures get an EEVEE render from a fixed three-quarter camera, in a
grey world with one sun."""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from ... import compat

PREVIEW_SIZE = 256
VIEW = Vector((1.0, -1.2, 0.8)).normalized()   # from the front right, above
LENS_FOV = math.radians(39.6)                  # a 50 mm lens on a 36 mm sensor


def set_pixels(idblock, width: int, height: int, pixels):
    p = idblock.preview_ensure()
    p.image_size = (width, height)
    p.image_pixels_float = pixels


def from_image_file(idblock, path: Path, *, round_: bool = False) -> bool:
    """The preview of `idblock` from an image file; `round_` cuts it to a circle, as a World's is."""
    img = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = img.size
        if not w or not h:
            return False
        if round_:
            from .shapes import round_preview

            side, pixels = round_preview(img.pixels[:], w, h)
            set_pixels(idblock, side, side, pixels)
        else:
            set_pixels(idblock, w, h, img.pixels[:])
        return True
    finally:
        bpy.data.images.remove(img)


def _world_matrix(obj) -> Matrix:
    m = obj.matrix_basis
    while obj.parent is not None:
        m = obj.parent.matrix_basis @ obj.matrix_parent_inverse @ m
        obj = obj.parent
    return m


def _bounds(coll):
    lo, hi = Vector((math.inf,) * 3), Vector((-math.inf,) * 3)
    for obj in coll.all_objects:
        if obj.type != "MESH" or not len(obj.data.vertices):
            continue
        m = _world_matrix(obj)
        for corner in _mesh_box(obj.data):
            p = m @ corner
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return (lo, hi) if lo.x <= hi.x else None


def _mesh_box(mesh):
    import numpy as np
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    a, b = co.min(0), co.max(0)
    return [Vector((x, y, z)) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])]


def _free_images():
    """Drops the pixels every render loaded, in memory and on the GPU. Without this a whole Game's
    previews keep every texture they ever drew (KK: 6.5 GB for 1,353 previews); the next render that
    needs one loads it again from its file."""
    for img in bpy.data.images:
        if img.has_data:
            img.buffers_free()
        if hasattr(img, "gl_free"):
            img.gl_free()


def render(collections: list) -> int:
    """Renders a preview for each collection. Returns how many got one."""
    scene = bpy.data.scenes.new(".KKM preview")
    scene.render.engine = compat.eevee_engine()
    scene.render.resolution_x = scene.render.resolution_y = PREVIEW_SIZE
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.eevee.taa_render_samples = 16
    world = bpy.data.worlds.new(".KKM preview")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.3, 0.3, 0.3, 1.0)
    scene.world = world
    sun = bpy.data.objects.new(".KKM preview sun", bpy.data.lights.new(".KKM preview sun", "SUN"))
    sun.data.energy = math.pi
    sun.rotation_euler = (math.radians(50), 0.0, math.radians(30))
    cam = bpy.data.objects.new(".KKM preview camera", bpy.data.cameras.new(".KKM preview camera"))
    cam.data.lens_unit = "FOV"
    cam.data.angle = LENS_FOV
    scene.collection.objects.link(sun)
    scene.collection.objects.link(cam)
    scene.camera = cam
    done = 0
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "preview.png"
        for coll in collections:
            box = _bounds(coll)
            if box is None:
                continue
            centre = (box[0] + box[1]) / 2
            radius = max((box[1] - box[0]).length / 2, 0.01)
            distance = radius / math.sin(LENS_FOV / 2) * 1.05
            cam.location = centre + VIEW * distance
            cam.rotation_euler = (-VIEW).to_track_quat("-Z", "Y").to_euler()
            cam.data.clip_start = max(distance - radius * 2, 0.001)
            cam.data.clip_end = distance + radius * 2
            scene.collection.children.link(coll)
            try:
                scene.render.filepath = str(out)
                with bpy.context.temp_override(scene=scene):
                    bpy.ops.render.render(write_still=True, scene=scene.name)
            finally:
                scene.collection.children.unlink(coll)
            if from_image_file(coll, out):
                done += 1
            _free_images()
    for obj in (sun, cam):
        data = obj.data
        bpy.data.objects.remove(obj)
        (bpy.data.lights if isinstance(data, bpy.types.Light) else bpy.data.cameras).remove(data)
    bpy.data.scenes.remove(scene)
    bpy.data.worlds.remove(world)
    return done


def render_variants(scene, shown: list, camera=None) -> int:
    """Renders the preview of each (collection, World) in `shown`, a Map Variant the game gives no
    thumbnail, from the Map's Preview Camera if it has one (`camera`), else from inside the Map at the
    automatic viewpoint (ADR 0045, builder/viewpoint.py), with its own World and lights. Its
    World gets the same render cut to a circle. Leaves the scene's settings and visible layers as they
    were. Returns how many got one."""
    from .. import viewpoint

    if not shown:
        return 0
    layers = {lc.collection.name: lc for lc in bpy.context.view_layer.layer_collection.children}
    was = {name: lc.exclude for name, lc in layers.items()}
    r, ee = scene.render, scene.eevee
    kept = (scene.camera, scene.world, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath,
            r.film_transparent, r.image_settings.file_format, ee.taa_render_samples)
    cam = bpy.data.objects.new(".KKM preview camera", bpy.data.cameras.new(".KKM preview camera"))
    cam.data.lens = viewpoint.LENS_MM
    cam.data.clip_start, cam.data.clip_end = 0.05, 20000.0
    scene.collection.objects.link(cam)
    scene.camera = cam
    r.resolution_x, r.resolution_y = viewpoint.SIZE
    r.resolution_percentage = 100
    r.film_transparent = False
    r.image_settings.file_format = "PNG"
    ee.taa_render_samples = 16
    done = 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preview.png"
            for coll, world in shown:
                for name, lc in layers.items():
                    lc.exclude = name != coll.name
                bpy.context.view_layer.update()
                if camera is not None:
                    cam.location, cam.rotation_euler, cam.data.lens = camera.location, camera.rotation, camera.lens
                elif not _place(cam, scene, coll, viewpoint):
                    continue
                scene.world = world
                r.filepath = str(out)
                bpy.ops.render.render(write_still=True)
                if from_image_file(coll, out):
                    from_image_file(world, out, round_=True)
                    done += 1
                _free_images()
    finally:
        (scene.camera, scene.world, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath,
         r.film_transparent, r.image_settings.file_format, ee.taa_render_samples) = kept
        for name, lc in layers.items():
            lc.exclude = was[name]
        data = cam.data
        bpy.data.objects.remove(cam)
        bpy.data.cameras.remove(data)
    return done


def _place(cam, scene, coll, viewpoint) -> bool:
    boxes = []
    for obj in coll.all_objects:
        if obj.type == "MESH" and len(obj.data.vertices):
            m = _world_matrix(obj)
            pts = [m @ c for c in _mesh_box(obj.data)]
            boxes.append((tuple(min(p[i] for p in pts) for i in range(3)), tuple(max(p[i] for p in pts) for i in range(3))))
    box = viewpoint.extent(boxes)
    if box is None:
        return False
    depsgraph = bpy.context.evaluated_depsgraph_get()
    found = []
    for x, y in viewpoint.spots(box):
        hits, z = [], box[1][2] + 1.0
        while len(hits) < 64:
            hit, location, normal, *_ = scene.ray_cast(depsgraph, Vector((x, y, z)), Vector((0.0, 0.0, -1.0)))
            if not hit:
                break
            hits.append((location.z, normal.z))
            z = location.z - 0.001
        eye, room = viewpoint.floor(hits)
        if eye is None:
            found.append((x, y, None, False, []))
            continue
        lengths = []
        for turn in viewpoint.directions():
            dx, dy = viewpoint.heading(turn)
            hit, location, *_ = scene.ray_cast(depsgraph, Vector((x, y, eye)), Vector((dx, dy, 0.0)),
                                               distance=viewpoint.FAR)
            lengths.append((location - Vector((x, y, eye))).length if hit else None)
        found.append((x, y, eye, room, lengths))
    chosen = viewpoint.choose(found)
    if chosen is None:
        return False
    x, y, z, turn = chosen
    cam.location = (x, y, z)
    cam.rotation_euler = (math.pi / 2, 0.0, turn)
    return True
