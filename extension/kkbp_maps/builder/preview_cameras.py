"""Preview Cameras (ADR 0045): where the preview of a Map Variant the game gives no thumbnail is
rendered from, set by hand per Map. The table is names/<Game>.cameras.toml, written by
tools/preview_cameras.py from cameras named "Preview" in built Map files; this module reads and writes
it. A Map without one is rendered from the automatic viewpoint (viewpoint.py). Never imports bpy."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .names import TABLES

CAMERA_NAME = "Preview"   # the camera a Map file's author places for its preview


@dataclass(frozen=True)
class PreviewCamera:
    location: tuple[float, float, float]   # Blender space, metres
    rotation: tuple[float, float, float]   # XYZ Euler, radians
    lens: float                            # millimetres, on Blender's default 36 mm sensor


def path(game: str, folder: Path = TABLES) -> Path:
    return Path(folder) / f"{game}.cameras.toml"


def load(game: str, folder: Path = TABLES) -> dict[str, PreviewCamera]:
    """{Map key: its Preview Camera}; empty where the Game has no table."""
    p = path(game, folder)
    if not p.is_file():
        return {}
    with open(p, "rb") as f:
        data = tomllib.load(f)
    out = {}
    for key, c in data.get("maps", {}).items():
        if len(c.get("location", ())) != 3 or len(c.get("rotation", ())) != 3 or not c.get("lens", 0) > 0:
            raise ValueError(f"{p}: the Preview Camera of {key} needs a location, a rotation and a lens")
        out[key] = PreviewCamera(tuple(map(float, c["location"])), tuple(map(float, c["rotation"])), float(c["lens"]))
    return out


def text(cameras: dict[str, PreviewCamera]) -> str:
    """The table's text, Maps in key order, numbers rounded so a camera moved by nothing leaves no diff."""
    lines = ["# Preview Cameras (ADR 0045): where the preview of a Map Variant the game gives no thumbnail is",
             "# rendered from. Written by tools/preview_cameras.py from cameras named \"Preview\" in built Map",
             "# files; Blender space, metres, XYZ Euler in radians, lens in mm on a 36 mm sensor.", ""]
    for key in sorted(cameras):
        c = cameras[key]
        lines += [f'[maps."{key}"]',
                  f"location = [{', '.join(f'{v:.3f}' for v in c.location)}]",
                  f"rotation = [{', '.join(f'{v:.4f}' for v in c.rotation)}]",
                  f"lens = {c.lens:.1f}", ""]
    return "\n".join(lines)
