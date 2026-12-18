"""Builds a Map Library from a plan, a file at a time (ADR 0022).

    build_library(plan, "out/KK Maps")                  # everything, in this Blender
    build_step(plan, "out/KK Maps", "map:map/scene/1f")  # one step, as the background build runs them

Steps: `map:<key>` writes Maps/<Map>.blend (kept as it is when its Map Bundle, the Builder and the
build's options haven't changed), `assets` writes Props.blend and Structures.blend from every Map Bundle, `finish` writes the
catalog file, build.json and the Build Report. Each file starts from Blender's factory settings, is
saved with relative image paths, and holds its own copies of everything it uses.

Run from a shell (the harness does), with this repository's extension/ on Blender's path:

    blender -b --factory-startup --python tools/blender_build.py -- --library OUT --bundles B... [--step S]
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import bpy

from ... import bundle as bundle_contract
from ... import compat
from .. import NAME, VERSION
from ..catalogs import FILE_NAME as CATALOG_FILE, catalog_file
from ..names import NameTables
from .. import preview_cameras
from .. import look
from ..plan import LibraryPlan, plan_library
from ..report import build_report, markdown
from . import materials as mats
from . import previews
from . import water
from .scene import FileBuilder, build_asset, build_map, mark_asset

STATE_FILE = "build.json"
PROPS_FILE, STRUCTURES_FILE = "Props.blend", "Structures.blend"


def steps(plan: LibraryPlan) -> list[str]:
    return [f"map:{m.key}" for m in plan.maps] + ["assets", "finish"]


def build_library(plan: LibraryPlan, library, *, previews_on: bool = True, log=print):
    for s in steps(plan):
        build_step(plan, library, s, previews_on=previews_on, log=log)


def options(plan: LibraryPlan, previews_on: bool) -> dict:
    """What a Map file depends on besides its Map Bundle: a change rebuilds it. The Builder's code and
    Name Tables count by their digest, since what they make can change while the version doesn't."""
    return {"camera": plan.camera, "previews": previews_on, "look": look.current(), "builder_code": builder_digest()}


_digest: str | None = None


def builder_digest() -> str:
    """SHA-256 of the Builder's code and the Name Tables, file by file in path order."""
    global _digest
    if _digest is None:
        package = Path(__file__).resolve().parent.parent.parent   # kkbp_maps/
        files = sorted((package / "builder").rglob("*.py")) + sorted((package / "names").glob("*.toml"))
        h = hashlib.sha256()
        for path in files:
            h.update(path.relative_to(package).as_posix().encode() + b"\0")
            h.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
        _digest = h.hexdigest()
    return _digest


def build_step(plan: LibraryPlan, library, step: str, *, previews_on: bool = True, log=print,
               not_built: dict[str, str] | None = None) -> dict:
    """Runs one step. `not_built` names the Maps the Build left out, with why, for the Build Report."""
    compat.require()
    # Absolute while building: Blender can't make a relative image path relative to the saved file.
    library = Path(library).resolve()
    library.mkdir(parents=True, exist_ok=True)
    state = _state(library, options(plan, previews_on))
    if step.startswith("map:") and plan.twin_of(step[4:]) is not None:
        log(f"{step[4:]}: the same geometry as {plan.twin_of(step[4:]).key}, built as that Map (D22)")
    elif step.startswith("map:"):
        m = plan.map_of(step[4:])
        entry = state["maps"].get(m.key)
        target = library / m.file
        if entry and entry["digest"] == m.digest and entry["file"] == m.file and target.is_file() \
                and state.get("builder") == VERSION:
            log(f"{m.key}: unchanged, kept")
            result = {"kept": True}
        else:
            result = _map_file(plan, m, library, previews_on)
            log(f"{m.key}: wrote {m.file}")
        state["maps"][m.key] = {"digest": m.digest, "file": m.file, **result}
    elif step == "assets":
        state["files"] = _asset_files(plan, library, previews_on)
        log(f"wrote {PROPS_FILE} and {STRUCTURES_FILE}")
    elif step == "finish":
        (library / CATALOG_FILE).write_text(catalog_file(plan.catalogs()), encoding="utf-8", newline="\n")
        results = {k: v for k, v in state["maps"].items()}
        results["files"] = state.get("files", {})
        report = build_report(plan, results, not_built)
        (library / "build-report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n",
                                                   encoding="utf-8", newline="\n")
        (library / "build-report.md").write_text(markdown(report), encoding="utf-8", newline="\n")
        log("wrote the catalogs and the Build Report")
    else:
        raise ValueError(f"no build step {step!r}")
    state["builder"] = VERSION
    state["schema_version"] = bundle_contract.SCHEMA_VERSION
    state["options"] = options(plan, previews_on)
    _save_state(library, state)
    return state


def _state(library: Path, opts: dict) -> dict:
    try:
        state = json.loads((library / STATE_FILE).read_text(encoding="utf-8"))
        if state.get("builder") == VERSION and state.get("schema_version") == bundle_contract.SCHEMA_VERSION \
                and state.get("options") == opts:
            state.setdefault("maps", {})
            return state
    except (OSError, ValueError):
        pass
    return {"maps": {}}


def _save_state(library: Path, state: dict):
    tmp = library / (STATE_FILE + ".partial")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(library / STATE_FILE)


# --- files ------------------------------------------------------------------------------------------

def _new_file():
    bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
    scene = bpy.context.scene
    scene.render.engine = compat.eevee_engine()
    scene.view_settings.view_transform = "Standard"  # D4
    scene.view_settings.look = "None"
    bpy.context.preferences.filepaths.save_version = 0
    return scene


def _save(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    _clear_file_browsers()
    _hide_relationship_lines()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)


def _hide_relationship_lines():
    """Turns off the dashed lines from each child to its parent in every 3D Viewport: a Map Variant's
    objects hang under empties, and the lines cross the whole Map."""
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.overlay.show_relationship_lines = False


def _clear_file_browsers():
    """Empties the folder of every File Browser in the file's screens. The factory startup's Shading
    workspace has one, pointed at the user's home folder, which would otherwise be saved into every
    file and name the user to anyone the library is shared with. Blender picks a folder again when
    the browser is next shown."""
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "FILE_BROWSER" and space.params is not None:
                    space.params.directory = b""


def _map_file(plan: LibraryPlan, m, library: Path, previews_on: bool) -> dict:
    scene = _new_file()
    fb = FileBuilder(mats.Images(library))
    collections = build_map(plan, m, fb)
    if any(t.interface.items_tree.get(mats.WATER_BAKED_INPUT) for t in bpy.data.node_groups):
        scene.eevee.use_raytracing = True   # depth water's refraction is traced in screen space (water.py)
        scene.eevee.ray_tracing_options.resolution_scale = "1"   # at full resolution, unblurred
        scene.eevee.ray_tracing_options.use_denoise = False
        scene.eevee.ray_tracing_options.screen_trace_thickness = water.TRACE_THICKNESS
    if any(o.get("kkbp_maps_mirror") for o in bpy.data.objects):
        scene.eevee.use_raytracing = True   # a mirror's planar probe works only with ray tracing (ADR 0048)
    catalog = plan.catalog_id(m.catalog)
    with_preview = 0
    unthumbed = []
    for coll, vp in zip(collections, m.variants):
        scene.collection.children.link(coll)
        world = bpy.data.worlds[coll["kkbp_maps_world"]]
        tags = plan.variant_tags(m, vp)
        description = f"{m.name} ({m.key}) from {plan.game}"
        mark_asset(coll, catalog, tags, description)
        mark_asset(world, catalog, tags, f"The World of {vp.name}")
        if previews_on and vp.thumbnail and previews.from_image_file(coll, m.bundle.texture_path(vp.thumbnail)):
            previews.from_image_file(world, m.bundle.texture_path(vp.thumbnail), round_=True)
            with_preview += 1
        elif previews_on:
            unthumbed.append((coll, world))
    with_preview += previews.render_variants(scene, unthumbed, plan.preview_camera_of(m))   # ADR 0045
    for layer_coll in list(bpy.context.view_layer.layer_collection.children)[1:]:
        layer_coll.exclude = True   # the file opens on its first Map Variant
    scene.world = bpy.data.worlds[collections[0]["kkbp_maps_world"]]
    scene["kkbp_maps_map"] = m.key
    dropped = sum(x.dropped_triangles for x in fb.meshes.values())
    _save(library / m.file)
    return {"kept": False, "variants": len(collections), "previews": with_preview, "dropped_triangles": dropped}


def _day_grade(plan: LibraryPlan):
    """The Grade standalone Props and Structures show: the first Map's day Grade (ADR 0002)."""
    for m in plan.maps:
        for v in m.bundle.variants:
            if "day" in v["times_of_day"] and v["grade"]:
                return m.bundle, v["grade"]
    return None, None


def _asset_files(plan: LibraryPlan, library: Path, previews_on: bool) -> dict:
    out = {}
    for name, kind in ((PROPS_FILE, "prop"), (STRUCTURES_FILE, "structure")):
        scene = _new_file()
        fb = FileBuilder(mats.Images(library))
        grade_bundle, grade_record = _day_grade(plan)
        grade = fb.grade(grade_bundle, grade_record) if grade_bundle else None
        cache: dict = {}
        made = []
        for asset in plan.assets.values():
            if asset.kind != kind:
                continue
            coll = build_asset(plan, asset, fb, cache, grade)
            mark_asset(coll, plan.catalog_id(asset.catalog), plan.tags(asset),
                       f"{asset.game_name} ({asset.rule}{', overridden' if asset.overridden else ''}) "
                       f"in {len(asset.maps)} Map{'s' if len(asset.maps) > 1 else ''}")
            made.append(coll)
        rendered = previews.render(made) if previews_on else 0
        scene["kkbp_maps_assets"] = kind
        _save(library / name)
        out[name] = {"assets": len(made), "previews": rendered}
    return out


# --- the command line ---------------------------------------------------------------------------------

def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kkbp-maps build", description="Builds a Map Library from Map Bundles.")
    parser.add_argument("--library", required=True, help="the Map Library folder, such as out/KK Maps")
    parser.add_argument("--bundles", nargs="+", required=True, help="Map Bundle folders, in build order")
    parser.add_argument("--step", action="append", help="map:<key>, assets or finish; all of them by default")
    parser.add_argument("--no-previews", action="store_true")
    parser.add_argument("--look", action="append", metavar="NAME=VALUE",
                        help="a look switch (builder/look.py), for the look check; developers only")
    parser.add_argument("--camera", help="show every Map through this Camera Profile (game or studio)")
    parser.add_argument("--not-built", action="append", default=[], metavar="KEY=REASON",
                        help="a Map the Build left out, for the Build Report")
    args = parser.parse_args(argv)
    look.set_switches(args.look)
    bundles = [bundle_contract.read(p) for p in args.bundles]
    plan = plan_library(bundles, NameTables.load(bundles[0].game), camera=args.camera,
                        preview_cameras=preview_cameras.load(bundles[0].game))
    for s in args.step or steps(plan):
        build_step(plan, args.library, s, previews_on=not args.no_previews,
                   log=lambda text: print(f"  {text}", flush=True),
                   not_built=dict(item.split("=", 1) for item in args.not_built))
    print(f"{NAME} {VERSION}: done", flush=True)
    return 0
