"""Records Preview Cameras (ADR 0045): reads the camera named "Preview" from each built Map file and
writes it into names/<Game>.cameras.toml, keeping the table's other Maps. Review the diff before
committing.

    python3 tools/preview_cameras.py "<out>/KKS Maps"                  # every Map file in a Map Library
    python3 tools/preview_cameras.py "<out>/KKS Maps/Maps/Park.blend"  # or some of them
    python3 tools/preview_cameras.py ... --blender latest --dry-run
    python3 tools/preview_cameras.py ... --name Camera                 # a camera named otherwise

Place the camera in a built Map file, name it "Preview" and save the file; the Map file's scene names
its Map. The Game is the Map Library's folder name ("KKS Maps"). The files are only read: Blender opens
them in one background process and saves nothing.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "extension"))
sys.path.insert(0, str(REPO / "tools"))
from kkbp_maps.builder import preview_cameras as pc  # noqa: E402
from build_golden import blender_path  # noqa: E402

READ = """
import bpy, json, sys
name, files, out = sys.argv[-3], json.loads(sys.argv[-2]), sys.argv[-1]
found = []
for f in files:
    bpy.ops.wm.open_mainfile(filepath=f, load_ui=False)
    scene = bpy.data.scenes[0]
    cam = bpy.data.objects.get(name)
    entry = {"file": f, "map": scene.get("kkbp_maps_map")}
    if cam is not None and cam.type == "CAMERA":
        m = cam.matrix_world
        lens = cam.data.lens * 36.0 / cam.data.sensor_width if cam.data.sensor_fit != "VERTICAL" else cam.data.lens
        entry.update(location=list(m.to_translation()), rotation=list(m.to_euler("XYZ")), lens=lens)
    found.append(entry)
json.dump(found, open(out, "w"))
"""


def map_files(paths: list[Path]) -> tuple[str, list[Path]]:
    files: list[Path] = []
    for p in paths:
        files += sorted((p / "Maps").glob("*.blend")) if p.is_dir() else [p]
    libraries = {f.resolve().parent.parent.name for f in files}
    if len(libraries) != 1 or not next(iter(libraries)).endswith(" Maps"):
        raise SystemExit(f"the Map files must all be in one Map Library's Maps folder, not {sorted(libraries)}")
    return next(iter(libraries))[: -len(" Maps")], files


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+", type=Path, help="Map Libraries or Map files")
    ap.add_argument("--blender", choices=("min", "latest"), default="min")
    ap.add_argument("--name", default=pc.CAMERA_NAME, help=f"the camera's name ({pc.CAMERA_NAME!r} by default)")
    ap.add_argument("--dry-run", action="store_true", help="print what would change, write nothing")
    args = ap.parse_args(argv)
    game, files = map_files(args.paths)
    with tempfile.TemporaryDirectory() as tmp:
        script, out = Path(tmp) / "read.py", Path(tmp) / "found.json"
        script.write_text(READ, encoding="utf-8")
        run = subprocess.run([str(blender_path(args.blender)), "-b", "--factory-startup", "--python", str(script),
                              "--", args.name, json.dumps([str(f.resolve()) for f in files]), str(out)],
                             capture_output=True, text=True)
        if not out.is_file():
            print(run.stderr[-2000:] or run.stdout[-2000:])
            return 1
        found = json.loads(out.read_text(encoding="utf-8"))
    table = pc.load(game)
    changed, missing = [], []
    for e in found:
        if not e["map"]:
            print(f"{e['file']}: not a Map file of kkbp-maps; skipped")
        elif "location" not in e:
            missing.append(e["map"])
        else:
            cam = pc.PreviewCamera(tuple(e["location"]), tuple(e["rotation"]), e["lens"])
            if pc.text({e["map"]: cam}) != pc.text({e["map"]: table[e["map"]]} if e["map"] in table else {}):
                changed.append(e["map"])
            table[e["map"]] = cam
    for key in changed:
        print(f"{key}: {'updated' if key in pc.load(game) else 'added'}")
    if missing:
        print(f"{len(missing)} Map files have no camera named {args.name!r}: {', '.join(sorted(missing))}")
    if changed and not args.dry_run:
        pc.path(game).write_text(pc.text(table), encoding="utf-8", newline="\n")
        print(f"wrote {pc.path(game).relative_to(REPO)}; review the diff before committing")
    elif not changed:
        print("no Preview Camera changed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
